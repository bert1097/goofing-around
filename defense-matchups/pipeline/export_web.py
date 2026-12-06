"""Step 4: export compact data for the web page.

- plays.b64: one packed binary row per play (2018 onward), base64.
- expected rates for every play, from a situation model fit on all plays,
  so the page can show situation-adjusted numbers under any filter.
- model results from analyze.py, unchanged.

Usage: python -I export_web.py <build_dir> <out_json>
"""
import base64
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

B = Path(sys.argv[1])
OUT = Path(sys.argv[2])
BEH = ["b_man", "b_two_high", "b_stacked_box", "b_blitz", "b_pressure"]
FEATS = ["down", "distance", "field_zone", "score_bucket", "wp_bucket", "is_not_two_min"]

p = pd.read_parquet(B / "plays.parquet")
p = p[p.season >= 2018].reset_index(drop=True)
p["score_bucket"] = pd.cut(p.score_differential, [-99, -9, -4, 3, 8, 99]).astype(str)
p["wp_bucket"] = pd.cut(p.wp, [-0.01, 0.1, 0.2, 0.8, 0.9, 1.01]).astype(str)
p["down"] = p.down.fillna(4).astype(int)

for b in BEH:
    p[f"x_{b}"] = np.nan
    for season, g in p.groupby("season"):
        m = g[b].notna()
        X = pd.get_dummies(g.loc[m, FEATS].astype(str), drop_first=True)
        model = LogisticRegression(max_iter=500).fit(X, g.loc[m, b].astype(int))
        p.loc[g.index[m], f"x_{b}"] = model.predict_proba(X)[:, 1]

teams = sorted(set(p.offense) | set(p.defense))
tix = {t: i for i, t in enumerate(teams)}
games = sorted(p.game_id.unique())
gix = {g: i for i, g in enumerate(games)}
pers = p.personnel_group.fillna("na").value_counts().index.tolist()
pix = {g: i for i, g in enumerate(pers)}

n = len(p)
dt = np.dtype([("season", "u1"), ("def", "u1"), ("off", "u1"), ("game", "<u2"), ("down", "u1"),
               ("togo", "u1"), ("yl", "u1"), ("wp", "u1"), ("flags", "u1"), ("pers", "u1"),
               ("beh", "<u2"), ("epa", "<i2"),
               ("x0", "u1"), ("x1", "u1"), ("x2", "u1"), ("x3", "u1"), ("x4", "u1")])
a = np.zeros(n, dtype=dt)
a["season"] = p.season - 2018
a["def"] = p.defense.map(tix)
a["off"] = p.offense.map(tix)
a["game"] = p.game_id.map(gix)
a["down"] = p.down
a["togo"] = p.ydstogo.clip(0, 99).fillna(10)
a["yl"] = p.yardline_100.clip(0, 100).fillna(50)
a["wp"] = (p.wp.fillna(0.5) * 100).round().clip(0, 100)
a["flags"] = (p.is_reg.fillna(False).astype(int).to_numpy()
              | (p.is_not_two_min.fillna(True).astype(int).to_numpy() << 1)
              | (p.qb_dropback.fillna(0).astype(int).to_numpy() << 2)
              | (p["pass"].fillna(0).astype(int).to_numpy() << 3))
a["pers"] = p.personnel_group.fillna("na").map(pix)
beh = np.zeros(n, dtype=np.uint16)
for i, b in enumerate(BEH):
    code = p[b].map({0: 1, 1: 2}).fillna(0).astype(int)  # 0 = not measured
    beh |= (code.to_numpy() << (2 * i)).astype(np.uint16)
a["beh"] = beh
a["epa"] = (p.epa * 100).round().clip(-3000, 3000)
for i, b in enumerate(BEH):
    a[f"x{i}"] = (p[f"x_{b}"].fillna(0) * 250).round()

ot = pd.read_parquet(B / "offense_types.parquet")
ot = ot[ot.season >= 2018]
shifts = pd.read_parquet(B / "shifts.parquet")
adapt = pd.read_parquet(B / "adaptiveness.parquet")
outc = pd.read_parquet(B / "outcomes.parquet")
wr1 = pd.read_parquet(B / "wr1.parquet")
pay = pd.read_parquet(B / "payoff.parquet")
dpay = pd.read_parquet(B / "defense_payoff.parquet")
hyp = json.loads((B / "hypotheses_results.json").read_text())

# league-wide average shift (the positive control)
lc = shifts.groupby(["behavior", "offense_type"])["shift"].agg(["mean", "sem", "count"]).reset_index()
lc["lo"] = lc["mean"] - 1.96 * lc["sem"]
lc["hi"] = lc["mean"] + 1.96 * lc["sem"]


def recs(df, cols, r=4):
    return df[cols].round(r).to_dict(orient="records")


data = dict(
    rows=n, row_bytes=dt.itemsize, plays_b64=base64.b64encode(a.tobytes()).decode(),
    teams=teams, personnel=pers, first_season=2018,
    offense_types=recs(ot, ["season", "offense", "wr1_name", "pass_oe", "wr1_target_share",
                            "te2_share", "epa_per_dropback", "pct_run_heavy", "pct_wr1_dependent",
                            "pct_te_heavy", "pct_elite_qb"]),
    shifts=recs(shifts, ["season", "defense", "behavior", "offense_type", "n_type_games",
                         "plays_type", "shift", "lo", "hi", "p", "q", "shrunk"]),
    adaptiveness=recs(adapt, ["season", "defense", "adaptiveness", "rank"]),
    outcomes=recs(outc, ["season", "defense", "offense_type", "games", "epa_gap", "lo", "hi"]),
    wr1=recs(wr1, ["season", "defense", "games", "share_gap", "lo", "hi", "opponents"]),
    league=recs(lc, ["behavior", "offense_type", "mean", "lo", "hi", "count"]),
    payoff=recs(pay, ["era", "behavior", "offense_type", "direction", "plays_type", "payoff",
                      "lo", "hi", "p", "q"]),
    defense_payoff=recs(dpay, ["season", "defense", "games", "slope", "se", "shrunk"]),
    hypotheses=hyp,
)
OUT.write_text(json.dumps(data, separators=(",", ":")))
print(n, "plays", dt.itemsize, "bytes/row", round(OUT.stat().st_size / 1e6, 2), "MB")
