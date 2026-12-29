"""One poll of the public /events endpoint. The endpoint only gives back the
last ~300 events (100 per page), so this is "recent activity", not a firehose.
GH Archive is the firehose. Both end up in the same table and share event ids,
so overlaps get deduped in fct_events."""

import json
import os
import time
from datetime import datetime, timezone

import requests

from . import config
from .ingest_archive import load_frame, to_frame, to_row, utcnow

HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "github-pulse/0.1"}


def fetch_events(pages=1):
    headers = dict(HEADERS)
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    out = []
    for page in range(1, pages + 1):
        r = requests.get(config.EVENTS_API, headers=headers,
                         params={"per_page": 100, "page": page}, timeout=30)
        if r.status_code == 403 or r.status_code == 429:
            print(f"  rate limited ({r.status_code}), keeping what we got")
            break
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        out.extend(batch)
        if len(batch) < 100:
            break
    return out


def run(con, pages=1):
    events = fetch_events(pages)
    if not events:
        return 0

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    raw_path = config.RAW_LIVE / f"events_{stamp}.json"
    raw_path.write_text(json.dumps(events))
    source_file = raw_path.name

    ts = utcnow()
    df = to_frame([to_row(e, "live", source_file) for e in events])

    existing = {r[0] for r in con.execute("select distinct event_id from raw_events").fetchall()}
    new = df[~df["event_id"].isin(existing)]

    load_frame(con, new, source_file)
    print(f"  fetched {len(df)}, new {len(new)}")
    return len(new)
