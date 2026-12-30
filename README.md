# github-pulse

A small pipeline for public GitHub event data. It backfills hourly files from
[GH Archive](https://www.gharchive.org/) and polls the live `/events` endpoint,
lands both in DuckDB, builds a few marts, runs data quality checks, and puts
the result on a Streamlit page.

I built it because I wanted at least one project where the source is a real
feed and not a CSV someone handed me, and GH Archive is ideal for that: one
file = one UTC hour, so any hour can be replayed by just asking for it again.

## How it works

```
GH Archive hourly files ──► ingest_archive ──┐
                                              ├─► raw_events ─► fct_events ─► marts ─► dashboard
GitHub /events (live poll) ─► ingest_live ───┘        (duckdb)    (dedupe)
```

- `pipeline/ingest_archive.py` - downloads `YYYY-MM-DD-H.json.gz`, parses the
  lines, loads them. Loading an hour again deletes that file's rows first, so
  reruns are safe.
- `pipeline/ingest_live.py` - one poll of `api.github.com/events` (100 events,
  more pages if you ask). The raw response is saved under `data/raw/live/`.
- `pipeline/transform.py` + `sql/marts.sql` - `fct_events` (deduped on
  `event_id`) and four marts.
- `pipeline/checks.py` - 7 quality checks, results go to `dq_results`.
- `pipeline/run.py` - the orchestrator. It's a plain script on purpose, with
  each step written to `ingest_runs`.

## Running it

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

python -m pipeline.run all
streamlit run dashboard/app.py
```

Or run the steps separately:

```bat
python -m pipeline.run backfill --hours 6
python -m pipeline.run live
python -m pipeline.run build
python -m pipeline.run checks
```

`all` did this on 2026-12-29: 3 archive hours (36,662 events) + 100 live events,
marts rebuilt, all checks passed.

Tests: `pytest` (8 tests, the warehouse ones read `data/warehouse.duckdb`).

## Deploying to Streamlit Community Cloud

The app entry point is `dashboard/app.py`, and dependencies are listed in
`requirements.txt`. The dashboard reads `data/warehouse.duckdb` at startup; it
does not create or refresh the warehouse itself. Since the database is ignored
by Git, generate it locally and explicitly add it to the repository before
deploying:

```bat
python -m pipeline.run all
git add -f data/warehouse.duckdb
git commit -m "Add dashboard warehouse"
git push
```

Then create an app in [Streamlit Community Cloud](https://share.streamlit.io/),
select this repository and branch, and set **Main file path** to
`dashboard/app.py`. Streamlit installs the dependencies from
`requirements.txt` during deployment.

This deploys the warehouse as a snapshot. Streamlit Community Cloud's local
filesystem is not persistent, so rerunning the pipeline in the deployed app
will not provide durable updates. To refresh the dashboard, rebuild the
warehouse and push the updated database to the repository.

## Tables

| table | what |
|---|---|
| `raw_events` | everything landed, as-is, with `source`, `source_file`, `ingested_at` |
| `fct_events` (view) | one row per event, deduped by `event_id`, with `event_hour` |
| `mart_hourly_totals` | events / actors / repos per hour + push, PR, issue counts |
| `mart_hourly_activity` | same but split by event type |
| `mart_top_repos` | top 200 repos with unique actors, pushes, PRs, issues, stars |
| `mart_actor_leaderboard` | top 100 actors |
| `dq_results`, `ingest_runs` | check history and run log |

`data/exports/` has CSV copies of the main marts from the last build. Raw
downloads and the duckdb file are gitignored, `python -m pipeline.run all`
rebuilds both.

## Things that bit me

- **Timezone.** `created_at` is UTC, DuckDB's `now()` follows the local session
  timezone. My freshness check compared the two and was an hour off, so the
  checks now use `now() at time zone 'UTC'` everywhere.
- **Null repos.** One ForkEvent in three hours of data had no `repo_name`. I
  made that column optional in the null check instead of dropping the row.
- **Live overlaps.** The `/events` endpoint can return events from the last
  ~24h, and some of them are also in the archive files. Fine, `fct_events`
  dedupes on `event_id` - but it's why the hourly chart has a few small bars
  from yesterday.
- **GH Archive stragglers.** About 1% of events in an archive file were not
  created in that file's hour. I only check that the share is >= 99%, it isn't
  enforced on load.
- **Rate limits.** The live poll is unauthenticated (60 req/h), so it's one
  request per run. Set `GITHUB_TOKEN` if you want to page more.

## If I keep working on it

- a proper scheduler (Dagster or just Task Scheduler calling `run all` every hour)
- repo language and owner info via the GitHub API so the top-repos mart is more than event counts
- an alert when a check fails (email or a webhook), right now you find out from the terminal output
- handle the `/events` etag instead of refetching the first page every time
