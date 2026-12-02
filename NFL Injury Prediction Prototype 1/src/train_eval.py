"""Train, tune and evaluate injury-risk classifiers with season-based splits.

Protocol (no season ever sees its own or future data):
  * Tuning   : validation seasons 2019, 2020 -> train on 2016..S-1, pick params by mean PR-AUC.
  * Testing  : expanding-window folds, test seasons 2021..2025 -> train on 2016..S-1.
  * Baseline : historical injury rate of the player's position group (training seasons only).
Metrics: PR-AUC (average precision), recall & precision when flagging the riskiest 10% of
player-games, ROC-AUC. Pooled results come from concatenating the 5 test seasons.
"""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "processed" / "player_games.parquet"
OUT = ROOT / "outputs"
SEED = 7
VAL_SEASONS = [2019, 2020]
TEST_SEASONS = [2021, 2022, 2023, 2024, 2025]
FIRST_SEASON = 2016
TOP_FRAC = 0.10

# The project's 22 candidate predictors -> engineered columns (empty = no reliable public data).
PREDICTORS = [
    (1, "Lifetime injury data", ["prior_injuries", "prior_injuries_season", "injuries_prev_season",
                                 "days_since_last_injury", "report_out_weeks_career", "listed_questionable",
                                 "listed_any", "practice_dnp", "practice_limited"]),
    (2, "Size (height, weight, BMI)", ["height_in", "weight_lb", "bmi"]),
    (3, "Playing field", ["roof", "stadium_id"]),
    (4, "Position", ["pos_group"]),
    (5, "Team", ["team"]),
    (6, "Opposing team", ["opponent"]),
    (7, "Age", ["age"]),
    (8, "Time of day", ["kickoff_hour_et", "is_primetime"]),
    (9, "Time of season", ["team_game_num"]),
    (10, "Home vs away", ["is_home"]),
    (11, "Relationship status", []),
    (12, "Salary", ["log_apy", "apy_cap_pct"]),
    (13, "Career length", ["years_exp", "career_games"]),
    (14, "College", ["college_conf"]),
    (15, "Turf vs grass", ["is_turf"]),
    (16, "Time from last game", ["rest_days", "days_since_last_game"]),
    (17, "Ethnic demographics", []),
    (18, "Average playtime", ["snaps_avg_last3", "snaps_avg_season"]),
    (19, "Playoffs vs regular season", ["is_playoffs"]),
    (20, "Away-game travel distance", ["travel_km", "is_international"]),
    (21, "Shoe model", []),
    (22, "Usage rate (per game)", ["usage_last_game", "usage_avg_season", "st_pct_last_game"]),
]
CATEGORICAL = ["roof", "stadium_id", "pos_group", "team", "opponent", "college_conf"]
FEATURES = [c for _, _, cols in PREDICTORS for c in cols]
NUMERIC = [c for c in FEATURES if c not in CATEGORICAL]


def preprocessor(scale):
    num = [SimpleImputer(strategy="median", add_indicator=True)] + ([StandardScaler()] if scale else [])
    return ColumnTransformer([
        ("num", make_pipeline(*num), NUMERIC),
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50, sparse_output=False), CATEGORICAL),
    ])


def make_model(name, params):
    if name == "logreg":
        clf = LogisticRegression(max_iter=2000, class_weight="balanced", **params)
    elif name == "rf":
        clf = RandomForestClassifier(n_estimators=300, max_features="sqrt", class_weight="balanced_subsample",
                                     n_jobs=-1, random_state=SEED, **params)
    elif name == "xgb":
        clf = XGBClassifier(learning_rate=0.03, subsample=0.8, colsample_bytree=0.7, min_child_weight=10,
                            eval_metric="aucpr", tree_method="hist", n_jobs=-1, random_state=SEED, **params)
    return Pipeline([("prep", preprocessor(scale=name == "logreg")), ("clf", clf)])


GRIDS = {
    "logreg": [{"C": c} for c in (0.003, 0.03, 0.3)],
    "rf": [{"max_depth": d, "min_samples_leaf": l} for d in (10, 16) for l in (25, 100)],
    "xgb": [{"max_depth": d, "n_estimators": n} for d in (3, 5) for n in (300, 700)],
}
NAMES = {"baseline": "Baseline (position rate)", "logreg": "Logistic Regression",
         "rf": "Random Forest", "xgb": "XGBoost"}


def baseline_predict(train, test):
    rates = train.groupby("pos_group").injured.mean()
    return test.pos_group.map(rates).fillna(train.injured.mean()).to_numpy()


def metrics(y, p, frac=TOP_FRAC):
    k = max(1, int(round(frac * len(y))))
    top = np.argsort(-p, kind="stable")[:k]
    tp = y[top].sum()
    return {
        "pr_auc": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "recall_top10": float(tp / y.sum()),
        "precision_top10": float(tp / k),
        "prevalence": float(y.mean()),
        "n": int(len(y)), "injuries": int(y.sum()),
    }


