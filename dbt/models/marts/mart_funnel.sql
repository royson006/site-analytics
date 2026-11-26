-- Embudo de negocio: visita → interactúa → ve una demo → la prueba → escribe.
-- Etapas acumulativas: cada una cuenta sesiones que llegaron al menos hasta ahí.
with s as (
    select * from {{ ref('fct_sessions') }} where audience = 'negocio'
),

stages as (
    select 1 as step, 'Visita'            as stage, count(*)                                as sessions from s
    union all
    select 2, 'Interactúa',     count(*) filter (where interacted or saw_demo or converted) from s
    union all
    select 3, 'Ve una demo',    count(*) filter (where saw_demo)                            from s
    union all
    select 4, 'Prueba la demo', count(*) filter (where tried_demo)                          from s
    union all
    select 5, 'Escribe',        count(*) filter (where converted)                           from s
)

select
    step,
    stage,
    sessions,
    round(sessions / nullif(first_value(sessions) over (order by step), 0), 4) as pct_of_visits,
    round(sessions / nullif(lag(sessions) over (order by step), 0), 4)         as pct_of_previous
from stages
order by step
