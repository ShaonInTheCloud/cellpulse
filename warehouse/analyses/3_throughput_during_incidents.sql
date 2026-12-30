-- How much speed did users lose while a cell had an open incident,
-- compared with the same cell at the same hour of day when it was healthy?
with hourly as (
    select
        cell_name,
        extract(hour from measured_at) as hour_of_day,
        incident_id,
        throughput_mbps
    from {{ ref('fct_cell_hour') }}
    where throughput_mbps is not null
),

normal as (
    select cell_name, hour_of_day, avg(throughput_mbps) as normal_mbps
    from hourly
    where incident_id is null
    group by cell_name, hour_of_day
)

select
    hourly.cell_name,
    hourly.incident_id,
    count(*) as hours,
    round(avg(hourly.throughput_mbps), 1) as avg_mbps,
    round(avg(normal.normal_mbps), 1) as normal_mbps,
    round(100 * (avg(hourly.throughput_mbps) / avg(normal.normal_mbps) - 1), 1) as change_pct
from hourly
inner join normal
    on hourly.cell_name = normal.cell_name
    and hourly.hour_of_day = normal.hour_of_day
where hourly.incident_id is not null
group by hourly.cell_name, hourly.incident_id
order by change_pct
