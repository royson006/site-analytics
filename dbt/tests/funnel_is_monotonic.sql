-- Un embudo nunca crece: cada etapa debe tener ≤ sesiones que la anterior.
select *
from {{ ref('mart_funnel') }}
where pct_of_previous > 1
