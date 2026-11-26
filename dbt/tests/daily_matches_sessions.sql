-- Reconciliación: la serie diaria debe sumar exactamente las sesiones de la tabla de hechos.
select d.total, s.total
from (select sum(sessions) as total from {{ ref('mart_daily') }}) d
cross join (select count(*) as total from {{ ref('fct_sessions') }}) s
where d.total <> s.total
