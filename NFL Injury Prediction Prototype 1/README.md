# NFL Injury Prediction Prototype 1

Predicts, before kickoff, whether an NFL player will suffer a **new injury** in a game.
Data covers 2016–2025 (237,776 player-games, 7,320 injuries) from [nflverse](https://github.com/nflverse/nflverse-data).

## View the results website

The site is one self-contained HTML file, and all results are built into it. You don't need Python or a data download.

**Option A: open the file.** Double-click `site/index.html`, or run from a terminal:

```bash
cd "NFL Injury Prediction Prototype 1"
open site/index.html          # macOS
xdg-open site/index.html      # Linux
start site\index.html         # Windows
```

**Option B: run a local server.**

```bash
cd "NFL Injury Prediction Prototype 1"
python3 -m http.server 8000 --directory site
```

Then go to http://localhost:8000. Earlier designs are at `/v1-verbose/` and `/v2-lean/`.

## Results (test seasons 2021–2025)

| Model | PR-AUC | × random | Recall @ top 10% |
|---|---|---|---|
| Baseline (position injury rate) | 0.037 | 1.17× | 12.9% |
| Logistic Regression | **0.050** | 1.59× | **19.6%** |
| Random Forest | 0.049 | 1.55× | 18.7% |
| XGBoost | 0.049 | 1.56× | 18.5% |

The three classifiers are statistically tied, since their 95% confidence intervals overlap, and all three beat the baseline.
The full summary is in `outputs/evaluation_summary.txt`.

## Problem setup

- **Row:** one player in one game where he logged at least one snap.
- **Target:** ruled Out or Doubtful for the team's next game with a new injury, or placed on injured reserve.
  Illness, rest and personal absences don't count.
- **Features:** 19 of the 22 predictors in `Project.txt`, all known before kickoff. Relationship status,
  ethnicity and shoe model have no usable public data.
- **Validation:** hyperparameters tuned on 2019–2020. Each test season (2021–2025) is predicted by a model
  trained only on the seasons before it.

## Rebuild everything from raw data

```bash
cd "NFL Injury Prediction Prototype 1"
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # macOS also needs: brew install libomp
bash src/download_data.sh               # ~250 MB into data/raw
.venv/bin/python src/build_dataset.py   # -> data/processed/player_games.parquet
.venv/bin/python src/train_eval.py      # -> outputs/results.json, outputs/evaluation_summary.txt (~2 min)
.venv/bin/python src/build_site.py      # -> site/index.html
```

`data/processed/player_games.parquet` is included, so you can skip the download and the
dataset build and go straight to `train_eval.py`.

## Layout

```
Project.txt               original brief
src/download_data.sh      fetch raw nflverse files
src/build_dataset.py      raw files -> one row per player-game (labels + features)
src/stadiums.py           stadium coordinates for travel distance
src/train_eval.py         tuning, season-based evaluation, permutation importance
src/build_site.py         results.json -> site/index.html
outputs/                  results.json, evaluation_summary.txt
site/index.html           the results website (current design)
site/template.html        website template
site/v1-verbose, v2-lean  earlier website designs
```
