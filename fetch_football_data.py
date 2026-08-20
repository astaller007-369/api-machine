"""
fetch_football_data.py
=======================

Pulls football (soccer) match data from TheStatsAPI for one or more
leagues and saves clean CSV files - one CSV per league, containing both
finished matches and upcoming fixtures (a "status" column tells them apart).

HOW TO USE (see README.md for the full step-by-step version):
    1. Put your API key in a file called `.env` (see .env.example).
    2. Edit the LEAGUES list below to the (league, country) pairs you want.
    3. Run:  python fetch_football_data.py

38 leagues are already pre-filled below, so if that list covers what you
need you can skip step 2 entirely and go straight to running the script.

WHAT THIS SCRIPT DOES, IN PLAIN ENGLISH
----------------------------------------
1. Looks up the ID for each league you listed (e.g. "Premier League" -> comp_3039).
2. Downloads the list of finished matches and the list of upcoming/scheduled
   matches for that league.
3. For every FINISHED match, downloads its detailed statistics
   (shots on target, big chances, red cards, etc).
4. Writes one CSV file per league into the `output/` folder, with one row
   per match. Upcoming matches get a row too, just with the stat columns
   left blank (because the match hasn't happened yet).

Everything downloaded from the API is cached to disk in the `cache/`
folder. If you run the script again, it reuses the cached files instead
of re-downloading them, so re-runs are fast and don't waste your API quota.
"""

import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# 1. SETTINGS - edit these to change what the script fetches
# ---------------------------------------------------------------------------

# Add or remove leagues here. Each entry is (league_name, country).
# The country is included because a lot of league names are reused across
# countries (there's a "Serie A" in both Italy and Brazil, a "Bundesliga"
# in both Germany and Austria, a "Premier League" in England, South Africa
# AND Russia, etc.) - without the country, the script could grab the wrong
# one. If a lookup fails, the script automatically retries without the
# country filter and warns you, in case the country spelling doesn't match
# what the API expects.
LEAGUES = [
    ("Premier Soccer League", "South Africa"),
    ("Championship", "England"),
    ("Premier League", "England"),
    ("La Liga", "Spain"),
    ("Segunda Division", "Spain"),
    ("Bundesliga", "Germany"),
    ("2. Bundesliga", "Germany"),
    ("Serie A", "Italy"),
    ("Serie B", "Italy"),
    ("Ligue 1", "France"),
    ("Ligue 2", "France"),
    ("Bundesliga", "Austria"),
    ("Pro League", "Belgium"),
    ("Challenger Pro League", "Belgium"),
    ("Serie A", "Brazil"),
    ("Serie B", "Brazil"),
    ("Premier League", "Canada"),
    ("HNL", "Croatia"),
    ("Superliga", "Denmark"),
    ("Premier Division", "Ireland"),
    ("J1 League", "Japan"),
    ("Eredivisie", "Netherlands"),
    ("Eerste Divisie", "Netherlands"),
    ("Eliteserien", "Norway"),
    ("Ekstraklasa", "Poland"),
    ("Premier League", "Russia"),
    ("Liga Portugal 2", "Portugal"),
    ("Allsvenskan", "Sweden"),
    ("Super League", "Switzerland"),
    ("Challenge League", "Switzerland"),
    ("Super League", "China"),
    ("Primera Division", "Chile"),
    ("League One", "China"),
    ("Serie A", "Ecuador"),
    ("Liga 1", "Peru"),
    ("Primera A", "Colombia"),
    ("Super Liga", "Slovakia"),
    ("First League", "Czech Republic"),
]

# How many API requests per minute you're allowed to make. Check your
# TheStatsAPI plan (120 / 300 / 1000 per minute) and set this a little
# below your actual limit to stay safe. 60 is a conservative default.
REQUESTS_PER_MINUTE = 60

# ---------------------------------------------------------------------------
# Everything below this line is the machinery - you shouldn't need to
# touch it unless you want to change how the script behaves.
# ---------------------------------------------------------------------------

BASE_URL = "https://api.thestatsapi.com/api"

SCRIPT_DIR = Path(__file__).resolve().parent
CACHE_DIR = SCRIPT_DIR / "cache"
OUTPUT_DIR = SCRIPT_DIR / "output"

SLEEP_BETWEEN_REQUESTS = 60.0 / REQUESTS_PER_MINUTE

CSV_COLUMNS = [
    "competition_id",
    "competition_name",
    "match_id",
    "match_date_utc",
    "status",
    "home_team",
    "away_team",
    "home_goals",
    "away_goals",
    "home_shots_on_target",
    "away_shots_on_target",
    "home_big_chances",
    "away_big_chances",
    "home_box_touches",
    "away_box_touches",
    "home_red_cards",
    "away_red_cards",
    "home_ground_duels_won_pct",
    "away_ground_duels_won_pct",
    "home_aerial_duels_won_pct",
    "away_aerial_duels_won_pct",
    "home_tackles_won_pct",
    "away_tackles_won_pct",
    "home_dribbles_pct",
    "away_dribbles_pct",
]


