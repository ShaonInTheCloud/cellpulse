-- What does the agent fix by itself?
select *
from {{ ref('mart_incidents_by_cause') }}
order by incidents desc, diagnosed_cause
