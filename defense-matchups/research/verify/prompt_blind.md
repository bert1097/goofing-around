I'm building a dataset of who called the defensive plays for NFL teams, by week. The attached CSV lists team-seasons (id, season, team). For each one, research from scratch who called the defense during that regular season.

The official defensive coordinator is not always the play-caller. Some head coaches called their own defense, some teams had no coordinator title, and some changed callers mid-season after a firing, illness or demotion. Find out who actually called plays.

For each row, answer:
- caller: the person who called the defense. If it changed during the season, give one row per stretch.
- first_week and last_week: regular-season NFL week numbers (1 to 17 for 2018 to 2020, 1 to 18 from 2021). For a change, the first week is the first game the new caller called.
- source_url: a page that says so directly.
- quote: a sentence copied word for word from that page. If you can't copy exact text from a page you opened, leave quote empty. Do not paraphrase into the quote field.
- confidence: high (a source states it), medium (strong indirect evidence), or low (you're assuming the official coordinator).
- notes: anything uncertain, like split play-calling or conflicting reports.

Answer with one CSV code block, with these columns:
id,season,team,caller,first_week,last_week,source_url,quote,confidence,notes
