"""
streamlit_app.py
=================

A Streamlit front end for fetch_football_data.py, built to run on
Streamlit Community Cloud straight from a GitHub repo (see README.md for
the exact deployment steps). It reuses all the same fetching/caching
logic as the command-line script - this file is just the point-and-click
interface, with a download button for every league's CSV.

RUN LOCALLY:
    streamlit run streamlit_app.py

DEPLOY:
    Push this whole folder to a GitHub repo, then create a new app on
    https://share.streamlit.io pointing at streamlit_app.py. Add your
    API key under the app's "Secrets" settings (see README.md).
"""

import csv
import io
import os
import zipfile
from datetime import date, timedelta

import requests
import streamlit as st

import fetch_football_data as core

st.set_page_config(page_title="TheStatsAPI Football Data Puller", page_icon="⚽", layout="wide")

st.title("⚽ TheStatsAPI Football Data Puller")
st.caption("Fetch football match results, fixtures, and stats, then download the CSVs.")


# ---------------------------------------------------------------------------
# API key: prefer Streamlit secrets (used on Streamlit Cloud), fall back to
# a local environment variable / .env file, and let the user paste one in
# as a last resort for a quick local try-out.
# ---------------------------------------------------------------------------
def get_api_key():
    try:
        if "THESTATSAPI_KEY" in st.secrets:
            return st.secrets["THESTATSAPI_KEY"]
    except Exception:
        pass
    return os.environ.get("THESTATSAPI_KEY")


configured_key = get_api_key()

with st.sidebar:
    st.header("API key")
    if configured_key:
        st.success("API key loaded from secrets/environment.")
        api_key = configured_key
    else:
        st.warning("No THESTATSAPI_KEY found in Streamlit secrets or environment.")
        api_key = st.text_input("Paste your TheStatsAPI key", type="password")
        st.caption(
            "This is only kept for your browser session. For a permanent "
            "setup (especially once deployed), add THESTATSAPI_KEY under "
            "the app's Secrets settings instead - see README.md."
        )

    st.header("Rate limit")
    requests_per_minute = st.number_input(
        "Requests per minute", min_value=10, max_value=1000, value=60, step=10,
        help="Match this to your TheStatsAPI plan (120 / 300 / 1000 per minute). "
             "Lower is safer if you're unsure.",
    )
    core.SLEEP_BETWEEN_REQUESTS = 60.0 / requests_per_minute


# ---------------------------------------------------------------------------
# League selection
# ---------------------------------------------------------------------------
st.subheader("1. Choose leagues")

league_labels = [f"{name} ({country})" if country else name for name, country in core.LEAGUES]
chosen_labels = st.multiselect(
    "Leagues to fetch (all selected by default - remove any you don't need)",
    league_labels,
    default=league_labels,
)
chosen_leagues = [core.LEAGUES[league_labels.index(label)] for label in chosen_labels]


# ---------------------------------------------------------------------------
# Season / lookback range for FINISHED matches. Uses the API's real
# date_from filter (confirmed against the docs) - not a guess. Upcoming
# fixtures are always fetched in full, since there's no "too far in the
# future" problem the way there is with years of match history.
# ---------------------------------------------------------------------------
st.subheader("2. Choose how far back to go")

lookback_choice = st.radio(
    "Historical range for finished matches",
    ["Last 1 year", "Last 2 years", "Last 5 years", "All available history"],
    index=0,
    horizontal=True,
    help="Upcoming fixtures are always included in full - this only limits "
         "how far back past results go, since a full multi-year history "
         "means a lot more stats requests (and a slower run).",
)
LOOKBACK_YEARS = {"Last 1 year": 1, "Last 2 years": 2, "Last 5 years": 5}
date_from = None
if lookback_choice in LOOKBACK_YEARS:
    date_from = (date.today() - timedelta(days=365 * LOOKBACK_YEARS[lookback_choice])).isoformat()
    st.caption(f"Will fetch finished matches from {date_from} onwards.")
