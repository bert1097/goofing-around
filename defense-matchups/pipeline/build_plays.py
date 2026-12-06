"""Step 1: build one clean play-level table.

Joins nflverse play-by-play with participation data, applies the neutral-play
filters from hypotheses.md, and labels each play with the defensive behaviors.

Usage: python -I build_plays.py <raw_data_dir> <out_dir>
"""
import sys
from pathlib import Path

import duckdb

RAW = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

SEASONS = range(2016, 2026)

con = duckdb.connect()
pbp_files = [str(RAW / f"pbp_{y}.parquet") for y in SEASONS]
part_files = [str(RAW / f"part_{y}.parquet") for y in SEASONS]

con.execute(f"""
create table plays_all as
select
  p.game_id, p.play_id::int as play_id, p.season, p.week,
  p.posteam as offense, p.defteam as defense, p.home_team,
  case when p.defteam = p.home_team then p.home_coach else p.away_coach end as def_head_coach,
  p.down, p.ydstogo, p.yardline_100, p.wp, p.half_seconds_remaining, p.game_half,
  p.score_differential, p.play_type, p.pass, p.rush, p.qb_dropback,
  p.epa, p.success, p.qb_epa, p.pass_oe, p.xpass,
  p.receiver_player_id, p.receiver_player_name,
  -- participation
  pt.offense_personnel, pt.defense_personnel, pt.offense_formation,
  pt.defenders_in_box, pt.number_of_pass_rushers, pt.was_pressure,
  nullif(pt.defense_man_zone_type, '') as man_zone,
  nullif(pt.defense_coverage_type, '') as coverage,
  -- filters, kept as flags so the web page can relax them
  (p.season_type = 'REG') as is_reg,
  (p.down between 1 and 3) as is_early_down,
  (p.wp between 0.2 and 0.8) as is_neutral_wp,
  (p.half_seconds_remaining > 120) as is_not_two_min
from read_parquet({pbp_files}, union_by_name=true) p
left join read_parquet({part_files}, union_by_name=true) pt
  on pt.nflverse_game_id = p.game_id and pt.play_id::int = p.play_id::int
where p.play_type in ('pass', 'run')
  and coalesce(p.qb_kneel, 0) = 0 and coalesce(p.qb_spike, 0) = 0
  and coalesce(p.two_point_attempt, 0) = 0
  and p.posteam is not null and p.defteam is not null
  and p.epa is not null
""")

# Behavior labels. Null means "not measurable on this play", not "no".
con.execute("""
create table plays as
select *,
  case when man_zone = 'MAN_COVERAGE' then 1
       when man_zone = 'ZONE_COVERAGE' then 0 end as b_man,
  case when coverage in ('COVER_2', '2_MAN', 'COVER_4', 'COVER_6') then 1
       when coverage in ('COVER_0', 'COVER_1', 'COVER_3') then 0 end as b_two_high,
  case when defenders_in_box is not null then (defenders_in_box >= 8)::int end as b_stacked_box,
  case when qb_dropback = 1 and number_of_pass_rushers is not null
       then (number_of_pass_rushers >= 5)::int end as b_blitz,
  case when qb_dropback = 1 and was_pressure is not null
       then was_pressure::int end as b_pressure,
  -- personnel group like '11', '12' from '1 RB, 2 TE, 2 WR'
  case when offense_personnel is not null then
    coalesce(nullif(regexp_extract(offense_personnel, '(\\d) RB', 1), ''), '0') ||
    coalesce(nullif(regexp_extract(offense_personnel, '(\\d) TE', 1), ''), '0') end as personnel_group,
  case when yardline_100 <= 20 then 'red_zone'
       when yardline_100 <= 60 then 'midfield'
       else 'own_territory' end as field_zone,
  case when ydstogo <= 3 then 'short' when ydstogo <= 7 then 'medium' else 'long' end as distance
from plays_all
""")

# Explicit order: DuckDB's row order isn't stable between runs, and the
# bootstrap and permutation draws in analyze.py depend on it.
con.execute(f"""copy (select * from plays order by game_id, play_id)
  to '{OUT / 'plays.parquet'}' (format parquet, compression zstd)""")

print(con.execute("""
select season, count(*) plays,
  sum((is_reg and is_early_down and is_neutral_wp and is_not_two_min)::int) neutral,
  round(avg(b_man), 3) man, round(avg(b_two_high), 3) two_high,
  round(avg(b_stacked_box), 3) box8, round(avg(b_blitz), 3) blitz,
  round(avg(b_pressure), 3) pressure
from plays group by 1 order by 1
""").df().to_string())
