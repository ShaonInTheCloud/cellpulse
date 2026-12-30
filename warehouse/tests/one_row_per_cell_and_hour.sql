select cell_id, measured_at
from {{ ref('fct_cell_hour') }}
group by cell_id, measured_at
having count(*) > 1
