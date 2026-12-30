-- The table to alert on: how complete and how clean was each day's delivery?
with expected as (
    select
        measured_date,
        count(*) as expected_readings,
        sum(case when has_reading then 1 else 0 end) as received_readings
    from {{ ref('fct_cell_hour') }}
    group by measured_date
),

delivered as (
    select
        measured_date,
        sum(case when delivery_number > 1 then 1 else 0 end) as duplicate_rows,
        sum(case when delivery_number = 1 and has_null then 1 else 0 end) as null_readings,
        sum(case when delivery_number = 1 and is_out_of_range then 1 else 0 end) as out_of_range_readings,
        sum(case when delivery_number = 1 and is_late then 1 else 0 end) as late_readings
    from {{ ref('stg_cell_kpis') }}
    group by measured_date
),

combined as (
    select
        expected.measured_date,
        expected.expected_readings,
        expected.received_readings,
        expected.expected_readings - expected.received_readings as missing_readings,
        coalesce(delivered.duplicate_rows, 0) as duplicate_rows,
        coalesce(delivered.null_readings, 0) as null_readings,
        coalesce(delivered.out_of_range_readings, 0) as out_of_range_readings,
        coalesce(delivered.late_readings, 0) as late_readings,
        round(100.0 * expected.received_readings / expected.expected_readings, 2) as completeness_pct
    from expected
    left join delivered on expected.measured_date = delivered.measured_date
)

select
    *,
    case
        when completeness_pct < {{ var('min_completeness_pct') }}
            or null_readings + out_of_range_readings > 0 then 'check'
        else 'ok'
    end as status
from combined
