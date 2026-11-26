-- Serie diaria (hora de CDMX), con días sin visitas rellenados en cero.
with sessions as (
    select * from {{ ref('fct_sessions') }}
),

calendar as (
    select cast(d as date) as day
    from range(
        (select min(session_date_mx) from sessions),
        (select max(session_date_mx) from sessions) + interval 1 day,
        interval 1 day
    ) as t(d)
),

daily as (
    select
        session_date_mx                                           as day,
        count(*)                                                  as sessions,
        sum(pageviews)                                            as pageviews,
        count(*) filter (where audience = 'negocio')              as business_sessions,
        count(*) filter (where audience = 'reclutador')           as recruiter_sessions,
        count(*) filter (where interacted)                        as engaged_sessions,
        count(*) filter (where saw_demo)                          as demo_sessions,
        count(*) filter (where converted)                         as leads,
        count(*) filter (where downloaded_cv)                     as cv_downloads,
        count(*) filter (where device = 'mobile')                 as mobile_sessions
    from sessions
    group by 1
)

select
    c.day,
    coalesce(sessions, 0)            as sessions,
    coalesce(pageviews, 0)           as pageviews,
    coalesce(business_sessions, 0)   as business_sessions,
    coalesce(recruiter_sessions, 0)  as recruiter_sessions,
    coalesce(engaged_sessions, 0)    as engaged_sessions,
    coalesce(demo_sessions, 0)       as demo_sessions,
    coalesce(leads, 0)               as leads,
    coalesce(cv_downloads, 0)        as cv_downloads,
    coalesce(mobile_sessions, 0)     as mobile_sessions,
    round(coalesce(leads, 0) / nullif(business_sessions, 0), 4)  as lead_rate
from calendar c
left join daily d using (day)
order by c.day
