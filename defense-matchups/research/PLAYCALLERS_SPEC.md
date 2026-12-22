# Defensive play-caller research spec

Goal: for every team-season 2018 to 2025, who called the defensive plays in each
regular-season week. The official defensive coordinator title is not enough: some
head coaches called their own defense (e.g. Vic Fangio in Denver), some teams had no
DC title (Belichick's Patriots), and some changed callers mid-season.

Starting point: `research/wiki_staff.csv` (end-of-season staff from each Wikipedia
team-season article: head coach and defensive coordinator lines).

## Output: one JSON file per season range, a list of records

```json
{
  "season": 2021,
  "team": "DEN",                      // nflverse abbreviation, as in wiki_staff.csv
  "official_dc": "Ed Donatell",       // title holder(s) at season start; "" if none
  "segments": [                       // who called the defense, covering weeks 1 to the last week
    {"caller": "Vic Fangio", "role": "HC", "first_week": 1, "last_week": 18}
  ],
  "confidence": "high",               // high: a source says so directly; medium: strong
                                      // indirect evidence; low: default assumption only
  "sources": [
    {"url": "...", "publisher": "...", "date_published": "2021-09-01",
     "quote": "verbatim sentence that supports the record"}
  ],
  "notes": "short, plain"
}
```

- `role`: DC, HC (head coach), co-DC, or other (give the title in notes).
- Weeks are regular-season weeks: 1 to 17 for 2018 to 2020, 1 to 18 from 2021.
  A change applies from the first game the new caller called. Use the bye-adjusted
  NFL week number, not the team's game count.
- Default: if no source says otherwise, the caller is the official DC for the whole
  season, confidence "low", sources may be empty. Do not invent a source.
- Co-coordinators: if a source says which one called plays, use that; otherwise
  list the one most often credited in reporting, confidence "low", and say so.
- Quotes must be verbatim from the page and must support the specific claim
  (caller, season, and week of change if any). No paraphrase in `quote`.
