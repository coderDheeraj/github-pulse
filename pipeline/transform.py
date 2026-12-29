import time

from . import config

EXPORTS = {
    "hourly_totals": "mart_hourly_totals",
    "top_repos": "mart_top_repos",
    "actor_leaderboard": "mart_actor_leaderboard",
}


def run_sql_file(con, path):
    sql = path.read_text(encoding="utf-8")
    # good enough splitter for our files, no semicolons inside strings
    for stmt in sql.split(";"):
        stmt = stmt.strip()
        if stmt:
            con.execute(stmt)


def export_csvs(con):
    for name, table in EXPORTS.items():
        con.execute(f"copy (select * from {table}) to '{config.EXPORTS / (name + '.csv')}' (header, delimiter ',')")


def build_marts(con):
    start = time.time()
    run_sql_file(con, config.SQL_DIR / "marts.sql")
    export_csvs(con)
    n = con.execute("select count(*) from fct_events").fetchone()[0]
    print(f"  fct_events: {n:,} rows, marts rebuilt in {time.time() - start:.1f}s")
    return n
