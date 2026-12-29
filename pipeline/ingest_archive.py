"""Backfill from GH Archive. One file = one UTC hour, so replaying is just
'pick the hours again' - loading is idempotent per file."""

import gzip
import json
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

from . import config

COLUMNS = ["event_id", "event_type", "actor_login", "repo_name", "created_at",
           "action", "git_ref", "source", "source_file"]


def utcnow():
    # duckdb timestamp columns have no tz, so keep everything naive-UTC
    return datetime.now(timezone.utc).replace(tzinfo=None)


def last_full_hours(n, now=None):
    now = now or datetime.now(timezone.utc)
    latest = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    return [(latest - timedelta(hours=i)).strftime("%Y-%m-%d-%H") for i in range(n)][::-1]


def download_hour(hour_key):
    dest = config.RAW_ARCHIVE / f"{hour_key}.json.gz"
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    url = config.ARCHIVE_URL.format(hour=hour_key)
    r = requests.get(url, timeout=180)
    if r.status_code == 404:
        # the hour probably isn't published yet
        print(f"  {hour_key}: 404 from gharchive, skipping")
        return None
    r.raise_for_status()
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(r.content)
    tmp.replace(dest)
    return dest


def to_row(ev, source, source_file):
    payload = ev.get("payload") or {}
    actor = ev.get("actor") or {}
    repo = ev.get("repo") or {}
    return {
        "event_id": str(ev.get("id")),
        "event_type": ev.get("type"),
        "actor_login": actor.get("login"),
        "repo_name": repo.get("name"),
        "created_at": ev.get("created_at"),
        "action": payload.get("action"),
        "git_ref": payload.get("ref"),
        "source": source,
        "source_file": source_file,
    }


def to_frame(rows):
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["created_at"] = pd.to_datetime(df["created_at"], utc=True).dt.tz_localize(None)
    return df


def read_hour(path, hour_key):
    rows = []
    bad = 0
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            rows.append(to_row(ev, "archive", f"{hour_key}.json.gz"))
    if bad:
        print(f"  {hour_key}: skipped {bad} bad lines")
    return to_frame(rows)


def load_frame(con, df, source_file):
    # delete-then-insert on the file name, so re-running an hour doesn't double it
    con.execute("delete from raw_events where source_file = ?", [source_file])
    df = df.copy()
    df["ingested_at"] = utcnow()
    con.register("batch", df)
    con.execute("insert into raw_events select * from batch")
    con.unregister("batch")


def backfill(con, hours):
    keys = last_full_hours(hours)
    total = 0
    for key in keys:
        path = download_hour(key)
        if path is None:
            continue
        df = read_hour(path, key)
        load_frame(con, df, f"{key}.json.gz")
        total += len(df)
        print(f"  {key}: {len(df):,} events")
    return total
