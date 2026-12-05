with mensuel as (
    select
        d.annee_mois,
        f.canal,
        round(sum(f.montant), 2) as chiffre_affaires,
        count(distinct f.commande_id) as nb_commandes
    from {{ ref('fct_ventes') }} f
    join {{ ref('dim_dates') }} d using (jour)
    group by 1, 2
)
select
    annee_mois,
    canal,
    chiffre_affaires,
    nb_commandes,
    lag(chiffre_affaires) over (partition by canal order by annee_mois) as ca_mois_precedent,
    round(100.0 * (chiffre_affaires - lag(chiffre_affaires) over (partition by canal order by annee_mois))
          / nullif(lag(chiffre_affaires) over (partition by canal order by annee_mois), 0), 2)
        as croissance_pct
from mensuel
