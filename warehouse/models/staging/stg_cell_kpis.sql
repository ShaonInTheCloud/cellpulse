-- Every reading as delivered, typed and labelled. Nothing is dropped here:
-- the flags let the marts clean the data and the quality report count what was wrong.
select
    cell_id,
    measured_at,
    cast(measured_at as date) as measured_date,
    loaded_at,
    rsrp_dbm,
    sinr_db,
    prb_util_pct,
    throughput_mbps,
    drop_rate_pct,
    ho_success_pct,
    row_number() over (partition by cell_id, measured_at order by loaded_at) as delivery_number,
    {{ dbt.datediff('measured_at', 'loaded_at', 'hour') }} > {{ var('late_after_hours') }} as is_late,
    (
        rsrp_dbm is null or sinr_db is null or prb_util_pct is null
        or throughput_mbps is null or drop_rate_pct is null or ho_success_pct is null
    ) as has_null,
    coalesce(
        rsrp_dbm not between -140 and -40
        or prb_util_pct not between 0 and 100
        or throughput_mbps < 0
        or drop_rate_pct not between 0 and 100
        or ho_success_pct not between 0 and 100,
        false
    ) as is_out_of_range
from {{ ref('raw_cell_kpis') }}
