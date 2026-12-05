select produit_id, nom, categorie, prix_catalogue
from {{ ref('stg_produits') }}
