-- Una sesión = una pestaña (el id vive en sessionStorage). Aquí se resume cada visita.
with events as (
    select * from {{ ref('stg_events') }}
),

sessions as (
    select
        session_id,
        min(event_at_mx)                                                        as started_at_mx,
        max(event_at_mx)                                                        as ended_at_mx,
        arg_min(event_date_mx, event_at_utc)                                    as session_date_mx,
        arg_min(page_path, event_at_utc)                                        as landing_page,
        arg_min(page_audience, event_at_utc)                                    as audience,
        arg_min(referrer_host, event_at_utc)                                    as referrer_host,
        arg_min(utm_source, event_at_utc)                                       as utm_source,
        arg_min(utm_medium, event_at_utc)                                       as utm_medium,
        arg_min(utm_campaign, event_at_utc)                                     as utm_campaign,
        arg_min(device, event_at_utc)                                           as device,
        arg_min(browser, event_at_utc)                                          as browser,
        arg_min(country, event_at_utc)                                          as country,
        arg_min(lang, event_at_utc)                                             as lang,
        count(*)                                                                as events,
        count(*) filter (where event_name = 'page_view')                        as pageviews,
        count(distinct page_path)                                               as unique_pages,
        bool_or(event_name in ('giro_select', 'package_click', 'demo_open', 'demo_preview'))
                                                                                as interacted,
        bool_or(event_name = 'demo_open' or page_path like '/demos/_%')          as saw_demo,
        bool_or(event_name = 'demo_preview')                                    as tried_demo,
        bool_or(event_name = 'whatsapp_click')                                  as contacted_whatsapp,
        bool_or(event_name = 'email_click')                                     as contacted_email,
        bool_or(event_name = 'cv_download')                                     as downloaded_cv,
        bool_or(event_name = 'linkedin_click')                                  as clicked_linkedin
    from events
    group by session_id
)

select
    *,
    date_diff('second', started_at_mx, ended_at_mx)                             as duration_s,
    case
        when utm_source is not null then 'campaña'
        when referrer_host is null then 'directo'
        when regexp_matches(referrer_host, '(^|\.)(google|bing|duckduckgo|yahoo|ecosia)\.') then 'buscador'
        when regexp_matches(referrer_host, '(^|\.)(linkedin|lnkd)\.') then 'linkedin'
        when regexp_matches(referrer_host,
             '(^|\.)(facebook|instagram|fb|t|x|twitter|tiktok|youtube|threads)\.|^l\.wl\.co$|whatsapp')
             then 'redes sociales'
        else 'referido'
    end                                                                         as channel,
    contacted_whatsapp or contacted_email                                       as converted
from sessions
