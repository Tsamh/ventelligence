-- Le CA total des marts journaliers doit égaler celui de la table de faits
select 1
from (select sum(chiffre_affaires) as ca from {{ ref('mart_ventes_journalieres') }}) j,
     (select sum(montant) as ca from {{ ref('fct_ventes') }}) f
where abs(j.ca - f.ca) > 1
