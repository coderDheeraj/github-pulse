"""Data quality checks. Each one is just a SQL query that returns true/false.
Results go into dq_results so the dashboard (or a future alert) can read them."""

from .ingest_archive import utcnow

CHECKS = [
    ("raw_events has rows",
     "select count(*) > 0 from raw_events"),

    # repo_name can be null once in a while (saw a ForkEvent like that), so only
    # the keys we actually join on are hard requirements
    ("no null keys in fct_events",
     "select count(*) = 0 from fct_events where event_id is null or event_type is null"
     " or created_at is null"),

    ("event_id unique in fct_events",
     "select count(*) = count(distinct event_id) from fct_events"),

    # created_at is naive UTC, but duckdb's now() uses the local session tz
    # (Asia/Calcutta here), so compare against utc explicitly
    ("no events from the future",
     "select count(*) = 0 from fct_events where created_at > (now() at time zone 'UTC') + interval 15 minute"),

    # gharchive is supposed to put an event in the file for its own UTC hour.
    # not 100%, so allow a small tail of stragglers.
    ("archive file hour matches created_at",
     "select coalesce(avg(case when date_trunc('hour', created_at) = "
     "strptime(replace(source_file, '.json.gz', ''), '%Y-%m-%d-%H') then 1.0 else 0.0 end), 1) >= 0.99 "
     "from fct_events where source = 'archive'"),

    ("every archive file has 1000+ events",
     "select coalesce(min(c), 0) >= 1000 from "
     "(select count(*) c from fct_events where source = 'archive' group by source_file)"),

    ("latest event is under 3h old",
     "select coalesce(max(created_at), now() at time zone 'UTC') > (now() at time zone 'UTC') - interval 3 hour from fct_events"),
]


def run_checks(con):
    ok_all = True
    checked_at = utcnow()
    for name, sql in CHECKS:
        passed = bool(con.execute(sql).fetchone()[0])
        con.execute("insert into dq_results values (?, ?, ?, ?)",
                    [checked_at, name, passed, ""])
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
        ok_all = ok_all and passed

    dupes = con.execute("select count(*) - count(distinct event_id) from raw_events").fetchone()[0]
    no_repo = con.execute("select count(*) from fct_events where repo_name is null").fetchone()[0]
    print(f"  info  duplicates dropped on merge: {dupes}")
    print(f"  info  events without a repo_name: {no_repo}")
    return ok_all
