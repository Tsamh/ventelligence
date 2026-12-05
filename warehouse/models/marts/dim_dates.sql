with bornes as (
    select min(jour) as debut, max(jour) as fin from {{ ref('stg_ventes') }}
),
jours as (
    select cast(unnest(generate_series(debut, fin, interval 1 day)) as date) as jour
    from bornes
)
select
    jour,
    year(jour) as annee,
    quarter(jour) as trimestre,
    month(jour) as mois,
    strftime(jour, '%Y-%m') as annee_mois,
    isodow(jour) as jour_semaine,
    isodow(jour) in (6, 7) as est_week_end
from jours
