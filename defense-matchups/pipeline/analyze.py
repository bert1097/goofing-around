"""Step 3: models and tests from hypotheses.md.

1. Expected behavior rates from pre-snap situation only (league model per season).
2. Shift per defense-season x behavior x offense type, with game bootstrap
   intervals, game permutation p-values, Benjamini-Hochberg q-values and
   empirical-Bayes shrinkage.
3. Opponent-adjusted EPA (ridge per season) and the game-level EPA gap.
4. WR1 target-share gap.
5. Hypothesis tests H1 to H5.
6. Whether adapting works: H6 to H8 (pre-registered 2026-12-06).

Usage: python -I analyze.py <build_dir>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, RidgeCV

B = Path(sys.argv[1])
RNG = np.random.default_rng(20261205)
N_BOOT, N_PERM = 1000, 2000

BEHAVIORS = ["b_man", "b_two_high", "b_stacked_box", "b_blitz", "b_pressure"]
TYPES = ["run_heavy", "wr1_dependent", "te_heavy", "elite_qb"]
SITUATION = ["down", "distance", "field_zone", "score_bucket"]  # pre-snap only


def era(season):
    if season <= 2021:
        return "exploration"
    if season == 2022:
        return "holdout"
    return "replication"


plays = pd.read_parquet(B / "plays.parquet")
otypes = pd.read_parquet(B / "offense_types.parquet")
plays = plays[plays.season >= 2018].copy()  # coverage fields start in 2018
plays["neutral"] = plays.is_reg & plays.is_early_down & plays.is_neutral_wp & plays.is_not_two_min
plays["score_bucket"] = pd.cut(plays.score_differential, [-99, -9, -4, 3, 8, 99]).astype(str)
plays = plays.merge(otypes[["season", "offense"] + [f"is_{t}" for t in TYPES]],
                    on=["season", "offense"], how="left")
neutral = plays[plays.neutral].copy()

# ---------- 1. expected rates from situation ----------
for b in BEHAVIORS:
    neutral[f"exp_{b}"] = np.nan
    for season, g in neutral.groupby("season"):
        m = g[b].notna()
        if m.sum() < 1000:
            continue
        X = pd.get_dummies(g.loc[m, SITUATION].astype(str), drop_first=True)
        y = g.loc[m, b].astype(int)
        model = LogisticRegression(max_iter=500, C=1.0).fit(X, y)
        neutral.loc[g.index[m], f"exp_{b}"] = model.predict_proba(X)[:, 1]
    neutral[f"res_{b}"] = neutral[b] - neutral[f"exp_{b}"]

# game-level sums per defense
games = []
for b in BEHAVIORS:
    g = (neutral[neutral[f"res_{b}"].notna()]
         .groupby(["season", "defense", "game_id", "offense"] + [f"is_{t}" for t in TYPES])
         .agg(n=(f"res_{b}", "size"), s=(f"res_{b}", "sum"), obs=(b, "mean"))
         .reset_index())
    g["behavior"] = b[2:]
    games.append(g)
games = pd.concat(games, ignore_index=True)


# ---------- 2. shifts ----------
def shift_stats(s, n, f):
    """s, n: per-game residual sums and counts. f: 0/1 flag per game."""
    f = f.astype(bool)
    if f.sum() == 0 or (~f).sum() == 0:
        return None
    est = s[f].sum() / n[f].sum() - s[~f].sum() / n[~f].sum()
    # bootstrap: resample games within each group
    i1 = np.flatnonzero(f); i0 = np.flatnonzero(~f)
    b1 = RNG.choice(i1, (N_BOOT, len(i1))); b0 = RNG.choice(i0, (N_BOOT, len(i0)))
    boot = s[b1].sum(1) / n[b1].sum(1) - s[b0].sum(1) / n[b0].sum(1)
    # permutation: shuffle the flag across this defense's games
    perm = np.argsort(RNG.random((N_PERM, len(f))), axis=1)
    F = f[perm]
    null = (F * s).sum(1) / (F * n).sum(1) - (~F * s).sum(1) / (~F * n).sum(1)
    p = (np.sum(np.abs(null) >= abs(est)) + 1) / (N_PERM + 1)
    return dict(shift=est, se=boot.std(ddof=1), lo=np.percentile(boot, 2.5),
                hi=np.percentile(boot, 97.5), p=p, n_type_games=int(f.sum()),
                n_other_games=int((~f).sum()), plays_type=int(n[f].sum()))


rows = []
for (season, defense, beh), g in games.groupby(["season", "defense", "behavior"]):
    s, n = g.s.to_numpy(), g.n.to_numpy()
    for t in TYPES:
        r = shift_stats(s, n, g[f"is_{t}"].fillna(0).to_numpy())
        if r:
            rows.append(dict(season=season, defense=defense, behavior=beh, offense_type=t, **r))
shifts = pd.DataFrame(rows)
shifts["era"] = shifts.season.map(era)


def bh(p):
    p = np.asarray(p); m = len(p); o = np.argsort(p)
    q = p[o] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(m); out[o] = np.minimum(q, 1)
    return out


shifts["q"] = shifts.groupby("era").p.transform(bh)

# empirical-Bayes shrinkage toward zero, per behavior x type x era
grp = shifts.groupby(["behavior", "offense_type", "era"])
tau2 = (grp["shift"].transform("var") - grp["se"].transform(lambda s: (s ** 2).mean())).clip(lower=0)
shifts["shrink_weight"] = tau2 / (tau2 + shifts["se"] ** 2)
shifts["shrunk"] = shifts["shift"] * shifts["shrink_weight"]

# ---------- 3. opponent-adjusted EPA ----------
neutral["exp_epa"] = np.nan
for season, g in neutral.groupby("season"):
    X = pd.concat([pd.get_dummies("o_" + g.offense), pd.get_dummies("d_" + g.defense),
                   (g.offense == g.home_team).astype(int).rename("home")], axis=1)
    model = RidgeCV(alphas=[10, 30, 100, 300, 1000, 3000]).fit(X, g.epa)
    neutral.loc[g.index, "exp_epa"] = model.predict(X)
epa_games = (neutral.groupby(["season", "defense", "game_id", "offense"] + [f"is_{t}" for t in TYPES])
             .agg(plays=("epa", "size"), epa=("epa", "mean"), exp_epa=("exp_epa", "mean"))
             .reset_index())
epa_games["epa_gap"] = epa_games.epa - epa_games.exp_epa


def boot_mean(x, w):
    x, w = np.asarray(x), np.asarray(w)
    if len(x) == 0:
        return np.nan, np.nan, np.nan
    idx = RNG.choice(len(x), (N_BOOT, len(x)))
    bm = (x[idx] * w[idx]).sum(1) / w[idx].sum(1)
    return (x * w).sum() / w.sum(), np.percentile(bm, 2.5), np.percentile(bm, 97.5)


out_rows = []
for (season, defense), g in epa_games.groupby(["season", "defense"]):
    for t in TYPES:
        sub = g[g[f"is_{t}"] == 1]
        if len(sub):
            m, lo, hi = boot_mean(sub.epa_gap, sub.plays)
            out_rows.append(dict(season=season, defense=defense, offense_type=t,
                                 games=len(sub), epa_gap=m, lo=lo, hi=hi))
outcomes = pd.DataFrame(out_rows)

# ---------- 4. WR1 target share gap ----------
pt = plays[plays.is_reg & (plays["pass"] == 1) & plays.receiver_player_id.notna()]
wr1 = otypes[["season", "offense", "wr1_id", "wr1_name"]]
tg = (pt.merge(wr1, on=["season", "offense"])
      .assign(is_wr1=lambda d: (d.receiver_player_id == d.wr1_id).astype(int))
      .groupby(["season", "offense", "defense", "game_id", "wr1_name"])
      .agg(targets=("is_wr1", "size"), wr1_targets=("is_wr1", "sum")).reset_index())
tot = tg.groupby(["season", "offense"])[["targets", "wr1_targets"]].transform("sum")
tg["share"] = tg.wr1_targets / tg.targets
tg["share_rest"] = (tot.wr1_targets - tg.wr1_targets) / (tot.targets - tg.targets)
tg["share_gap"] = tg.share - tg.share_rest
tg = tg.merge(otypes[["season", "offense", "is_wr1_dependent"]], on=["season", "offense"])

wr_rows = []
for (season, defense), g in tg[tg.is_wr1_dependent == 1].groupby(["season", "defense"]):
    m, lo, hi = boot_mean(g.share_gap, g.targets)
    wr_rows.append(dict(season=season, defense=defense, games=len(g), share_gap=m, lo=lo, hi=hi,
                        opponents=", ".join(f"{o} ({w})" for o, w in zip(g.offense, g.wr1_name))))
wr1_out = pd.DataFrame(wr_rows)

# ---------- 5. hypotheses ----------
results = {}

# H1: more significant shifts than chance
h1 = {}
for e, g in shifts.groupby("era"):
    h1[e] = dict(tests=len(g), share_p_under_05=round((g.p < 0.05).mean(), 4),
                 bh_discoveries_q10=int((g.q < 0.10).sum()))
results["H1"] = h1

# adaptiveness score per defense-season
adapt = (shifts[shifts.behavior != "pressure"].assign(abs_shrunk=lambda d: d.shrunk.abs())
         .groupby(["season", "defense", "era"]).abs_shrunk.mean()
         .rename("adaptiveness").reset_index())
adapt["rank"] = adapt.groupby("season").adaptiveness.rank(ascending=False).astype(int)

# H2: Patriots 2018-2023 vs league
mean_by_team = adapt[adapt.season.between(2018, 2023)].groupby("defense").adaptiveness.mean()
results["H2"] = dict(ne_mean=round(mean_by_team["NE"], 4),
                     ne_rank=int(mean_by_team.rank(ascending=False)["NE"]),
                     teams=len(mean_by_team),
                     league_median=round(mean_by_team.median(), 4))

# H3: year-to-year stability
a = adapt.pivot(index="defense", columns="season", values="adaptiveness")
pairs = pd.concat([pd.DataFrame({"x": a[s], "y": a[s + 1], "season": s})
                   for s in a.columns if s + 1 in a.columns]).dropna()
# exclude the 2022->2023 pair that crosses the data source change
pairs = pairs[pairs.season != 2022]
r = np.corrcoef(pairs.x, pairs.y)[0, 1]
boot = []
teams = pairs.index.unique()
for _ in range(N_BOOT):
    pick = RNG.choice(teams, len(teams))
    bb = pairs.loc[pick]
    boot.append(np.corrcoef(bb.x, bb.y)[0, 1])
results["H3"] = dict(r=round(r, 3), lo=round(np.percentile(boot, 2.5), 3),
                     hi=round(np.percentile(boot, 97.5), 3), pairs=len(pairs))

# H4: WR1 share gap vs WR1-dependent offenses, by the game's coverage shift
cov_dev = (games[games.behavior.isin(["man", "two_high"])]
           .assign(rate=lambda d: d.s / d.n)
           .assign(rate=lambda d: d.rate - d.groupby(["season", "defense", "behavior"]).rate.transform("mean"))
           .pivot_table(index=["season", "defense", "game_id"], columns="behavior", values="rate")
           .reset_index())
h4 = tg[tg.is_wr1_dependent == 1].merge(cov_dev, on=["season", "defense", "game_id"], how="left")
h4["heavy_coverage"] = (h4[["man", "two_high"]].max(axis=1) > 0.10)  # 10+ points above its own season norm
m1, lo1, hi1 = boot_mean(h4[h4.heavy_coverage].share_gap, h4[h4.heavy_coverage].targets)
m0, lo0, hi0 = boot_mean(h4[~h4.heavy_coverage].share_gap, h4[~h4.heavy_coverage].targets)
results["H4"] = dict(heavy_coverage_games=int(h4.heavy_coverage.sum()),
                     heavy_share_gap=round(m1, 4), heavy_lo=round(lo1, 4), heavy_hi=round(hi1, 4),
                     other_games=int((~h4.heavy_coverage).sum()),
                     other_share_gap=round(m0, 4), other_lo=round(lo0, 4), other_hi=round(hi0, 4))

# H5: game-level adaptation magnitude vs EPA gap
# pressure is left out: it is partly an outcome of the offense, not a defensive choice
dev = games[games.behavior != "pressure"].assign(rate=lambda d: d.s / d.n)
dev["season_mean"] = dev.groupby(["season", "defense", "behavior"]).rate.transform("mean")
dev["z"] = (dev.rate - dev.season_mean) / dev.groupby("behavior").rate.transform("std")
mag = dev.groupby(["season", "defense", "game_id"]).z.apply(lambda z: z.abs().mean()).rename("magnitude")
h5 = epa_games.merge(mag.reset_index(), on=["season", "defense", "game_id"]).dropna()
x, y = h5.magnitude.to_numpy(), h5.epa_gap.to_numpy()
slope = np.polyfit(x, y, 1)[0]
bs = [np.polyfit(x[i], y[i], 1)[0] for i in RNG.choice(len(x), (N_BOOT, len(x)))]
results["H5"] = dict(all=dict(games=len(h5), slope=round(slope, 4),
                     lo=round(np.percentile(bs, 2.5), 4), hi=round(np.percentile(bs, 97.5), 4)))
for e, g in h5.assign(era=h5.season.map(era)).groupby("era"):
    x, y = g.magnitude.to_numpy(), g.epa_gap.to_numpy()
    bs = [np.polyfit(x[i], y[i], 1)[0] for i in RNG.choice(len(x), (N_BOOT, len(x)))]
    results["H5"][e] = dict(games=len(g), slope=round(np.polyfit(x, y, 1)[0], 4),
                            lo=round(np.percentile(bs, 2.5), 4), hi=round(np.percentile(bs, 97.5), 4))

# ---------- 6. does adapting work? (H6 to H8, pre-registered 2026-12-06) ----------
# The 11 league moves and their directions, fixed in hypotheses.md from the
# exploration seasons. The assert below checks they still match the data.
MOVES = [("stacked_box", "run_heavy", +1), ("stacked_box", "elite_qb", -1),
         ("stacked_box", "wr1_dependent", -1), ("two_high", "run_heavy", -1),
         ("two_high", "wr1_dependent", +1), ("two_high", "elite_qb", +1),
         ("blitz", "run_heavy", +1), ("blitz", "elite_qb", -1),
         ("blitz", "wr1_dependent", -1), ("man", "te_heavy", -1),
         ("man", "wr1_dependent", -1)]
_lc = (shifts[(shifts.era == "exploration") & (shifts.behavior != "pressure")]
       .groupby(["behavior", "offense_type"])["shift"].agg(["mean", "sem"]))
_found = {(b, t, int(np.sign(r["mean"]))) for (b, t), r in _lc.iterrows()
          if abs(r["mean"] / r["sem"]) >= 2.5}
assert _found == set(MOVES), f"league moves changed: {sorted(_found ^ set(MOVES))}"
DIR = {(b, t): d for b, t, d in MOVES}


def boot_weights(n_games):
    """Game-level bootstrap as multinomial counts, one row per replicate."""
    return RNG.multinomial(n_games, np.full(n_games, 1 / n_games), size=N_BOOT)


# H6: play-level payoff of each move, per era
pl = neutral.copy()
pl["era"] = pl.season.map(era)
top_pers = pl.personnel_group.value_counts().index[:8]
pl["pers"] = pl.personnel_group.where(pl.personnel_group.isin(top_pers), "other").fillna("na")
pl["dist_d"] = pl.distance.astype(str)
CTRL = ["down", "dist_d", "field_zone", "score_bucket", "pers"]

h6_rows, h6_boot = [], {}
for e, ge in pl.groupby("era"):
    game_codes, game_ids = pd.factorize(ge.game_id)
    W = boot_weights(len(game_ids))
    base = pd.get_dummies(ge[CTRL].astype(str), drop_first=True).astype(float)
    season_d = pd.get_dummies(ge.season.astype(str), prefix="s").astype(float)
    for b, t, d in MOVES:
        m = ge[f"b_{b}"].notna().to_numpy()
        bb = ge[f"b_{b}"].to_numpy(dtype=float)[m]
        tt = ge[f"is_{t}"].fillna(0).to_numpy(dtype=float)[m]
        sd = season_d.to_numpy()[m]
        # season-specific behavior and type effects, one pooled interaction
        X = np.column_stack([np.ones(m.sum()), base.to_numpy()[m][:, base.to_numpy()[m].std(0) > 0],
                             ge.exp_epa.to_numpy()[m], sd[:, 1:], sd * bb[:, None], sd * tt[:, None],
                             bb * tt])
        y = ge.epa.to_numpy()[m]
        g = game_codes[m]
        k = X.shape[1]
        # per-game sufficient statistics, so each bootstrap replicate is one solve
        XtX = np.zeros((len(game_ids), k, k)); Xty = np.zeros((len(game_ids), k))
        np.add.at(XtX, g, X[:, :, None] * X[:, None, :]); np.add.at(Xty, g, X * y[:, None])
        coef = np.linalg.lstsq(XtX.sum(0), Xty.sum(0), rcond=None)[0][-1]
        A = np.einsum("rg,gij->rij", W, XtX); c = W @ Xty
        bcoef = np.array([np.linalg.lstsq(A[r], c[r], rcond=None)[0][-1] for r in range(N_BOOT)])
        pay, bpay = -d * coef, -d * bcoef
        n_t = int((tt * (1 - np.isnan(bb))).sum())
        p_two = min(1.0, 2 * min((bpay <= 0).mean(), (bpay >= 0).mean()) + 1 / N_BOOT)
        h6_rows.append(dict(era=e, behavior=b, offense_type=t, direction=d, plays_type=n_t,
                            payoff=pay, lo=np.percentile(bpay, 2.5), hi=np.percentile(bpay, 97.5),
                            p=p_two))
        h6_boot[(e, b, t)] = (n_t, bpay)
payoff = pd.DataFrame(h6_rows)
payoff["q"] = payoff.groupby("era").p.transform(bh)
results["H6"] = {}
for e, g in payoff.groupby("era"):
    w = g.plays_type.to_numpy() / g.plays_type.sum()
    avg_boot = sum(wi * h6_boot[(e, b, t)][1] for wi, b, t in zip(w, g.behavior, g.offense_type))
    results["H6"][e] = dict(moves=len(g), avg_payoff=round(float((w * g.payoff).sum()), 4),
                            lo=round(np.percentile(avg_boot, 2.5), 4),
                            hi=round(np.percentile(avg_boot, 97.5), 4),
                            moves_positive=int((g.payoff > 0).sum()),
                            bh_discoveries_q10=int((g.q < 0.10).sum()))

# H7: first-half alignment vs second-half EPA gap
pb = neutral[neutral.game_half.isin(["Half1", "Half2"])]
gkey = ["season", "defense", "game_id", "offense"]
half_n = pb.groupby(gkey + ["game_half"]).size().unstack(fill_value=0)
ok = half_n[(half_n.get("Half1", 0) >= 8) & (half_n.get("Half2", 0) >= 8)].index
otype_flags = otypes.set_index(["season", "offense"])[[f"is_{t}" for t in TYPES]]


def alignment(sub):
    """Per game: sum over behaviors of direction x (game rate - own other-games rate) / sd."""
    parts = []
    for b in [b for b in BEHAVIORS if b != "b_pressure"]:
        r = neutral[neutral[f"res_{b}"].notna()]
        season_tot = r.groupby(["season", "defense"])[f"res_{b}"].agg(["sum", "size"])
        game_tot = r.groupby(gkey)[f"res_{b}"].agg(["sum", "size"])
        s = sub[sub[f"res_{b}"].notna()].groupby(gkey)[f"res_{b}"].agg(["sum", "size"])
        st = season_tot.reindex(s.index.droplevel([2, 3])).to_numpy()
        gt = game_tot.reindex(s.index).to_numpy()
        loo = (st[:, 0] - gt[:, 0]) / (st[:, 1] - gt[:, 1])
        dev = s["sum"] / s["size"] - loo
        flags = otype_flags.reindex(pd.MultiIndex.from_arrays(
            [s.index.get_level_values(0), s.index.get_level_values(3)])).fillna(0).to_numpy()
        dirn = sum(flags[:, i] * DIR.get((b[2:], t), 0) for i, t in enumerate(TYPES))
        parts.append((dirn * dev / dev.std()).rename(b))
    df = pd.concat(parts, axis=1)
    typed = otype_flags.reindex(pd.MultiIndex.from_arrays(
        [df.index.get_level_values(0), df.index.get_level_values(3)])).sum(axis=1).to_numpy() > 0
    return df[typed].sum(axis=1, min_count=1)


def epa_gap(sub):
    g = sub.groupby(gkey).agg(epa=("epa", "mean"), exp=("exp_epa", "mean"))
    return g.epa - g.exp


def slope_ci(x, y):
    sl = np.polyfit(x, y, 1)[0]
    bs = [np.polyfit(x[i], y[i], 1)[0] for i in RNG.choice(len(x), (N_BOOT, len(x)))]
    return dict(games=len(x), slope=round(sl, 4), lo=round(np.percentile(bs, 2.5), 4),
                hi=round(np.percentile(bs, 97.5), 4))


h7 = pd.concat([alignment(pb[pb.game_half == "Half1"]).rename("aligned"),
                epa_gap(pb[pb.game_half == "Half2"]).rename("gap")], axis=1).dropna()
h7 = h7[h7.index.isin(ok)].reset_index()
h7["era"] = h7.season.map(era)
results["H7"] = {"all": slope_ci(h7.aligned.to_numpy(), h7.gap.to_numpy())}
for e, g in h7.groupby("era"):
    results["H7"][e] = slope_ci(g.aligned.to_numpy(), g.gap.to_numpy())
whole = pd.concat([alignment(neutral).rename("aligned"), epa_gap(neutral).rename("gap")],
                  axis=1).dropna()
results["H7"]["secondary_whole_game"] = slope_ci(whole.aligned.to_numpy(), whole.gap.to_numpy())
# positive control: defenses do make these moves, so mean alignment should be above zero
results["H7"]["mean_alignment"] = dict(first_half=round(h7.aligned.mean(), 3),
                                       whole_game=round(whole.aligned.mean(), 3),
                                       sd_first_half=round(h7.aligned.std(), 3))

# H8: each defense-season's own slope, shrunk, and its year-to-year stability
league_slope = np.polyfit(h7.aligned, h7.gap, 1)[0]
ds = []
for (season, defense), g in h7.groupby(["season", "defense"]):
    if len(g) < 6 or g.aligned.std() == 0:
        continue
    x, y = g.aligned.to_numpy(), g.gap.to_numpy()
    sl, ic = np.polyfit(x, y, 1)
    resid = y - (sl * x + ic)
    se = np.sqrt(resid.var(ddof=2) / ((x - x.mean()) ** 2).sum())
    ds.append(dict(season=season, defense=defense, era=era(season), games=len(g), slope=sl, se=se))
ds = pd.DataFrame(ds)
tau2 = max(ds.slope.var() - (ds.se ** 2).mean(), 0)
ds["shrink_weight"] = tau2 / (tau2 + ds.se ** 2)
ds["shrunk"] = league_slope + ds.shrink_weight * (ds.slope - league_slope)
# payoff: positive = adapting goes with less offense EPA for this defense
ds["payoff"] = -ds.shrunk
ds = ds.merge(adapt[["season", "defense", "adaptiveness"]], on=["season", "defense"], how="left")
pv = ds.pivot(index="defense", columns="season", values="payoff")
pairs8 = pd.concat([pd.DataFrame({"x": pv[s], "y": pv[s + 1], "season": s})
                    for s in pv.columns if s + 1 in pv.columns]).dropna()
pairs8 = pairs8[pairs8.season != 2022]
if tau2 > 0 and len(pairs8) > 2:
    r8 = np.corrcoef(pairs8.x, pairs8.y)[0, 1]
    teams8 = pairs8.index.unique(); boot8 = []
    for _ in range(N_BOOT):
        bb = pairs8.loc[RNG.choice(teams8, len(teams8))]
        boot8.append(np.corrcoef(bb.x, bb.y)[0, 1])
    results["H8"] = dict(r=round(r8, 3), lo=round(np.nanpercentile(boot8, 2.5), 3),
                         hi=round(np.nanpercentile(boot8, 97.5), 3), pairs=len(pairs8),
                         tau=round(np.sqrt(tau2), 4), defense_seasons=len(ds))
else:
    # no spread between defenses beyond sampling noise: every slope shrinks to the league's
    results["H8"] = dict(r=None, lo=None, hi=None, pairs=len(pairs8), tau=0.0,
                         defense_seasons=len(ds))
results["H8"]["corr_with_adaptiveness"] = round(ds[["payoff", "adaptiveness"]].corr().iloc[0, 1], 3) \
    if tau2 > 0 else None

# ---------- save ----------
shifts.to_parquet(B / "shifts.parquet", index=False)
adapt.to_parquet(B / "adaptiveness.parquet", index=False)
outcomes.to_parquet(B / "outcomes.parquet", index=False)
wr1_out.to_parquet(B / "wr1.parquet", index=False)
payoff.to_parquet(B / "payoff.parquet", index=False)
ds.to_parquet(B / "defense_payoff.parquet", index=False)
(B / "hypotheses_results.json").write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