def split(df, season):
    return df[(df.season >= FIRST_SEASON) & (df.season < season)], df[df.season == season]


def tune(df):
    best = {}
    log = {}
    for name, grid in GRIDS.items():
        scores = []
        for params in grid:
            s = []
            for vs in VAL_SEASONS:
                tr, va = split(df, vs)
                m = make_model(name, params).fit(tr[FEATURES], tr.injured)
                s.append(average_precision_score(va.injured, m.predict_proba(va[FEATURES])[:, 1]))
            scores.append(float(np.mean(s)))
            print(f"  tune {name} {params} -> val PR-AUC {scores[-1]:.4f}", flush=True)
        best[name] = grid[int(np.argmax(scores))]
        log[name] = [{"params": g, "val_pr_auc": sc} for g, sc in zip(grid, scores)]
    return best, log


def group_permutation_importance(model, test, rng, repeats=3):
    y = test.injured.to_numpy()
    base = average_precision_score(y, model.predict_proba(test[FEATURES])[:, 1])
    out = {}
    for num, label, cols in PREDICTORS:
        if not cols:
            continue
        drops = []
        for _ in range(repeats):
            X = test[FEATURES].copy()
            idx = rng.permutation(len(X))
            X[cols] = X[cols].to_numpy()[idx]  # shuffle the group jointly
            drops.append(base - average_precision_score(y, model.predict_proba(X)[:, 1]))
        out[num] = float(np.mean(drops))
    return out


def bootstrap_ci(y, p, iters=300, seed=SEED):
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(iters):
        i = rng.integers(0, len(y), len(y))
        vals.append(average_precision_score(y[i], p[i]))
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def pr_curve_points(y, p, n=120):
    prec, rec, _ = precision_recall_curve(y, p)
    order = np.argsort(rec)
    rec, prec = rec[order], prec[order]
    grid = np.linspace(0, 1, n)
    # interpolated (max precision at recall >= r), the standard step-wise PR envelope
    env = np.maximum.accumulate(prec[::-1])[::-1]
    return [[round(float(r), 4), round(float(np.interp(r, rec, env)), 4)] for r in grid]


def describe(df):
    d = df[df.season >= FIRST_SEASON]

    def rate(col, order=None):
        g = d.groupby(col).injured.agg(["mean", "size", "sum"]).reset_index()
        if order is not None:
            g = g.set_index(col).loc[order].reset_index()
        return [{"k": str(r[col]), "rate": round(float(r["mean"]), 5), "n": int(r["size"]),
                 "inj": int(r["sum"])} for _, r in g.iterrows()]

    d = d.assign(rest_bucket=pd.cut(d.rest_days, [0, 5, 8, 12, 99], labels=["<=5 (TNF)", "6-8", "9-12", "13+ (bye)"]),
                 age_bucket=pd.cut(d.age, [0, 24, 27, 30, 33, 60], labels=["<24", "24-26", "27-29", "30-32", "33+"]),
                 surface=np.where(d.is_turf == 1, "turf", "grass"),
                 game_type=np.where(d.is_playoffs == 1, "playoffs", "regular"),
                 report=np.select([d.practice_dnp == 1, d.listed_questionable == 1, d.listed_any == 1],
                                  ["DNP in practice", "listed questionable", "on report, other"], "not on report"))
    bp = (d[d.injured == 1].injury_body_part.fillna("(placed on IR, unspecified)")
          .str.replace(r"^(right|left) ", "", regex=True).replace({"rib": "ribs", "quadriceps": "quadricep"}))
    return {
        "rows": int(len(d)), "players": int(d.gsis_id.nunique()), "games": int(d.game_id.nunique()),
        "injuries": int(d.injured.sum()), "rate": float(d.injured.mean()),
        "seasons": [int(d.season.min()), int(d.season.max())],
        "by_season": rate("season"),
        "by_position": sorted(rate("pos_group"), key=lambda r: -r["rate"]),
        "by_surface": rate("surface"),
        "by_game_type": rate("game_type"),
        "by_rest": rate("rest_bucket", ["<=5 (TNF)", "6-8", "9-12", "13+ (bye)"]),
        "by_age": rate("age_bucket", ["<24", "24-26", "27-29", "30-32", "33+"]),
        "by_report": rate("report", ["not on report", "on report, other", "listed questionable", "DNP in practice"]),
        "by_game_num": rate("team_game_num"),
        "body_parts": [{"k": k, "n": int(v)} for k, v in bp.value_counts().head(12).items()],
    }


