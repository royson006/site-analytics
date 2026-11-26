-- Rendimiento por demo: ¿cuál atrae más y cuál convierte más en contacto?
with events as (
    select * from {{ ref('stg_events') }}
),

demo_events as (
    select
        session_id,
        event_name,
        coalesce(demo, case when page_path like '/demos/_%'
                            then regexp_extract(page_path, '^/demos/([a-z-]+)/', 1) end) as demo
    from events
),

per_session as (
    select
        demo,
        session_id,
        bool_or(event_name = 'page_view')      as viewed,
        bool_or(event_name = 'demo_open')      as opened_from_site,
        bool_or(event_name = 'demo_preview')   as tried,
        bool_or(event_name = 'whatsapp_click') as asked_for_one
    from demo_events
    where demo is not null and demo <> ''
    group by demo, session_id
)

select
    demo,
    count(*)                                         as sessions,
    count(*) filter (where opened_from_site)         as opened_from_site,
    count(*) filter (where tried)                    as tried,
    count(*) filter (where asked_for_one)            as leads,
    round(count(*) filter (where tried) / count(*), 4)          as try_rate,
    round(count(*) filter (where asked_for_one) / count(*), 4)  as lead_rate
from per_session
group by demo
order by sessions desc
