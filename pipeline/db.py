import duckdb

from . import config


def connect(read_only=False):
    config.ensure_dirs()
    return duckdb.connect(str(config.WAREHOUSE), read_only=read_only)


def init_schema(con):
    con.execute("""
        create table if not exists raw_events (
            event_id     varchar,
            event_type   varchar,
            actor_login  varchar,
            repo_name    varchar,
            created_at   timestamp,
            action       varchar,
            git_ref      varchar,
            source       varchar,   -- 'archive' or 'live'
            source_file  varchar,
            ingested_at  timestamp
        )
    """)
    con.execute("""
        create table if not exists ingest_runs (
            run_id       varchar,
            step         varchar,
            started_at   timestamp,
            finished_at  timestamp,
            status       varchar,
            rows_loaded  bigint,
            note         varchar
        )
    """)
    con.execute("""
        create table if not exists dq_results (
            checked_at  timestamp,
            check_name  varchar,
            passed      boolean,
            details     varchar
        )
    """)
    # small key/value store. right now only the live poller etag lives here
    con.execute("""
        create table if not exists watermarks (
            name        varchar primary key,
            value       varchar,
            updated_at  timestamp
        )
    """)