def get_api_key() -> str:
    """Load THESTATSAPI_KEY from a .env file (or the environment) and
    stop with a clear error message if it's missing."""
    load_dotenv(SCRIPT_DIR / ".env")
    key = os.environ.get("THESTATSAPI_KEY")
    if not key:
        sys.exit(
            "ERROR: THESTATSAPI_KEY is not set.\n"
            "Create a file named '.env' next to this script containing:\n"
            "    THESTATSAPI_KEY=your_key_here\n"
            "(see .env.example for a template)"
        )
    return key


def _cache_path(endpoint: str, params: dict) -> Path:
    """Build a stable, unique cache filename for a given API call."""
    key_source = endpoint + "?" + json.dumps(params or {}, sort_keys=True)
    digest = hashlib.sha256(key_source.encode("utf-8")).hexdigest()[:24]
    safe_endpoint = endpoint.strip("/").replace("/", "_")
    return CACHE_DIR / f"{safe_endpoint}__{digest}.json"


def api_get(session: requests.Session, endpoint: str, params: dict = None) -> dict:
    """
    Call one TheStatsAPI endpoint and return the parsed JSON.

    Uses a local on-disk cache: if we've already fetched this exact
    endpoint+params combo before, we reuse the saved copy instead of
    hitting the network again. This makes re-runs fast and saves your
    rate-limit budget. Cache writes go to a temp file and are then moved
    into place, so it's safe even if two requests are running at once
    (e.g. two people using a deployed web version at the same time).
    """
    params = params or {}
    cache_file = _cache_path(endpoint, params)

    if cache_file.exists():
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)

    url = BASE_URL + endpoint
    # Be polite to the API - wait a little between every real request.
    time.sleep(SLEEP_BETWEEN_REQUESTS)

    response = session.get(url, params=params, timeout=30)
    response.raise_for_status()
    data = response.json()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_file = cache_file.with_suffix(".tmp")
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp_file, cache_file)

    return data


def get_all_pages(session: requests.Session, endpoint: str, params: dict = None) -> list:
    """Fetch every page of a paginated list endpoint and return the
    combined list of items from data[]."""
    params = dict(params or {})
    params.setdefault("per_page", 100)
    params["page"] = 1

    all_items = []
    while True:
        result = api_get(session, endpoint, params)
        items = result.get("data", [])
        all_items.extend(items)

        meta = result.get("meta", {})
        total_pages = meta.get("total_pages", 1)
        if params["page"] >= total_pages:
            break
        params["page"] += 1

    return all_items


def _search_competitions(session: requests.Session, league_name: str, country: str = None) -> list:
    params = {"search": league_name, "per_page": 100}
    if country:
        params["country"] = country
    result = api_get(session, "/football/competitions", params)
    return result.get("data", [])


def find_competition(session: requests.Session, league_name: str, country: str = None, log=print) -> dict:
    """Look up a competition by (partial) name, optionally narrowed to a
    country (important since many league names, like 'Serie A' or
    'Bundesliga', are reused across multiple countries). Prefers an exact
    case-insensitive name match; otherwise takes the first search result.

    If a country filter is given but returns nothing, retries without it
    and warns you - the country spelling the API expects might differ
    from what you typed (e.g. 'Czechia' vs 'Czech Republic')."""
    candidates = _search_competitions(session, league_name, country)

    if not candidates and country:
        log(f"  (no match for '{league_name}' in country='{country}' - retrying without the country filter)")
        candidates = _search_competitions(session, league_name, None)

    if not candidates:
        raise ValueError(f"no competition found matching '{league_name}'.")

    # Prefer an exact name match within the right country, if we filtered by one.
    for c in candidates:
        if c["name"].lower() == league_name.lower():
            if not country or (c.get("country") or "").lower() == country.lower():
                return c

    if country:
        for c in candidates:
            if (c.get("country") or "").lower() == country.lower():
                return c
        log(
            f"  WARNING: none of the results for '{league_name}' are tagged "
            f"country='{country}' - using the first match anyway. Please check "
            f"the CSV's competition_name column to confirm it's the right league."
        )

    return candidates[0]


def safe_get(d: dict, dotted_path: str):
    """Walk a nested dict using a dotted path like 'overview.red_cards.all.home'.
    Returns None (instead of raising) if any step along the way is
    missing - this is how we handle scheduled matches (no stats yet)
    or stat fields the API returns as null."""
    current = d
    for step in dotted_path.split("."):
        if not isinstance(current, dict) or step not in current:
            return None
        current = current[step]
    return current


def fetch_match_stats(session: requests.Session, match_id: str) -> dict:
    """Fetch per-match statistics, returning an all-None dict if the
    stats aren't available (e.g. very new match, or API hiccup) instead
    of crashing the whole run."""
    try:
        result = api_get(session, f"/football/matches/{match_id}/stats")
        return result.get("data", {}) or {}
    except requests.HTTPError:
        return {}


