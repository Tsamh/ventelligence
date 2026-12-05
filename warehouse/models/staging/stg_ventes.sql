select
    vente_id,
    commande_id,
    canal,
    point_de_vente,
    date_vente,
    cast(date_vente as date) as jour,
    upper(trim(produit_id)) as produit_id,
    quantite,
    prix_unitaire,
    montant,
    run_id,
    charge_le
from {{ source('raw', 'ventes') }}
