# TheStatsAPI Football Data Puller

Downloads match results, fixtures, and match stats from TheStatsAPI for
38 leagues and turns them into clean CSV files - with a click-to-download
button for each one, in a web page hosted on Streamlit Community Cloud.

No coding knowledge needed - just follow the steps below in order.

---

## Deploy it as a website (Streamlit Community Cloud)

This gives you a permanent web address anyone (or just you) can open in
a browser - your own computer doesn't need to stay on.

### 1. Put this project on GitHub

1. Go to https://github.com and create a free account if you don't
   have one.
2. Click the **+** in the top right → **New repository**. Give it a
   name (e.g. `thestatsapi-football-data`), Public or Private (either
   works), then click **Create repository**.
3. On the new repo's page, click **uploading an existing file** (or
   **Add file → Upload files**).
4. Drag in every file from this project: `streamlit_app.py`,
   `fetch_football_data.py`, `requirements.txt`, `README.md`,
   `.gitignore`, `.env.example`, and the `.streamlit` folder. **Do
   not** upload a real `.env` or `.streamlit/secrets.toml` if you
   happened to create one locally - your API key goes in separately
   and securely, in step 2 below.
5. Click **Commit changes**.

### 2. Create the app on Streamlit Community Cloud

1. Go to https://share.streamlit.io and sign in with your GitHub
   account.
2. Click **Create app** → **From an existing repo**.
3. Pick the repository you just created, set the **main file path** to
   `streamlit_app.py`, and click **Deploy**.
4. While it's deploying (or any time after, via the app's **⋮ menu →
   Settings → Secrets**), paste in:
   ```toml
   THESTATSAPI_KEY = "your_api_key_here"
   ```
   and save. This is the secure way to give the app your key - it
   never touches your GitHub repo.
5. Once it's live, Streamlit gives you a shareable URL like
   `https://your-app-name.streamlit.app`. That's your website.

### 3. Use it

- Tick/untick which of the 38 leagues you want (all selected by
  default).
- Click **Run Fetch** and watch the live progress log.
- Click the **⬇️ download button** under each league as soon as it's
  ready, or **Download All (.zip)** for everything at once.

Re-running later reuses already-fetched data behind the scenes, so
it's faster the second time.

---

## (Optional) Try it on your own computer first

Useful for testing before you deploy, or if you'd rather not host it
publicly at all.

1. **Install Python** (skip if you already have it): go to
   https://www.python.org/downloads/, download and run the installer.
   **On Windows, tick "Add Python to PATH"** before installing. Check
   it worked with `python --version` in a terminal (`python3 --version`
   on Mac).
2. **Get the project files** onto your computer, e.g. on your Desktop.
3. **Open a terminal in that folder**: on Windows, open the folder in
   File Explorer, click the address bar, type `cmd`, press Enter. On
   Mac, open Terminal, type `cd ` (with a space), drag the folder in,
   press Enter.
4. **Install the required packages**:
   ```
   pip install -r requirements.txt
   ```
   (try `pip3` on Mac if `pip` doesn't work)
5. **Add your API key**: copy `.env.example` to a new file named
   exactly `.env` in the same folder, open it in a text editor, and
   replace `your_api_key_here` with your real key. Never share this
   file - it's already excluded from GitHub via `.gitignore`.
6. **Run it**:
   ```
   streamlit run streamlit_app.py
   ```
   It opens automatically in your browser. Leave the terminal open
   while you're using it - closing it stops the local server.

---

## (Optional) Plain command-line script, no web page

```
python fetch_football_data.py
```
(`python3` on Mac if needed.) You'll see progress messages as it runs -
this can take a while for leagues with a full season of matches, since
it fetches stats for every finished match. It's pacing itself
intentionally to stay within the API's rate limit. When it finishes,
it writes one CSV per league into an `output` folder.

---

## About the leagues list

38 leagues are already built into the code (see `LEAGUES` near the top
of `fetch_football_data.py`), each as `(league name, country)` - the
country is included because several league names repeat across
countries (there's a "Serie A" in both Italy and Brazil, a "Bundesliga"
in both Germany and Austria, etc). To change the list, edit that file
in GitHub (or locally) and re-deploy. If a country name doesn't match
what the API expects, the app automatically retries without it and
shows a warning.

## About the CSV files

Each row is one match. The `status` column tells you whether it's
`finished` or `scheduled` (upcoming) - scheduled matches have blank
stat columns since the game hasn't been played yet.

## If something goes wrong

- **API key warning in the sidebar** - you skipped adding
  `THESTATSAPI_KEY` under the app's Secrets (deployed) or `.env`
  (local).
- **"no competition found matching '...'"** - check the league name
  spelling in `LEAGUES`, or try a shorter partial name.
- **It seems slow** - that's expected; requests are paced to stay
  within your API's rate limit (adjustable in the sidebar).
