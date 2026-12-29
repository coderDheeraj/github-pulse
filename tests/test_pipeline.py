import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import checks, config  # noqa: E402
from pipeline.ingest_archive import last_full_hours, read_hour, to_frame, to_row  # noqa: E402

SAMPLE = {
    "id": "12345",
    "type": "PushEvent",
    "actor": {"login": "someone"},
    "repo": {"name": "someone/repo"},
    "payload": {"ref": "refs/heads/main"},
    "created_at": "2026-12-29T12:34:56Z",
}


def test_to_row_picks_fields():
    row = to_row(SAMPLE, "archive", "2026-12-29-12.json.gz")
    assert row["event_id"] == "12345"
    assert row["actor_login"] == "someone"
    assert row["repo_name"] == "someone/repo"
    assert row["git_ref"] == "refs/heads/main"
    assert row["action"] is None


def test_to_frame_parses_utc():
    df = to_frame([to_row(SAMPLE, "archive", "x.json.gz")])
    assert str(df["created_at"].iloc[0]) == "2026-12-29 12:34:56"


def test_bad_lines_are_skipped(tmp_path):
    p = tmp_path / "2026-12-29-12.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as f:
        f.write(json.dumps(SAMPLE) + "\n")
        f.write("not json\n")
        f.write(json.dumps({**SAMPLE, "id": "999"}) + "\n")
    df = read_hour(p, "2026-12-29-12")
    assert len(df) == 2


def test_last_full_hours_skips_current_hour():
    from datetime import datetime, timezone
    now = datetime(2026, 12, 29, 16, 22, tzinfo=timezone.utc)
    assert last_full_hours(3, now) == ["2026-12-29-13", "2026-12-29-14", "2026-12-29-15"]


# ---- these hit the real warehouse, need `python -m pipeline.run all` first

@pytest.fixture(scope="module")
def con():
    if not config.WAREHOUSE.exists():
        pytest.skip("no warehouse yet, run the pipeline first")
    import duckdb
    c = duckdb.connect(str(config.WAREHOUSE), read_only=True)
    yield c
    c.close()


def test_marts_are_populated(con):
    for table in ("mart_hourly_totals", "mart_hourly_activity", "mart_top_repos", "mart_actor_leaderboard"):
        assert con.execute(f"select count(*) from {table}").fetchone()[0] > 0


def test_fct_events_is_deduped(con):
    total, distinct = con.execute("select count(*), count(distinct event_id) from fct_events").fetchone()
    assert total == distinct


def test_top_repos_sorted(con):
    counts = [r[0] for r in con.execute("select total_events from mart_top_repos").fetchall()]
    assert counts == sorted(counts, reverse=True)


def test_all_checks_pass(con):
    failed = []
    for name, sql in checks.CHECKS:
        if not con.execute(sql).fetchone()[0]:
            failed.append(name)
    assert failed == []
