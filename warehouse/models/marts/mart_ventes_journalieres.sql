select
    d.jour,
    d.est_week_end,
    f.canal,
    count(distinct f.commande_id) as nb_commandes,
    sum(f.quantite) as unites_vendues,
    round(sum(f.montant), 2) as chiffre_affaires,
    round(sum(f.montant) / count(distinct f.commande_id), 2) as panier_moyen
from {{ ref('fct_ventes') }} f
join {{ ref('dim_dates') }} d using (jour)
group by 1, 2, 3
