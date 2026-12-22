"""Validate the play-caller research and build the week-level lookup.

Checks each record against PLAYCALLERS_SPEC.md: every team-season present once,
segments cover weeks 1 to the last week with no gaps or overlaps, a source with a
quote on every record that isn't the low-confidence default.

Writes research/playcallers.csv: season, team, week, caller, role, confidence.

Usage: python -I research/check_playcallers.py
"""
import csv
import json
import sys
from pathlib import Path

R = Path(__file__).resolve().parent
staff = {(int(r["season"]), r["team"]): r for r in csv.DictReader(open(R / "wiki_staff.csv"))}
recs = []
for f in sorted(R.glob("playcallers_*.json")):
    recs += json.loads(f.read_text())

errors, rows, seen = [], [], set()
for r in recs:
    key = (r["season"], r["team"])
    where = f"{key[0]} {key[1]}"
    if key not in staff:
        errors.append(f"{where}: not a team-season in wiki_staff.csv"); continue
    if key in seen:
        errors.append(f"{where}: duplicate record")
    seen.add(key)
    last = 17 if r["season"] <= 2020 else 18
    segs = sorted(r["segments"], key=lambda s: s["first_week"])
    week = 1
    for s in segs:
        if s["first_week"] != week:
            errors.append(f"{where}: segments jump from week {week} to {s['first_week']}")
        if s["last_week"] < s["first_week"]:
            errors.append(f"{where}: segment ends before it starts")
        for w in range(s["first_week"], s["last_week"] + 1):
            rows.append(dict(season=key[0], team=key[1], week=w, caller=s["caller"].strip(),
                             role=s["role"], confidence=r["confidence"]))
        week = s["last_week"] + 1
    if week != last + 1:
        errors.append(f"{where}: segments end at week {week - 1}, season has {last}")
    if r["confidence"] not in ("high", "medium", "low"):
        errors.append(f"{where}: confidence {r['confidence']!r}")
    if r["confidence"] != "low" and not any(s.get("quote") and s.get("url") for s in r["sources"]):
        errors.append(f"{where}: {r['confidence']} confidence without a quoted source")
    if len(segs) > 1 and not r["sources"]:
        errors.append(f"{where}: mid-season change without a source")

missing = sorted(set(staff) - seen)
errors += [f"{s} {t}: no record" for s, t in missing]
print(f"{len(recs)} records, {len(errors)} problems")
for e in errors:
    print("  " + e)
with open(R / "playcallers.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["season", "team", "week", "caller", "role", "confidence"])
    w.writeheader(); w.writerows(sorted(rows, key=lambda d: (d["season"], d["team"], d["week"])))
sys.exit(1 if errors else 0)
