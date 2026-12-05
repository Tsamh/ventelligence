select
    r.run_id,
    r.canal,
    r.motif,
    count(*) as nb_rejets
from {{ source('raw', 'rejets') }} r
group by 1, 2, 3
