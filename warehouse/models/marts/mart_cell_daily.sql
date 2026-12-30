-- Daily health per cell, for dashboards.
select
    measured_date,
    cell_id,
    cell_name,
    round(avg(throughput_mbps), 2) as avg_throughput_mbps,
    round(max(prb_util_pct), 1) as peak_load_pct,
    round(max(drop_rate_pct), 2) as worst_drop_rate_pct,
    round(min(ho_success_pct), 1) as worst_handover_pct,
    sum(case when incident_id is not null then 1 else 0 end) as incident_hours
from {{ ref('fct_cell_hour') }}
group by measured_date, cell_id, cell_name
