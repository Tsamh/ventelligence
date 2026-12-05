select
    p.produit_id,
    p.nom,
    p.categorie,
    sum(f.quantite) as unites_vendues,
    round(sum(f.montant), 2) as chiffre_affaires,
    count(distinct f.commande_id) as nb_commandes,
    rank() over (order by sum(f.montant) desc) as rang_ca
from {{ ref('fct_ventes') }} f
join {{ ref('dim_produits') }} p using (produit_id)
group by 1, 2, 3
