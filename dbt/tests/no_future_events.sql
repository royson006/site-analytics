-- Ningún evento puede venir del futuro (reloj del servidor, no del navegador).
select event_id, event_at_utc
from {{ ref('stg_events') }}
where event_at_utc > cast(current_timestamp as timestamp) + interval 1 hour