def build_row(competition: dict, match: dict, stats: dict) -> dict:
    score = match.get("score") or {}

    return {
        "competition_id": competition["id"],
        "competition_name": competition["name"],
        "match_id": match["id"],
        "match_date_utc": match.get("utc_date"),
        "status": match.get("status"),
        "home_team": safe_get(match, "home_team.name"),
        "away_team": safe_get(match, "away_team.name"),
        "home_goals": score.get("home"),
        "away_goals": score.get("away"),
        "home_shots_on_target": safe_get(stats, "overview.shots_on_target.all.home"),
        "away_shots_on_target": safe_get(stats, "overview.shots_on_target.all.away"),
        "home_big_chances": safe_get(stats, "overview.big_chances.all.home"),
        "away_big_chances": safe_get(stats, "overview.big_chances.all.away"),
        "home_box_touches": safe_get(stats, "attack.touches_in_penalty_area.all.home"),
        "away_box_touches": safe_get(stats, "attack.touches_in_penalty_area.all.away"),
        "home_red_cards": safe_get(stats, "overview.red_cards.all.home"),
        "away_red_cards": safe_get(stats, "overview.red_cards.all.away"),
        "home_ground_duels_won_pct": safe_get(stats, "duels.ground_duels_percentage.all.home"),
        "away_ground_duels_won_pct": safe_get(stats, "duels.ground_duels_percentage.all.away"),
        "home_aerial_duels_won_pct": safe_get(stats, "duels.aerial_duels_percentage.all.home"),
        "away_aerial_duels_won_pct": safe_get(stats, "duels.aerial_duels_percentage.all.away"),
        "home_tackles_won_pct": safe_get(stats, "defending.tackles_won_percentage.all.home"),
        "away_tackles_won_pct": safe_get(stats, "defending.tackles_won_percentage.all.away"),
        "home_dribbles_pct": safe_get(stats, "duels.dribbles_percentage.all.home"),
        "away_dribbles_pct": safe_get(stats, "duels.dribbles_percentage.all.away"),
    }


def write_csv(league_name: str, country: str, rows: list, log=print) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # Include the country in the filename too, since several leagues here
    # share a name (Serie A, Bundesliga, Premier League, Super League...).
    raw_name = f"{country}_{league_name}" if country else league_name
    safe_name = "".join(c if c.isalnum() else "_" for c in raw_name).strip("_")
    out_path = OUTPUT_DIR / f"{safe_name}.csv"

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    log(f"  -> wrote {len(rows)} rows to {out_path.relative_to(SCRIPT_DIR)}")
    return out_path


def process_league(session: requests.Session, league_name: str, country: str = None, log=print) -> Path:
    """Fetch everything for one league and write its CSV. Returns the
    path to the CSV file that was written."""
    label = f"{league_name} ({country})" if country else league_name
    log(f"\nLeague: {label}")
    competition = find_competition(session, league_name, country, log=log)
    log(f"  matched competition: {competition['name']} / {competition.get('country')} ({competition['id']})")

    finished = get_all_pages(
        session,
        "/football/matches",
        {"competition_id": competition["id"], "status": "finished"},
    )
    scheduled = get_all_pages(
        session,
        "/football/matches",
        {"competition_id": competition["id"], "status": "scheduled"},
    )
    log(f"  {len(finished)} finished matches, {len(scheduled)} scheduled matches")

    rows = []

    log("  fetching match stats for finished matches (uses the cache on re-runs)...")
    for i, match in enumerate(finished, start=1):
        stats = fetch_match_stats(session, match["id"])
        rows.append(build_row(competition, match, stats))
        if i % 25 == 0 or i == len(finished):
            log(f"    ...{i}/{len(finished)}")

    # Scheduled matches have no stats yet - pass an empty dict so every
    # stat column comes out blank, but the row is still written.
    for match in scheduled:
        rows.append(build_row(competition, match, {}))

    return write_csv(league_name, country, rows, log=log)


def run_pipeline(session: requests.Session, leagues=None, log=print):
    """Run the full fetch for every league in `leagues` (defaults to the
    LEAGUES list). Keeps going even if one league fails (e.g. a bad name),
    logging the error and moving on to the next one, so a single typo
    doesn't stop everything else from downloading. Returns a list of the
    CSV paths that were successfully written."""
    leagues = leagues if leagues is not None else LEAGUES
    written = []
    for league_name, country in leagues:
        try:
            path = process_league(session, league_name, country, log=log)
            written.append(path)
        except Exception as exc:  # noqa: BLE001 - keep going on any per-league failure
            label = f"{league_name} ({country})" if country else league_name
            log(f"  ERROR: skipping '{label}' - {exc}")
    return written


def main():
    api_key = get_api_key()

    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {api_key}"})

    run_pipeline(session, LEAGUES, log=print)

    print("\nDone. CSV files are in the 'output' folder.")


if __name__ == "__main__":
    main()