def main():
    OUT.mkdir(exist_ok=True)
    t0 = time.time()
    df = pd.read_parquet(DATA)
    print(f"{len(df):,} rows, {len(FEATURES)} engineered features across "
          f"{sum(1 for p in PREDICTORS if p[2])}/22 predictors")

    print("== tuning on validation seasons", VAL_SEASONS)
    best, tune_log = tune(df)
    print("best:", best)

    rng = np.random.default_rng(SEED)
    per_season = {k: [] for k in NAMES}
    pooled_p = {k: [] for k in NAMES}
    pooled_y = []
    importance = []
    calib_rows = []
    for ts in TEST_SEASONS:
        tr, te = split(df, ts)
        y = te.injured.to_numpy()
        pooled_y.append(y)
        preds = {"baseline": baseline_predict(tr, te)}
        for name in ("logreg", "rf", "xgb"):
            m = make_model(name, best[name]).fit(tr[FEATURES], tr.injured)
            preds[name] = m.predict_proba(te[FEATURES])[:, 1]
            if name == "xgb":
                importance.append(group_permutation_importance(m, te, rng))
                calib_rows.append(pd.DataFrame({"p": preds[name], "y": y}))
        for k, p in preds.items():
            per_season[k].append({"season": ts, **metrics(y, p)})
            pooled_p[k].append(p)
        print(f"  {ts}: " + "  ".join(f"{k}={per_season[k][-1]['pr_auc']:.4f}" for k in NAMES), flush=True)

    y_all = np.concatenate(pooled_y)
    results = {}
    for k in NAMES:
        p_all = np.concatenate(pooled_p[k])
        # pooled metrics use per-season ranking for the top-10% rule (alerts are issued within a season)
        seasons = per_season[k]
        flagged_tp = sum(s["recall_top10"] * s["injuries"] for s in seasons)
        flagged_n = sum(round(TOP_FRAC * s["n"]) for s in seasons)
        results[k] = {
            "name": NAMES[k],
            "params": best.get(k, {}),
            "pooled": {
                "pr_auc": float(average_precision_score(y_all, p_all)),
                "pr_auc_ci": bootstrap_ci(y_all, p_all),
                "roc_auc": float(roc_auc_score(y_all, p_all)),
                "recall_top10": float(flagged_tp / y_all.sum()),
                "precision_top10": float(flagged_tp / flagged_n),
                "mean_season_pr_auc": float(np.mean([s["pr_auc"] for s in seasons])),
            },
            "per_season": seasons,
            "pr_curve": pr_curve_points(y_all, p_all),
        }

    imp = {num: float(np.mean([f[num] for f in importance])) for num in importance[0]}
    cal = pd.concat(calib_rows)
    cal["bin"] = pd.qcut(cal.p.rank(method="first"), 10, labels=False)
    calib = cal.groupby("bin").agg(pred=("p", "mean"), obs=("y", "mean"), n=("y", "size")).reset_index()

    summary = {
        "generated": time.strftime("%Y-%m-%d"),
        "protocol": {"first_season": FIRST_SEASON, "val_seasons": VAL_SEASONS, "test_seasons": TEST_SEASONS,
                     "top_frac": TOP_FRAC},
        "prevalence_test": float(y_all.mean()),
        "n_test": int(len(y_all)), "injuries_test": int(y_all.sum()),
        "models": results,
        "tuning": tune_log,
        "predictors": [{"num": n, "label": l, "features": c, "used": bool(c),
                        "importance": imp.get(n)} for n, l, c in PREDICTORS],
        "calibration_xgb": calib.round(5).to_dict(orient="records"),
        "eda": describe(df),
        "runtime_s": round(time.time() - t0, 1),
    }
    (OUT / "results.json").write_text(json.dumps(summary, indent=1))

    # plain-text evaluation summary
    lines = ["NFL PER-GAME INJURY RISK — EVALUATION SUMMARY",
             f"test seasons {TEST_SEASONS[0]}-{TEST_SEASONS[-1]} | {len(y_all):,} player-games | "
             f"{int(y_all.sum()):,} injuries | prevalence {y_all.mean():.4f}", "",
             f"{'model':<26}{'PR-AUC':>9}{'95% CI':>18}{'lift':>7}{'ROC-AUC':>9}{'recall@10%':>12}{'prec@10%':>10}"]
    for k in NAMES:
        r = results[k]["pooled"]
        lines.append(f"{NAMES[k]:<26}{r['pr_auc']:>9.4f}   [{r['pr_auc_ci'][0]:.4f}, {r['pr_auc_ci'][1]:.4f}]"
                     f"{r['pr_auc'] / y_all.mean():>6.2f}x{r['roc_auc']:>9.4f}{r['recall_top10']:>12.3f}"
                     f"{r['precision_top10']:>10.3f}")
    lines += ["", "per-season PR-AUC:", "season  " + "".join(f"{NAMES[k][:14]:>16}" for k in NAMES)]
    for i, ts in enumerate(TEST_SEASONS):
        lines.append(f"{ts}    " + "".join(f"{per_season[k][i]['pr_auc']:>16.4f}" for k in NAMES))
    lines += ["", "XGBoost group permutation importance (drop in PR-AUC):"]
    for n, l, c in sorted(PREDICTORS, key=lambda p: -(imp.get(p[0]) or -1)):
        lines.append(f"  #{n:<3}{l:<30}" + (f"{imp[n]:+.4f}" if n in imp else "not available"))
    (OUT / "evaluation_summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
