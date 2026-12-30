-- Which days had the worst deliveries, and why?
select
    measured_date, completeness_pct, missing_readings, duplicate_rows,
    null_readings, out_of_range_readings, late_readings, status
from {{ ref('mart_data_quality_daily') }}
where status = 'check'
order by completeness_pct, measured_date
limit 8
