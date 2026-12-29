-- one row per event. GH Archive + the live poller can both return the same
-- event, so dedupe on event_id and keep the first copy that landed.
create or replace view fct_events as
select event_id, event_type, actor_login, repo_name, created_at,
       cast(created_at as date) as event_date,
       date_trunc('hour', created_at) as event_hour,
       action, git_ref, source, source_file
from (
    select *, row_number() over (partition by event_id order by ingested_at) as rn
    from raw_events
)
where rn = 1;

create or replace table mart_hourly_totals as
select
    event_hour,
    count(*) as events,
    count(distinct actor_login) as active_actors,
    count(distinct repo_name) as active_repos,
    count(*) filter (where event_type = 'PushEvent') as pushes,
    count(*) filter (where event_type = 'PullRequestEvent') as pr_events,
    count(*) filter (where event_type = 'IssuesEvent') as issue_events
from fct_events
group by 1
order by 1;

create or replace table mart_hourly_activity as
select
    event_hour,
    event_type,
    count(*) as events,
    count(distinct actor_login) as unique_actors
from fct_events
group by 1, 2;

create or replace table mart_top_repos as
select
    repo_name,
    count(*) as total_events,
    count(distinct actor_login) as unique_actors,
    count(*) filter (where event_type = 'PushEvent') as pushes,
    count(*) filter (where event_type = 'PullRequestEvent') as pr_events,
    count(*) filter (where event_type = 'IssuesEvent') as issue_events,
    count(*) filter (where event_type = 'WatchEvent') as stars,
    min(created_at) as first_seen_at,
    max(created_at) as last_event_at
from fct_events
group by 1
order by total_events desc
limit 200;

create or replace table mart_actor_leaderboard as
select
    actor_login,
    count(*) as events,
    count(distinct repo_name) as repos_touched,
    count(*) filter (where event_type = 'PushEvent') as pushes
from fct_events
group by 1
order by events desc
limit 100;
