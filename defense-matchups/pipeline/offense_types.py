"""Step 2: label each offense-season by type.

Each metric is stored as a raw value and a within-season percentile, so the web
page can move the cutoff. Default cutoff is the top (or bottom) third.

Usage: python -I offense_types.py <build_dir>
"""
import sys
from pathlib import Path

import duckdb

B = Path(sys.argv[1])
con = duckdb.connect()
con.execute(f"create view plays as select * from read_parquet('{B / 'plays.parquet'}')")

df = con.execute("""
with neutral as (
  select * from plays where is_reg and is_early_down and is_neutral_wp and is_not_two_min
),
proe as (
  select season, offense, avg(pass_oe) as pass_oe,
         avg(case when qb_dropback = 1 then qb_epa end) as epa_per_dropback
  from neutral group by 1, 2
),
targets as (
  select season, offense, receiver_player_id, min(receiver_player_name) as name, count(*) n
  from plays where is_reg and pass = 1 and receiver_player_id is not null
  group by 1, 2, 3
),
wr1 as (
  -- one row per offense-season, so id and name are the same player; ties on
  -- targets go to the lower player id so reruns pick the same one
  select season, offense, receiver_player_id as wr1_id, name as wr1_name,
         n * 1.0 / sum(n) over (partition by season, offense) as wr1_target_share
  from targets
  qualify row_number() over (partition by season, offense
                             order by n desc, receiver_player_id) = 1
),
te as (
  -- share of plays with 2 or more tight ends; null where personnel is missing
  select season, offense,
         avg(case when personnel_group is not null
                  then (substr(personnel_group, 2, 1)::int >= 2)::int end) as te2_share
  from plays where is_reg group by 1, 2
)
select p.season, p.offense, p.pass_oe, p.epa_per_dropback,
       w.wr1_id, w.wr1_name, w.wr1_target_share, t.te2_share
from proe p
join wr1 w using (season, offense)
join te t using (season, offense)
order by p.season, p.offense
""").df()

pct = lambda col: df.groupby("season")[col].rank(pct=True)
df["pct_run_heavy"] = 1 - pct("pass_oe")          # high = runs more than expected
df["pct_wr1_dependent"] = pct("wr1_target_share")
df["pct_te_heavy"] = pct("te2_share")
df["pct_elite_qb"] = pct("epa_per_dropback")

TYPES = ["run_heavy", "wr1_dependent", "te_heavy", "elite_qb"]
for t in TYPES:
    df[f"is_{t}"] = (df[f"pct_{t}"] > 2 / 3).astype(int)

df.to_parquet(B / "offense_types.parquet", index=False)
print(df[df.season == 2023].sort_values("pct_wr1_dependent", ascending=False)
      [["offense", "wr1_name", "wr1_target_share", "pass_oe", "te2_share", "epa_per_dropback"]]
      .head(8).round(3).to_string())
print(df.groupby("season")[[f"is_{t}" for t in TYPES]].sum())
