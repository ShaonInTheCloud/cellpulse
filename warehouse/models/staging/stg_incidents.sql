select
    incident_id,
    cell_id,
    first_flag_at,
    opened_at,
    fix_applied_at,
    closed_at,
    diagnosed_cause,
    action_taken,
    status,
    {{ dbt.datediff('first_flag_at', 'closed_at', 'hour') }} as hours_to_normal
from {{ ref('raw_incidents') }}
