-- Limpieza y tipado: un renglón por evento real (sin hosts de prueba ni sesiones excluidas).
with source as (
    select * from {{ source('raw', 'events') }}
),

excluded as (
    select session_id from {{ ref('excluded_sessions') }}
),

typed as (
    select
        id                                                  as event_id,
        cast(replace(received_at, 'Z', '') as timestamp)    as event_at_utc,
        event                                               as event_name,
        host,
        path                                                as page_path,
        referrer_host,
        nullif(lower(utm_source), '')                       as utm_source,
        nullif(lower(utm_medium), '')                       as utm_medium,
        nullif(lower(utm_campaign), '')                     as utm_campaign,
        session_id,
        lang,
        device,
        browser,
        country,
        viewport_w,
        -- Propiedades frecuentes como columnas; el JSON completo se conserva.
        json_extract_string(props, '$.source')              as cta_source,
        json_extract_string(props, '$.giro')                as giro,
        json_extract_string(props, '$.paquete')             as paquete,
        json_extract_string(props, '$.demo')                as demo_raw,
        props
    from source
    where host in ({{ "'" ~ var('site_hosts') | join("', '") ~ "'" }})
      and session_id not in (select session_id from excluded)
)

select
    *,
    event_at_utc + interval ({{ var('utc_offset_hours') }}) hour         as event_at_mx,
    cast(event_at_utc + interval ({{ var('utc_offset_hours') }}) hour as date) as event_date_mx,
    -- "demo" llega como ruta (/demos/menu/) o como nombre (menu): se normaliza al nombre.
    nullif(regexp_extract(coalesce(demo_raw, ''), '([a-z-]+)/?$', 1), '')  as demo,
    -- Solo el perfil profesional es para reclutadores; el resto (también /en/) es de negocio.
    case
        when page_path in ('/ingeniero-de-datos/', '/en/data-engineer/') then 'reclutador'
        else 'negocio'
    end                                                                    as page_audience
from typed
