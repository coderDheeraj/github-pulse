import duckdb
import pandas as pd
import streamlit as st
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "data" / "warehouse.duckdb"

st.set_page_config(page_title="GitHub Pulse", page_icon=":bar_chart:", layout="wide")


@st.cache_data(ttl=60)
def q(sql):
    con = duckdb.connect(str(DB), read_only=True)
    try:
        return con.execute(sql).df()
    finally:
        con.close()


st.title("GitHub Pulse")
st.caption("Public GitHub events - GH Archive backfill + live /events polls. All times UTC.")

try:
    totals = q("select * from mart_hourly_totals order by event_hour")
except duckdb.Error as e:
    st.error(f"No warehouse yet. Run `python -m pipeline.run all` first. ({e})")
    st.stop()

if totals.empty:
    st.warning("Warehouse is empty. Run `python -m pipeline.run all`.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Events", f"{int(totals['events'].sum()):,}")
c2.metric("Active actors", f"{int(totals['active_actors'].max()):,}")
c3.metric("Hour buckets", len(totals))
c4.metric("Latest event (UTC)", str(totals["event_hour"].max())[:16])

st.subheader("Events per hour")
st.line_chart(totals.set_index("event_hour")[["events"]], height=260)

left, right = st.columns([1, 2])

with left:
    st.subheader("Event mix")
    mix = q("""
        select event_type, sum(events) as events
        from mart_hourly_activity
        group by 1
        order by events desc
        limit 10
    """)
    st.bar_chart(mix.set_index("event_type")["events"], height=320)

with right:
    st.subheader("Busiest repos")
    n = st.slider("rows", 5, 50, 15, key="repo_rows")
    top = q(f"select repo_name, total_events, unique_actors, pushes, pr_events, stars, last_event_at from mart_top_repos limit {int(n)}")
    top["repo"] = "https://github.com/" + top["repo_name"]
    st.dataframe(
        top[["repo_name", "repo", "total_events", "unique_actors", "pushes", "pr_events", "stars", "last_event_at"]],
        hide_index=True,
        column_config={"repo": st.column_config.LinkColumn("link", display_text="open")},
    )

st.subheader("Top actors")
st.dataframe(q("select * from mart_actor_leaderboard limit 20"), hide_index=True)

with st.expander("data quality (last run)"):
    dq = q("""
        select check_name, passed, checked_at
        from dq_results
        qualify row_number() over (partition by check_name order by checked_at desc) = 1
        order by check_name
    """)
    st.dataframe(dq, hide_index=True)
