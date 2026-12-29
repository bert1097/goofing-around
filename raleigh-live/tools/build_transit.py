#!/usr/bin/env python3
"""Build the static transit files from GoRaleigh's published schedule (GTFS).

    python3 tools/build_transit.py <gtfs folder or .zip>

The schedule is at https://goraleigh.org/gr_gtfs. Two files come out:

  public/data/transit.json  routes with simplified shapes, and stops, for the map
  src/schedule.js           trip start times and stop offsets, so src/feeds.js can
                            turn GoRaleigh's predicted times into minutes late

Run it again whenever GoRaleigh publishes a new schedule. Trip ids change with
each one, so an old file means no headsigns or delays (positions still work).
Standard library only.
"""
import csv
import io
import json
import math
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOLERANCE_M = 4          # how far a simplified line may stray from the original
M_PER_DEG_LAT = 111_320
M_PER_DEG_LON = M_PER_DEG_LAT * math.cos(math.radians(35.78))


def open_gtfs(source):
    """Return a function that reads one GTFS table as a list of dicts."""
    source = Path(source)
    if source.is_dir():
        def text(name):
            return (source / name).read_text(encoding="utf-8-sig")
    else:
        archive = zipfile.ZipFile(source)

        def text(name):
            return archive.read(name).decode("utf-8-sig")
    return lambda name: list(csv.DictReader(io.StringIO(text(name), newline="")))


def seconds(clock):
    h, m, s = clock.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def simplify(points):
    """Douglas-Peucker on (lon, lat) points, measured in metres."""
    if len(points) < 3:
        return points
    xy = [(lon * M_PER_DEG_LON, lat * M_PER_DEG_LAT) for lon, lat in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = xy[a], xy[b]
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        worst, index = 0, None
        for i in range(a + 1, b):
            px, py = xy[i]
            t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / length2)) if length2 else 0
            d = math.hypot(px - ax - t * dx, py - ay - t * dy)
            if d > worst:
                worst, index = d, i
        if worst > TOLERANCE_M:
            keep.add(index)
            stack += [(a, index), (index, b)]
    return [points[i] for i in sorted(keep)]


def route_order(short):
    number = re.match(r"\d+", short)
    return (int(number.group()) if number else 9999, short)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    table = open_gtfs(sys.argv[1])
    routes = {r["route_id"]: r for r in table("routes.txt")}
    trips = {t["trip_id"]: t for t in table("trips.txt")}
    info = (table("feed_info.txt") or [{}])[0]

    times = defaultdict(list)
    for row in table("stop_times.txt"):
        times[row["trip_id"]].append(
            (int(row["stop_sequence"]), row["stop_id"], seconds(row["arrival_time"])))
    for rows in times.values():
        rows.sort()

    shape_points = defaultdict(list)
    for p in table("shapes.txt"):
        shape_points[p["shape_id"]].append(
            (int(p["shape_pt_sequence"]), float(p["shape_pt_lon"]), float(p["shape_pt_lat"])))

    route_shapes, stop_routes = defaultdict(set), defaultdict(set)
    for trip_id, trip in trips.items():
        if trip["shape_id"]:
            route_shapes[trip["route_id"]].add(trip["shape_id"])
        for _, stop_id, _ in times[trip_id]:
            stop_routes[stop_id].add(trip["route_id"])

    def polyline(shape_id):
        line = [(lon, lat) for _, lon, lat in sorted(shape_points[shape_id])]
        return [[round(lon, 5), round(lat, 5)] for lon, lat in simplify(line)]

    ordered = sorted(routes.values(), key=lambda r: route_order(r["route_short_name"]))
    out_routes = []
    for r in ordered:
        lines = []
        for shape_id in sorted(route_shapes[r["route_id"]]):
            line = polyline(shape_id)
            if len(line) > 1 and line not in lines:
                lines.append(line)
        out_routes.append({
            "id": r["route_id"], "short": r["route_short_name"], "long": r["route_long_name"],
            "color": "#" + (r["route_color"] or "888888").lower(),
            "textColor": "#" + (r["route_text_color"] or "ffffff").lower(),
            "shapes": lines,
        })
    out_stops = [{
        "id": s["stop_id"], "name": s["stop_name"],
        "lon": round(float(s["stop_lon"]), 5), "lat": round(float(s["stop_lat"]), 5),
        "routes": sorted(stop_routes[s["stop_id"]], key=route_order),
    } for s in table("stops.txt") if stop_routes[s["stop_id"]]]

    transit = {
        "agency": "GoRaleigh", "source": "GoRaleigh GTFS schedule",
        "version": info.get("feed_version"), "validFrom": info.get("feed_start_date"),
        "validTo": info.get("feed_end_date"), "routes": out_routes, "stops": out_stops,
    }

    # Thousands of trips share a small number of patterns (same route, sign and
    # running times), so store each pattern once and only the start per trip.
    patterns, starts = {}, defaultdict(dict)
    for trip_id, trip in trips.items():
        rows = times[trip_id]
        if not rows:
            continue
        # Seconds after the first stop, indexed by stop_sequence; null if skipped.
        offsets = [None] * (rows[-1][0] + 1)
        for sequence, _, at in rows:
            offsets[sequence] = at - rows[0][2]
        key = (trip["route_id"], trip["trip_headsign"], tuple(offsets))
        index = patterns.setdefault(key, len(patterns))
        starts[index][trip_id] = rows[0][2]
    schedule = {
        "validTo": info.get("feed_end_date"),
        "routes": {r["route_id"]: [r["route_short_name"], r["route_long_name"],
                                   "#" + (r["route_color"] or "888888").lower()] for r in ordered},
        "patterns": [{"route": route, "headsign": sign, "offsets": list(offsets),
                      "trips": starts[i]}
                     for (route, sign, offsets), i in patterns.items()],
    }

    def compact(value):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False)

    transit_path = ROOT / "public" / "data" / "transit.json"
    schedule_path = ROOT / "src" / "schedule.js"
    transit_path.parent.mkdir(parents=True, exist_ok=True)
    transit_path.write_text(compact(transit), encoding="utf-8")
    schedule_path.write_text(
        "// Generated by tools/build_transit.py from the GoRaleigh GTFS schedule. Do not edit.\n"
        "export default " + compact(schedule) + ";\n", encoding="utf-8")
    print(f"{transit_path.name}: {len(out_routes)} routes, {len(out_stops)} stops, "
          f"{transit_path.stat().st_size:,} bytes")
    print(f"{schedule_path.name}: {len(trips)} trips, {len(patterns)} patterns, "
          f"{schedule_path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
