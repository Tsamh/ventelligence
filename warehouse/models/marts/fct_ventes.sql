select
    v.vente_id,
    v.commande_id,
    v.canal,
    v.point_de_vente,
    v.date_vente,
    v.jour,
    v.produit_id,
    p.categorie,
    v.quantite,
    v.prix_unitaire,
    v.montant,
    round(100.0 * (v.prix_unitaire - p.prix_catalogue) / nullif(p.prix_catalogue, 0), 2)
        as ecart_prix_catalogue_pct
from {{ ref('stg_ventes') }} v
join {{ ref('dim_produits') }} p using (produit_id)
