#!/usr/bin/env python3
"""Re-check every entry in public/layers.json against the live ArcGIS services.

  python3 tools/vet_layers.py           check only; exits 1 if any layer fails
  python3 tools/vet_layers.py --write   also refresh count, updated, minzoom and codes
  python3 tools/vet_layers.py --only id1,id2

For each layer: the service answers, the filtered count is above zero, a 50-row
GeoJSON sample reaches into the Raleigh area, geometry type matches, every named field
exists and is filled in for at least half of the sample, and no named field looks like
it holds someone's contact details. Standard library only.
"""
import datetime
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

CATALOG = pathlib.Path(__file__).resolve().parent.parent / "public" / "layers.json"
HOSTS = ("https://services.arcgis.com/v400IkDOw1ad7Yad/",
         "https://services1.arcgis.com/a7CWfuGP5ZnLYE7I/")
WEST, SOUTH, EAST, NORTH = -79.1, 35.5, -78.2, 36.1
WORKERS, SAMPLE, BIG = 16, 50, 5000
GEOMS = {"esriGeometryPoint": "point", "esriGeometryMultipoint": "point",
         "esriGeometryPolyline": "line", "esriGeometryPolygon": "polygon"}
KEYS = {"id", "label", "group", "geom", "url", "where", "titleField", "fields", "count", "updated"}
PRIVATE_FIELD = re.compile(r"(?i)e_?mail|owner_?name|^owner$|parcelowner|contact_?(name|person)|manager|"
                           r"^creator$|^editor$|created_user|last_edited_user|chair")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.\w+")
PHONE = re.compile(r"(?<![\d/=])\(?\d{3}\)?[-. ]\s?\d{3}[-. ]\d{4}(?!\d)")
CITY_CONTACT = {"owner"}  # City/State/NCDOT ownership flags, not people


def get(url, **params):
    params.setdefault("f", "json")
    full = urllib.parse.quote(url, safe=":/%") + "?" + urllib.parse.urlencode(params)
    error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(full, timeout=30) as response:
                data = json.load(response)
            if "error" not in data:
                return data
            error = data["error"].get("message") or str(data["error"])
        except Exception as exc:  # network trouble: retry, then report
            error = str(exc)
        time.sleep(attempt + 1)
    raise RuntimeError(error)


def points(coords):
    if coords and isinstance(coords[0], (int, float)):
        yield coords
    else:
        for part in coords or []:
            yield from points(part)


def check(layer):
    """Return (problems, fresh values from the service)."""
    bad = [f"missing key {k}" for k in KEYS - layer.keys()]
    if bad:
        return bad, {}
    url, where = layer["url"], layer["where"]
    if not url.startswith(HOSTS):
        return ["unexpected host"], {}
    try:
        meta = get(url)
        count = get(url + "/query", where=where, returnCountOnly="true")["count"]
        labels = dict(layer["fields"])
        names = list(labels)
        wanted = list(dict.fromkeys(names + ([layer["titleField"]] if layer["titleField"] else [])))
        sample = get(url + "/query", where=where, outFields=",".join(wanted) or "*", outSR=4326,
                     resultRecordCount=SAMPLE, maxAllowableOffset=0.0005, f="geojson").get("features", [])
    except Exception as exc:
        return [f"request failed: {exc}"], {}

    if not count:
        bad.append("no features")
    if GEOMS.get(meta.get("geometryType")) != layer["geom"]:
        bad.append(f"geometry is {meta.get('geometryType')}")
    if len(names) > 6:
        bad.append("more than 6 fields")

    placed = [list(points(f["geometry"].get("coordinates"))) for f in sample if f.get("geometry")]
    placed = [p for p in placed if p]
    if sample and len(placed) < len(sample) / 2:
        bad.append(f"only {len(placed)} of {len(sample)} sampled rows have a location")
    # a regional bus route may run past the edge, so a shape only has to reach into the area
    stray = [p[0] for p in placed if not any(WEST <= x <= EAST and SOUTH <= y <= NORTH for x, y, *_ in p)]
    if len(stray) > len(sample) / 10:  # the odd failed geocode is normal in live feeds
        bad.append(f"{len(stray)} sampled rows are outside the Raleigh area, e.g. {stray[0][:2]}")

    schema = {f["name"]: f for f in meta.get("fields", [])}
    codes = {}
    for name in wanted:
        if name not in schema:
            bad.append(f"no field {name}")
            continue
        if PRIVATE_FIELD.search(name) and name.lower() not in CITY_CONTACT:
            bad.append(f"field {name} may identify a person")
        values = [f["properties"].get(name) for f in sample]
        filled = [v for v in values if v is not None and str(v).strip() not in ("", "<Null>")]
        if sample and len(filled) < len(sample) / 2:
            bad.append(f"{name} is filled in only {len(filled)} of {len(sample)} sampled rows")
        if any(EMAIL.search(str(v)) for v in filled):
            bad.append(f"{name} contains an email address")
        if labels.get(name) != "Phone" and any(PHONE.search(str(v)) for v in filled):
            bad.append(f"{name} contains a phone number")
        coded = {str(c["code"]): c["name"] for c in (schema[name].get("domain") or {}).get("codedValues") or []}
        if any(coded.get(str(v), str(v)).strip().lower() != str(v).strip().lower() for v in filled):
            codes[name] = coded

    info = meta.get("editingInfo") or {}
    stamp = info.get("dataLastEditDate") or info.get("lastEditDate")
    updated = None
    if stamp:
        updated = datetime.datetime.fromtimestamp(stamp / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")
    if codes != layer.get("codes", {}):
        bad.append("codes are out of date; run with --write")
    if count > BIG and layer.get("minzoom", 0) < 13:
        bad.append("over 5,000 features and needs minzoom; run with --write")
    return bad, {"count": count, "updated": updated, "codes": codes}


def main():
    layers = json.loads(CATALOG.read_text())
    write = "--write" in sys.argv
    chosen = layers
    if "--only" in sys.argv:
        ids = set(sys.argv[sys.argv.index("--only") + 1].split(","))
        chosen = [l for l in layers if l["id"] in ids]

    failed = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(check, chosen))
    for layer, (bad, fresh) in zip(chosen, results):
        if write and fresh:
            layer["count"], layer["updated"] = fresh["count"], fresh["updated"]
            layer.pop("codes", None)
            if fresh["codes"]:
                layer["codes"] = fresh["codes"]
            if fresh["count"] > BIG:
                layer.setdefault("minzoom", 14 if fresh["count"] > 20000 else 13)
            else:
                layer.pop("minzoom", None)
            bad = [b for b in bad if not b.endswith("run with --write")]
        if bad:
            failed += 1
            print(f"FAIL {layer['id']}: " + "; ".join(bad))

    for key in ("id", "label"):
        seen = [l[key] for l in layers]
        for value in sorted({v for v in seen if seen.count(v) > 1}):
            failed += 1
            print(f"FAIL duplicate {key}: {value}")
    for layer in layers:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", layer["id"]):
            failed += 1
            print(f"FAIL id is not kebab-case: {layer['id']}")
    if write:
        CATALOG.write_text("[\n" + ",\n".join(json.dumps(l, ensure_ascii=False) for l in layers) + "\n]\n")
    print(f"{len(chosen)} checked, {failed} problems")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
