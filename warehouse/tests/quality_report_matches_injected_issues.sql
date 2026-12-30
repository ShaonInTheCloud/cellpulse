-- The export plants a known number of problems per day. The quality report must find
-- exactly those: nothing missed, nothing invented. Any row returned here is a failure.
with found as (
    select measured_date as issue_date, 'duplicate' as issue, duplicate_rows as n from {{ ref('mart_data_quality_daily') }}
    union all
    select measured_date, 'missing', missing_readings from {{ ref('mart_data_quality_daily') }}
    union all
    select measured_date, 'null_value', null_readings from {{ ref('mart_data_quality_daily') }}
    union all
    select measured_date, 'out_of_range', out_of_range_readings from {{ ref('mart_data_quality_daily') }}
    union all
    select measured_date, 'late', late_readings from {{ ref('mart_data_quality_daily') }}
),

found_only as (
    select * from found where n > 0
)

select
    coalesce(found_only.issue_date, truth.issue_date) as issue_date,
    coalesce(found_only.issue, truth.issue) as issue,
    found_only.n as found,
    truth.cell_hours as planted
from found_only
full outer join {{ ref('injected_issues') }} as truth
    on found_only.issue_date = truth.issue_date
    and found_only.issue = truth.issue
where coalesce(found_only.n, 0) <> coalesce(truth.cell_hours, 0)
