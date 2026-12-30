-- Which faults does the agent fix itself, and which still need an engineer?
select
    diagnosed_cause,
    count(*) as incidents,
    sum(case when status = 'resolved' then 1 else 0 end) as fixed_automatically,
    sum(case when status <> 'resolved' then 1 else 0 end) as sent_to_engineer,
    round(avg(hours_to_normal), 1) as avg_hours_to_normal
from {{ ref('stg_incidents') }}
group by diagnosed_cause
