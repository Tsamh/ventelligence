-- Une vente doit toujours avoir une quantité et un montant strictement positifs
select vente_id from {{ ref('fct_ventes') }}
where quantite <= 0 or montant <= 0
