-- Qué botones generan contacto, por audiencia y ubicación en la página.
select
    case event_name
        when 'whatsapp_click' then 'WhatsApp'
        when 'email_click'    then 'Correo'
        when 'cv_download'    then 'CV'
        when 'linkedin_click' then 'LinkedIn'
    end                                   as cta,
    coalesce(cta_source, 'sin ubicación') as placement,
    page_audience                         as audience,
    count(*)                              as clicks,
    count(distinct session_id)            as sessions
from {{ ref('stg_events') }}
where event_name in ('whatsapp_click', 'email_click', 'cv_download', 'linkedin_click')
group by all
order by clicks desc
