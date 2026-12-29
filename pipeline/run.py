"""Tiny orchestrator. Not trying to be Airflow.
    python -m pipeline.run all
    python -m pipeline.run backfill --hours 6
    python -m pipeline.run live
    python -m pipeline.run build
    python -m pipeline.run checks
"""

import argparse
import sys
import time
import uuid

from . import checks, ingest_archive, ingest_live, transform
from .db import connect, init_schema
from .ingest_archive import utcnow


def log_run(con, run_id, step, started, status, rows, note=""):
    con.execute("insert into ingest_runs values (?, ?, ?, ?, ?, ?, ?)",
                [run_id, step, started, utcnow(), status, rows, note])


def backfill(con, hours):
    return ingest_archive.backfill(con, hours)


def live(con):
    return ingest_live.run(con)


def build(con):
    return transform.build_marts(con)


def step(con, run_id, name, fn):
    started = utcnow()
    t0 = time.time()
    print(f"[{name}]")
    try:
        rows = fn()
    except Exception as e:
        log_run(con, run_id, name, started, "failed", 0, str(e)[:500])
        raise
    log_run(con, run_id, name, started, "ok", rows)
    print(f"  done in {time.time() - t0:.1f}s")


def main(argv=None):
    p = argparse.ArgumentParser(prog="github-pulse")
    p.add_argument("command", choices=["all", "backfill", "live", "build", "checks"])
    p.add_argument("--hours", type=int, default=3,
                   help="how many complete UTC hours to pull for the archive backfill")
    args = p.parse_args(argv)

    con = connect()
    init_schema(con)
    run_id = uuid.uuid4().hex[:8]
    print(f"run {run_id}  {utcnow():%Y-%m-%d %H:%M} UTC")

    if args.command in ("all", "backfill"):
        step(con, run_id, "backfill", lambda: backfill(con, args.hours))
    if args.command in ("all", "live"):
        step(con, run_id, "live", lambda: live(con))
    if args.command in ("all", "build"):
        step(con, run_id, "build", lambda: build(con))
    if args.command in ("all", "checks"):
        print("[checks]")
        ok = checks.run_checks(con)
        log_run(con, run_id, "checks", utcnow(), "ok" if ok else "failed", 0, "")
        if not ok:
            print("some checks failed, see dq_results")
            sys.exit(1)

    print("ok")


if __name__ == "__main__":
    main()
