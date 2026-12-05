select
    upper(trim(produit_id)) as produit_id,
    nom,
    categorie,
    prix_catalogue
from {{ source('raw', 'produits') }}
