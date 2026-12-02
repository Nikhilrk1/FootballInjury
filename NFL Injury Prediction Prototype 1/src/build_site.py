"""Render site/template.html with outputs/results.json.

Writes:
  site/index.html            full standalone page (open in any browser / host anywhere)
  site/build/injury-risk.html  page body only (the Artifact publisher adds its own document shell)
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"


# (column, predictor label shown above it, decimals)
SAMPLE_COLS = [
    ("season", "meta", 0), ("week", "meta", 0), ("player", "meta", 0), ("pos_group", "#4", 0),
    ("team", "#5", 0), ("opponent", "#6", 0), ("is_home", "#10", 0), ("age", "#7", 1), ("bmi", "#2", 1),
    ("years_exp", "#13", 0), ("apy_cap_pct", "#12", 3), ("is_turf", "#15", 0), ("roof", "#3", 0),
    ("kickoff_hour_et", "#8", 2), ("rest_days", "#16", 0), ("travel_km", "#20", 0),
    ("usage_last_game", "#22", 2), ("snaps_avg_last3", "#18", 1), ("report_out_weeks_career", "#1", 0),
    ("listed_questionable", "#1", 0), ("injured", "target", 0), ("injury_body_part", "label", 0),
]


def build_sample(n_pos=4, n_neg=8, season=2025, seed=11):
    df = pd.read_parquet(ROOT / "data" / "processed" / "player_games.parquet")
    names = pd.read_csv(ROOT / "data" / "raw" / "players.csv", usecols=["gsis_id", "display_name"]).drop_duplicates("gsis_id")
    d = df[df.season == season]
    pick = pd.concat([d[d.injured == 1].sample(n_pos, random_state=seed), d[d.injured == 0].sample(n_neg, random_state=seed)])
    pick = pick.merge(names, on="gsis_id", how="left").rename(columns={"display_name": "player"})
    pick = pick.sort_values(["week", "team"]).reset_index(drop=True)
    rows = []
    for i, (_, r) in enumerate(pick.iterrows()):
        row = {"_i": i}
        for c, _, dec in SAMPLE_COLS:
            v = r[c]
            if pd.isna(v):
                row[c] = None
            elif isinstance(v, str):
                row[c] = v
            else:
                v = float(v)
                row[c] = int(v) if dec == 0 else round(v, dec)
        rows.append(row)
    cols = [{"name": c, "grp": g, "d": dec, "num": pd.api.types.is_numeric_dtype(pick[c])} for c, g, dec in SAMPLE_COLS]
    return {"columns": cols, "rows": rows, "n_rows": len(df), "n_cols": df.shape[1]}


def main():
    r = json.loads((ROOT / "outputs" / "results.json").read_text())
    r.pop("tuning", None)
    models = r["models"]
    clf = {k: v for k, v in models.items() if k != "baseline"}
    best_k = max(clf, key=lambda k: clf[k]["pooled"]["pr_auc"])
    best = clf[best_k]["pooled"]
    base = models["baseline"]["pooled"]
    prev = r["prevalence_test"]
    eda = r["eda"]
    cal = r["calibration_xgb"]

    lo = min(m["pooled"]["pr_auc_ci"][1] for m in clf.values())
    hi = max(m["pooled"]["pr_auc_ci"][0] for m in clf.values())
    tied = hi <= lo
    ranked = sorted(clf, key=lambda k: -clf[k]["pooled"]["pr_auc"])
    tie_note = ("CLASSIFIER 95% CIS OVERLAP: STATISTICALLY TIED. ALL BEAT THE BASELINE." if tied
                else f"{clf[ranked[0]]['name'].upper()} LEADS.") 
    r["sample"] = build_sample()
    used = [p for p in r["predictors"] if p["used"]]
    tokens = {
        "GENERATED": r["generated"],
        "S0": str(eda["seasons"][0]), "S1": str(eda["seasons"][1]),
        "T0": str(r["protocol"]["test_seasons"][0]), "T1": str(r["protocol"]["test_seasons"][-1]),
        "ROWS": f"{eda['rows']:,}", "INJ": f"{eda['injuries']:,}",
        "ONE_IN": str(round(1 / best["precision_top10"])),
        "BEST_PR": f"{best['pr_auc']:.3f}", "BEST_NAME": clf[best_k]["name"],
        "LIFT_BASE": f"{best['pr_auc'] / base['pr_auc']:.2f}", "BASE_PR": f"{base['pr_auc']:.3f}",
        "BEST_REC": f"{best['recall_top10'] * 100:.0f}%",
        "PREV": f"{prev * 100:.1f}%",
        "ACC_TRIVIAL": f"{(1 - prev) * 100:.1f}%",
        "N_USED": str(len(used)), "N_COLS": str(sum(len(p["features"]) for p in used)),
        "N_TEST": f"{r['n_test']:,}",
        "TIE_NOTE": tie_note,
        "DECILE_NOTE": (
            f"Players in XGBoost's top tier were injured {cal[-1]['obs'] * 100:.1f}% of the time, "
            f"{cal[-1]['obs'] / cal[0]['obs']:.0f}× the bottom tier ({cal[0]['obs'] * 100:.1f}%), and each tier's predicted "
            "rate lands close to what happened. So the scores rank players correctly, but even the riskiest tier stays "
            "below 1 in 15."),
        "SAMPLE_CAP": (f"{len(r['sample']['rows'])} of {r['sample']['n_rows']:,} rows · {len(r['sample']['columns'])} of "
                       f"{r['sample']['n_cols']} columns"),
        "EQ": "=" * 240,
        "RUNTIME": f"{r['runtime_s'] / 60:.0f} min",
    }
    html = (SITE / "template.html").read_text()
    for k, v in tokens.items():
        html = html.replace("{{" + k + "}}", v)
    assert "{{" not in html, html[html.index("{{") - 40: html.index("{{") + 40]
    html = html.replace("/*DATA*/null", json.dumps(r, separators=(",", ":")))

    (SITE / "build").mkdir(exist_ok=True)
    (SITE / "build" / "injury-risk.html").write_text(html)
    head, body = html.split("<style>", 1)
    style, rest = body.split("</style>", 1)
    full = ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">\n"
            f"{head}<style>{style}</style>\n</head>\n<body>\n{rest}\n</body>\n</html>\n")
    (SITE / "index.html").write_text(full)
    print("wrote site/index.html and site/build/injury-risk.html", f"({len(full) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
