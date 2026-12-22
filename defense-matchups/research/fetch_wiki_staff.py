"""Fetch each team-season's Wikipedia article (2018-2025) and pull the
end-of-season staff: head coach and defensive coordinator(s).

Raw wikitext is cached in data/wiki/ (not committed). Output:
research/wiki_staff.csv, one row per team-season.

Usage: python -I research/fetch_wiki_staff.py
"""
import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "wiki"
CACHE.mkdir(parents=True, exist_ok=True)
UA = "defense-matchups-research/0.1 (personal research)"

# nflverse abbreviation -> Wikipedia team name, by season where it changed
NAMES = {
    "ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens",
    "BUF": "Buffalo Bills", "CAR": "Carolina Panthers", "CHI": "Chicago Bears",
    "CIN": "Cincinnati Bengals", "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys",
    "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers",
    "HOU": "Houston Texans", "IND": "Indianapolis Colts", "JAX": "Jacksonville Jaguars",
    "KC": "Kansas City Chiefs", "LA": "Los Angeles Rams", "LAC": "Los Angeles Chargers",
    "LV": "Las Vegas Raiders", "MIA": "Miami Dolphins", "MIN": "Minnesota Vikings",
    "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants",
    "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers",
    "SEA": "Seattle Seahawks", "SF": "San Francisco 49ers", "TB": "Tampa Bay Buccaneers",
    "TEN": "Tennessee Titans", "WAS": "Washington Commanders",
}


def team_name(team, season):
    if team == "LV" and season <= 2019:
        return "Oakland Raiders"
    if team == "WAS":
        return ("Washington Redskins" if season <= 2019 else
                "Washington Football Team" if season <= 2021 else "Washington Commanders")
    return NAMES[team]


def get_json(url):
    """GET with retries: the shared proxy address hits Wikipedia's rate limit often."""
    for attempt in range(20):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            return json.loads(urllib.request.urlopen(req, timeout=60).read())
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(2 + attempt)
    raise RuntimeError("rate limited")


def fetch_all(titles):
    """Current wikitext for many pages, 50 per request, cached per page."""
    out, todo = {}, []
    for t in titles:
        path = CACHE / (t.replace(" ", "_") + ".json")
        if path.exists():
            out[t] = json.loads(path.read_text())
        else:
            todo.append(t)
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        url = ("https://en.wikipedia.org/w/api.php?action=query&prop=revisions&rvprop=content"
               "&rvslots=main&format=json&formatversion=2&redirects=1&titles="
               + urllib.parse.quote("|".join(batch)))
        q = get_json(url)["query"]
        back = {r["to"]: r["from"] for r in q.get("redirects", [])}
        for norm in q.get("normalized", []):
            back.setdefault(norm["to"], norm["from"])
        for page in q["pages"]:
            src = back.get(page["title"], page["title"])
            src = back.get(src, src)
            if page.get("missing"):
                data = {"error": {"code": "missing"}}
            else:
                data = {"parse": {"title": page["title"],
                                  "wikitext": page["revisions"][0]["slots"]["main"]["content"]}}
            (CACHE / (src.replace(" ", "_") + ".json")).write_text(json.dumps(data))
            out[src] = data
        time.sleep(2)
    return out


def clean(name):
    name = re.sub(r"<ref.*?(</ref>|/>)", "", name)
    name = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", name)
    name = re.sub(r"\{\{[^}]*\}\}", "", name)
    return re.sub(r"\s+", " ", name).strip(" '")


def staff_lines(text, pattern):
    """'* Title – Name' lines whose title matches pattern. The separator is a dash
    with spaces around it, so hyphenated titles like 'Co-defensive coordinator' stay whole."""
    out = []
    for m in re.finditer(r"^\*\s*(.+?)\s+[–—-]\s+(.+)$", text, re.M):
        if re.search(pattern, m.group(1), re.I):
            out.append((clean(m.group(1)), clean(m.group(2))))
    return out


keys = [(season, team, f"{season} {team_name(team, season)} season")
        for season in range(2018, 2026) for team in sorted(NAMES)]
pages = fetch_all([t for _, _, t in keys])
rows = []
for season, team, title in keys:
        data = pages[title]
        if "error" in data:
            rows.append(dict(season=season, team=team, page=title, head_coach="", dc="",
                             dc_titles="", dc_mentions=0, note=data["error"].get("code", "error")))
            continue
        text = data["parse"]["wikitext"]
        staff = text[text.find("NFL final staff"):] if "NFL final staff" in text else text
        hc = staff_lines(staff, r"head coach")
        dc = staff_lines(staff, r"defensive coordinator")
        # mentions of a coordinator being fired, demoted, or losing play-calling
        hints = len(re.findall(r"(?i)(fired|dismissed|relieved|demoted|took over|play[- ]?call)",
                               text))
        rows.append(dict(
            season=season, team=team, page=data["parse"]["title"],
            head_coach="; ".join(n for t, n in hc if t.lower() == "head coach"),
            dc="; ".join(n for _, n in dc), dc_titles="; ".join(t for t, _ in dc),
            dc_mentions=hints, note=""))
        print(season, team, rows[-1]["head_coach"], "|", rows[-1]["dc"], flush=True)

with open(ROOT / "research" / "wiki_staff.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
