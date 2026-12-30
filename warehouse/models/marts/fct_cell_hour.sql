-- One row per cell and hour, including hours that never arrived.
-- Partitioned by day and clustered by cell, so a query for one day or one cell scans little data.
{{ config(
    partition_by={'field': 'measured_date', 'data_type': 'date'} if target.type == 'bigquery' else none,
    cluster_by=['cell_id'] if target.type == 'bigquery' else none
) }}

with bounds as (
    select min(measured_at) as first_hour, max(measured_at) as last_hour
    from {{ ref('stg_cell_kpis') }}
),

hours as (
    select measured_at
    from bounds, {{ hour_spine('bounds.first_hour', 'bounds.last_hour') }}
),

expected as (
    select cells.cell_id, cells.cell_name, hours.measured_at
    from {{ ref('raw_cells') }} as cells
    cross join hours
),

readings as (
    select *
    from {{ ref('stg_cell_kpis') }}
    where delivery_number = 1
)

select
    expected.cell_id,
    expected.cell_name,
    expected.measured_at,
    cast(expected.measured_at as date) as measured_date,
    readings.cell_id is not null as has_reading,
    coalesce(readings.has_null or readings.is_out_of_range, false) as has_bad_value,
    case when not readings.is_out_of_range then readings.rsrp_dbm end as rsrp_dbm,
    case when not readings.is_out_of_range then readings.sinr_db end as sinr_db,
    case when not readings.is_out_of_range then readings.prb_util_pct end as prb_util_pct,
    case when not readings.is_out_of_range then readings.throughput_mbps end as throughput_mbps,
    case when not readings.is_out_of_range then readings.drop_rate_pct end as drop_rate_pct,
    case when not readings.is_out_of_range then readings.ho_success_pct end as ho_success_pct,
    incidents.incident_id
from expected
left join readings
    on expected.cell_id = readings.cell_id
    and expected.measured_at = readings.measured_at
left join {{ ref('stg_incidents') }} as incidents
    on expected.cell_id = incidents.cell_id
    and expected.measured_at >= incidents.first_flag_at
    and (expected.measured_at <= incidents.closed_at or incidents.closed_at is null)