else:
    st.caption("Will fetch every finished match TheStatsAPI has for each league - this can be slow.")


# ---------------------------------------------------------------------------
# Fetch one league's data and return it as in-memory CSV bytes.
# Kept in memory (rather than writing to the output/ folder like the CLI
# script does) so that if this app is deployed and used by several people
# at once, everyone's results stay separate instead of overwriting a
# shared file on disk. The on-disk API response cache is still shared,
# which is fine - it just means everyone benefits from each other's
# already-fetched data.
# ---------------------------------------------------------------------------
def fetch_league_csv(session, league_name, country, date_from, log):
    competition = core.find_competition(session, league_name, country, log=log)
    log(f"  matched: {competition['name']} / {competition.get('country')} ({competition['id']})")

    finished_params = {"competition_id": competition["id"], "status": "finished"}
    if date_from:
        finished_params["date_from"] = date_from
    finished = core.get_all_pages(session, "/football/matches", finished_params)
    scheduled = core.get_all_pages(
        session, "/football/matches",
        {"competition_id": competition["id"], "status": "scheduled"},
    )
    range_note = f"since {date_from}" if date_from else "all history"
    log(f"  {len(finished)} finished matches ({range_note}), {len(scheduled)} scheduled matches")

    rows = []
    for i, match in enumerate(finished, start=1):
        stats = core.fetch_match_stats(session, match["id"])
        rows.append(core.build_row(competition, match, stats))
        if i % 25 == 0 or i == len(finished):
            log(f"    ...stats {i}/{len(finished)}")
    for match in scheduled:
        rows.append(core.build_row(competition, match, {}))

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=core.CSV_COLUMNS)
    writer.writeheader()
    writer.writerows(rows)

    raw_name = f"{country}_{league_name}" if country else league_name
    safe_name = "".join(c if c.isalnum() else "_" for c in raw_name).strip("_") + ".csv"
    return safe_name, buffer.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
st.subheader("3. Run the fetch")

if "csv_files" not in st.session_state:
    st.session_state.csv_files = {}  # filename -> csv bytes, this browser session only

run_clicked = st.button(
    "Run Fetch",
    type="primary",
    disabled=not api_key or not chosen_leagues,
)
if not api_key:
    st.info("Enter an API key in the sidebar to enable the Run button.")
elif not chosen_leagues:
    st.info("Select at least one league above.")

if run_clicked:
    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {api_key}"})

    log_lines = []
    log_box = st.empty()

    def log(message: str):
        log_lines.append(message)
        log_box.code("\n".join(log_lines[-300:]))

    progress = st.progress(0.0)
    total = len(chosen_leagues)

    for i, (name, country) in enumerate(chosen_leagues, start=1):
        label = f"{name} ({country})" if country else name
        log(f"\nLeague: {label}")
        try:
            filename, data = fetch_league_csv(session, name, country, date_from, log)
            st.session_state.csv_files[filename] = data
            log(f"  -> ready: {filename}")
        except Exception as exc:  # noqa: BLE001 - keep going on any per-league failure
            log(f"  ERROR: skipping '{label}' - {exc}")
        progress.progress(i / total)

    st.success("Done! Your files are ready to download below.")


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------
st.subheader("4. Download your CSVs")

if not st.session_state.csv_files:
    st.caption("No files yet - run a fetch above.")
else:
    cols = st.columns(3)
    for i, (filename, data) in enumerate(sorted(st.session_state.csv_files.items())):
        with cols[i % 3]:
            st.download_button(
                f"⬇️ {filename}",
                data=data,
                file_name=filename,
                mime="text/csv",
                key=f"dl_{filename}",
                use_container_width=True,
            )

    st.divider()
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, data in st.session_state.csv_files.items():
            zf.writestr(filename, data)
    st.download_button(
        "⬇️ Download All (.zip)",
        data=zip_buffer.getvalue(),
        file_name="thestatsapi_all_leagues.zip",
        mime="application/zip",
    )

    if st.button("Clear downloaded results"):
        st.session_state.csv_files = {}
        st.rerun()
