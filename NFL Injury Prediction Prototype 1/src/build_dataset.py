"""Build the player-game modeling table from raw nflverse files.

Unit of analysis: one row per (player, game) where the player logged >=1 snap.
Target `injured`: the player suffered a NEW injury in that game, observed as
  (a) listed Out/Doubtful on the injury report for the team's NEXT game while
      not already listed Questionable/Doubtful/Out for the same body part, OR
  (b) moved to Reserve/Injured (IR) on the roster for the team's next game.
Rows for a team's final game of a season are dropped (no next game to observe).

All features use information available BEFORE kickoff.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from stadiums import INTERNATIONAL, NAME_OVERRIDES, STADIUM_COORDS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
SEASONS = range(2016, 2026)          # completed seasons; 2016+ = consistent injury-report + roster regime
INJ_HISTORY = range(2009, 2026)      # injury reports go further back -> lifetime history

FRANCHISE = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
POS_GROUP = {
    "QB": "QB", "RB": "RB", "FB": "RB", "HB": "RB",
    "WR": "WR", "TE": "TE",
    "T": "OL", "G": "OL", "C": "OL", "OL": "OL", "OT": "OL", "OG": "OL",
    "DE": "DL", "DT": "DL", "NT": "DL", "DL": "DL",
    "LB": "LB", "ILB": "LB", "OLB": "LB", "MLB": "LB",
    "CB": "DB", "S": "DB", "SS": "DB", "FS": "DB", "DB": "DB", "SAF": "DB",
    "K": "ST", "P": "ST", "LS": "ST",
}
# Weekly rosters flag reserve lists as status == "RES" in every season; detailed codes only exist
# from 2020, so we use RES for consistency and drop the COVID-era non-injury codes.
NON_INJURY_RES = {"R02", "R59", "R62"}  # 2020 opt-out, COVID-19 reserve lists
NON_INJURY_BODY = r"illness|not injury|coach|personal|\brest\b|covid|non-football|suspen|nfi"


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def load_games():
    g = pd.read_csv(RAW / "games.csv")
    g = g[g.season.isin(SEASONS)].copy()
    g["stadium_id"] = g.stadium.map(NAME_OVERRIDES).fillna(g.stadium_id)
    g["gameday"] = pd.to_datetime(g.gameday)
    # surface: fill missing with the stadium's most common surface
    g["surface"] = g.surface.str.strip().replace("", np.nan)
    g["surface"] = g.surface.fillna(g.groupby("stadium_id").surface.transform(
        lambda s: s.mode().iloc[0] if s.notna().any() else np.nan))
    # one row per team per game
    rows = []
    for side, opp in (("home", "away"), ("away", "home")):
        t = g[["game_id", "season", "game_type", "week", "gameday", "weekday", "gametime",
               "location", "roof", "surface", "stadium_id", "div_game"]].copy()
        t["team"] = g[f"{side}_team"].replace(FRANCHISE)
        t["opponent"] = g[f"{opp}_team"].replace(FRANCHISE)
        t["is_home"] = int(side == "home")
        t["rest_days"] = g[f"{side}_rest"]
        rows.append(t)
    tg = pd.concat(rows, ignore_index=True)
    tg.loc[tg.location == "Neutral", "is_home"] = 0
    tg = tg.sort_values(["team", "gameday"])
    tg["next_week"] = tg.groupby(["team", "season"]).week.shift(-1)
    tg["team_game_num"] = tg.groupby(["team", "season"]).cumcount() + 1

    # travel distance from the team's home stadium (modal home venue that season)
    home = (tg[(tg.is_home == 1) & ~tg.stadium_id.isin(INTERNATIONAL)]
            .groupby(["season", "team"]).stadium_id.agg(lambda s: s.mode().iloc[0])
            .rename("home_stadium").reset_index())
    tg = tg.merge(home, on=["season", "team"], how="left")
    venue = tg.stadium_id.map(STADIUM_COORDS)
    base = tg.home_stadium.map(STADIUM_COORDS)
    missing = venue.isna() | base.isna()
    assert not missing.any(), tg.loc[missing, ["stadium_id", "home_stadium"]].drop_duplicates()
    tg["travel_km"] = haversine_km(base.str[0], base.str[1], venue.str[0], venue.str[1]).round(0)
    tg["is_international"] = tg.stadium_id.isin(INTERNATIONAL).astype(int)
    hh = tg.gametime.str.split(":", expand=True).astype(float)
    tg["kickoff_hour_et"] = hh[0] + hh[1] / 60
    tg["is_primetime"] = (tg.kickoff_hour_et >= 19).astype(int)
    tg["is_turf"] = (tg.surface != "grass").astype(int)
    tg["is_playoffs"] = (tg.game_type != "REG").astype(int)
    tg["roof"] = tg.roof.replace({"closed": "dome_or_closed", "dome": "dome_or_closed"})
    return tg


def load_snaps(players):
    s = pd.concat([pd.read_csv(RAW / f"snap_counts_{y}.csv") for y in SEASONS], ignore_index=True)
    pfr2gsis = players.dropna(subset=["pfr_id"]).drop_duplicates("pfr_id").set_index("pfr_id").gsis_id
    s["gsis_id"] = s.pfr_player_id.map(pfr2gsis)
    s["team"] = s.team.replace(FRANCHISE)
    s["snaps"] = s.offense_snaps + s.defense_snaps + s.st_snaps
    s = s[(s.snaps > 0) & s.gsis_id.notna()]
    s["usage_pct"] = s[["offense_pct", "defense_pct"]].max(axis=1)
    s["pos_group"] = s.position.map(POS_GROUP)
    return s[["game_id", "season", "week", "team", "gsis_id", "position", "pos_group",
              "snaps", "usage_pct", "st_pct"]]


def load_injury_reports():
    inj = pd.concat([pd.read_csv(RAW / f"injuries_{y}.csv") for y in INJ_HISTORY], ignore_index=True)
    inj = inj.dropna(subset=["gsis_id"])
    inj = inj.sort_values("date_modified").drop_duplicates(["season", "week", "gsis_id"], keep="last")
    inj["body_part"] = inj.report_primary_injury.fillna(inj.practice_primary_injury).str.lower().str.strip()
    return inj[["season", "week", "game_type", "gsis_id", "report_status", "practice_status", "body_part"]]


def load_weekly_rosters():
    cols = ["season", "week", "gsis_id", "status", "status_description_abbr", "weight", "height",
            "years_exp", "birth_date"]
    r = pd.concat([pd.read_csv(RAW / f"roster_weekly_{y}.csv", usecols=cols, low_memory=False)
                   for y in SEASONS], ignore_index=True)
    r = r.dropna(subset=["gsis_id"]).drop_duplicates(["season", "week", "gsis_id"], keep="last")
    r["on_ir"] = ((r.status == "RES") & ~r.status_description_abbr.isin(NON_INJURY_RES)).astype(int)
    return r


def load_contracts():
    c = pd.read_parquet(RAW / "historical_contracts.parquet")
    c = c.dropna(subset=["gsis_id"])
    c = c[c.year_signed > 1990][["gsis_id", "year_signed", "apy", "apy_cap_pct"]]
    c["year_signed"] = c.year_signed.astype("int64")
    return c.sort_values("year_signed")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    players = pd.read_csv(RAW / "players.csv", low_memory=False)
    tg = load_games()
    snaps = load_snaps(players)
    inj = load_injury_reports()
    ros = load_weekly_rosters()

    df = snaps.merge(tg.drop(columns=["season", "week"]), on=["game_id", "team"], how="inner")
    print("player-games with snaps:", len(df))

    # ---------- LABEL ----------
    df = df[df.next_week.notna()].copy()
    df["next_week"] = df.next_week.astype(int)
    cur = inj.rename(columns={"report_status": "cur_status", "practice_status": "cur_practice",
                              "body_part": "cur_body"}).drop(columns="game_type")
    nxt = inj[["season", "week", "gsis_id", "report_status", "body_part"]].rename(
        columns={"week": "next_week", "report_status": "next_status", "body_part": "next_body"})
    df = df.merge(cur, on=["season", "week", "gsis_id"], how="left")
    df = df.merge(nxt, on=["season", "next_week", "gsis_id"], how="left")
    rnext = ros[["season", "week", "gsis_id", "on_ir"]].rename(columns={"week": "next_week", "on_ir": "next_ir"})
    df = df.merge(rnext, on=["season", "next_week", "gsis_id"], how="left")
    rcur_ir = ros[["season", "week", "gsis_id", "on_ir"]].rename(columns={"on_ir": "cur_ir"})
    df = df.merge(rcur_ir, on=["season", "week", "gsis_id"], how="left")

    already_hurt = df.cur_status.isin(["Questionable", "Doubtful", "Out"]) & (df.cur_body == df.next_body)
    non_injury = df.next_body.fillna("").str.contains(NON_INJURY_BODY, regex=True)
    out_next = df.next_status.isin(["Out", "Doubtful"]) & ~already_hurt & ~non_injury
    df["injured"] = (out_next | ((df.next_ir == 1) & (df.cur_ir != 1))).astype(int)
    df["injury_body_part"] = np.where(df.injured == 1, df.next_body, None)

    # ---------- STATIC PLAYER ATTRIBUTES ----------
    p = players[["gsis_id", "birth_date", "height", "weight", "college_conference", "rookie_season"]]
    df = df.merge(p, on="gsis_id", how="left")
    rcur = ros[["season", "week", "gsis_id", "weight", "height", "years_exp", "birth_date"]].rename(
        columns={"weight": "r_weight", "height": "r_height", "birth_date": "r_birth"})
    df = df.merge(rcur, on=["season", "week", "gsis_id"], how="left")
    df["weight_lb"] = df.r_weight.fillna(df.weight)
    df["height_in"] = df.r_height.fillna(df.height)
    df["bmi"] = 703 * df.weight_lb / df.height_in ** 2
    bd = pd.to_datetime(df.birth_date.fillna(df.r_birth), errors="coerce")
    df["age"] = (df.gameday - bd).dt.days / 365.25
    df["years_exp"] = df.years_exp.fillna(df.season - df.rookie_season).clip(lower=0)
    df["college_conf"] = df.college_conference.fillna("Unknown")

    # ---------- SALARY: most recent contract signed on/before this season ----------
    con = load_contracts()
    df = df.sort_values("season")
    con = con.rename(columns={"year_signed": "season"})
    df = pd.merge_asof(df.sort_values("season"), con.sort_values("season"), on="season",
                       by="gsis_id", direction="backward")
    df["log_apy"] = np.log1p(df.apy)

    # ---------- PLAYER HISTORY (strictly prior games) ----------
    df = df.sort_values(["gsis_id", "gameday"]).reset_index(drop=True)
    gp = df.groupby("gsis_id")
    df["career_games"] = gp.cumcount()
    df["prior_injuries"] = gp.injured.cumsum() - df.injured
    df["days_since_last_game"] = gp.gameday.diff().dt.days
    last_inj_date = df.gameday.where(df.injured == 1)
    df["days_since_last_injury"] = (df.gameday - last_inj_date.groupby(df.gsis_id).shift(1).groupby(df.gsis_id).ffill()).dt.days
    gs = df.groupby(["gsis_id", "season"])
    df["prior_injuries_season"] = gs.injured.cumsum() - df.injured
    df["usage_last_game"] = gs.usage_pct.shift(1)
    df["st_pct_last_game"] = gs.st_pct.shift(1)
    df["snaps_avg_last3"] = gs.snaps.transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    df["snaps_avg_season"] = gs.snaps.transform(lambda s: s.shift(1).expanding().mean())
    df["usage_avg_season"] = gs.usage_pct.transform(lambda s: s.shift(1).expanding().mean())
    prev = df.groupby(["gsis_id", "season"]).injured.sum().rename("injuries_prev_season").reset_index()
    prev["season"] += 1
    df = df.merge(prev, on=["gsis_id", "season"], how="left")
    df["injuries_prev_season"] = df.injuries_prev_season.fillna(0)

    # Lifetime injury-report history back to 2009 (Out/Doubtful weeks before this game)
    hist = inj[inj.report_status.isin(["Out", "Doubtful"])][["gsis_id", "season", "week"]].copy()
    hist["key"] = hist.season * 100 + hist.week
    hist = hist.sort_values("key")
    hist["report_out_weeks_career"] = hist.groupby("gsis_id").cumcount() + 1
    df["key"] = df.season * 100 + df.week - 1  # strictly before this game's week
    df = pd.merge_asof(df.sort_values("key"), hist[["gsis_id", "key", "report_out_weeks_career"]],
                       on="key", by="gsis_id", direction="backward")
    df["report_out_weeks_career"] = df.report_out_weeks_career.fillna(0)

    # Current-week (pre-game) injury report
    df["listed_questionable"] = (df.cur_status == "Questionable").astype(int)
    df["listed_any"] = df.cur_status.notna().astype(int) | df.cur_practice.notna().astype(int)
    df["practice_dnp"] = df.cur_practice.fillna("").str.contains("Did Not").astype(int)
    df["practice_limited"] = df.cur_practice.fillna("").str.contains("Limited").astype(int)

    keep = [
        # ids / meta
        "game_id", "season", "week", "gameday", "gsis_id", "injured", "injury_body_part", "position",
        # 1 lifetime injury
        "prior_injuries", "prior_injuries_season", "injuries_prev_season", "days_since_last_injury",
        "report_out_weeks_career", "listed_questionable", "listed_any", "practice_dnp", "practice_limited",
        # 2 size
        "height_in", "weight_lb", "bmi",
        # 3 playing field
        "roof", "stadium_id",
        # 4 position, 5 team, 6 opponent
        "pos_group", "team", "opponent",
        # 7 age
        "age",
        # 8 time of day
        "kickoff_hour_et", "is_primetime",
        # 9 time of season
        "team_game_num",
        # 10 home/away
        "is_home",
        # 12 salary
        "log_apy", "apy_cap_pct",
        # 13 career length
        "years_exp", "career_games",
        # 14 college
        "college_conf",
        # 15 surface
        "is_turf",
        # 16 time from last game
        "rest_days", "days_since_last_game",
        # 18 average playtime
        "snaps_avg_last3", "snaps_avg_season",
        # 19 playoffs
        "is_playoffs",
        # 20 travel
        "travel_km", "is_international",
        # 22 usage
        "usage_last_game", "usage_avg_season", "st_pct_last_game",
    ]
    df = df[keep].sort_values(["season", "week", "game_id"]).reset_index(drop=True)
    df = df[df.pos_group.notna()]
    df.to_parquet(OUT / "player_games.parquet", index=False)
    print(df.shape)
    print("injury rate by season:\n", df.groupby("season").injured.agg(["mean", "sum", "size"]).round(4))
    print(df.isna().mean().round(3)[lambda s: s > 0])


if __name__ == "__main__":
    main()
