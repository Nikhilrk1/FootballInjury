#!/usr/bin/env bash
# Download the raw nflverse files into data/raw (about 250 MB).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/raw && cd data/raw
B=https://github.com/nflverse/nflverse-data/releases/download
for y in $(seq 2009 2025); do curl -fsSL -o "injuries_$y.csv" "$B/injuries/injuries_$y.csv"; done
for y in $(seq 2016 2025); do
  curl -fsSL -o "snap_counts_$y.csv"   "$B/snap_counts/snap_counts_$y.csv"
  curl -fsSL -o "roster_weekly_$y.csv" "$B/weekly_rosters/roster_weekly_$y.csv"
done
curl -fsSL -o players.csv "$B/players/players.csv"
curl -fsSL -o historical_contracts.parquet "$B/contracts/historical_contracts.parquet"
curl -fsSL -o games.csv https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv
echo "done: $(ls | wc -l) files in data/raw"
