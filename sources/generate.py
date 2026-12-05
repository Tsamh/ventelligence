"""Génère des données de vente synthétiques et volontairement imparfaites.

Trois canaux simulent les plateformes de l'entreprise :
- boutique en ligne : commandes JSON servies par une API REST (sources/api_boutique.py)
- magasins physiques : un export CSV par magasin (séparateur ;, virgule décimale, dates jj/mm/aaaa)
- réseaux sociaux : ventes stockées dans une base relationnelle (SQLite)

Les défauts injectés (doublons, espaces, casse, quantités manquantes, produits
inconnus, commandes annulées) servent à éprouver l'étape de transformation.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

PRODUITS = [
    ("P001", "Thiéboudienne en conserve", "Épicerie", 2500),
    ("P002", "Café Touba 250g", "Épicerie", 1500),
    ("P003", "Bissap séché 500g", "Épicerie", 1200),
    ("P004", "Boubou brodé", "Mode", 35000),
    ("P005", "Sandales en cuir", "Mode", 12000),
    ("P006", "Pagne wax 6 yards", "Mode", 18000),
    ("P007", "Smartphone Android", "Électronique", 95000),
    ("P008", "Écouteurs Bluetooth", "Électronique", 15000),
    ("P009", "Power bank 20000mAh", "Électronique", 13000),
    ("P010", "Savon au karité", "Beauté", 800),
    ("P011", "Beurre de karité 250ml", "Beauté", 3000),
    ("P012", "Parfum thiouraye", "Beauté", 5000),
]
MAGASINS = ["dakar_plateau", "thies_centre", "saint_louis"]
PLATEFORMES = ["instagram", "facebook", "tiktok"]
DEBUT = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _date_aleatoire(rng: random.Random, jours: int) -> datetime:
    jour = rng.randrange(jours)
    # Plus d'activité le week-end et en fin d'année
    if rng.random() < 0.15:
        jour = max(0, jours - 1 - rng.randrange(min(30, jours)))
    return DEBUT + timedelta(days=jour, hours=rng.randrange(8, 22), minutes=rng.randrange(60))


def _produit(rng: random.Random):
    return rng.choices(PRODUITS, weights=[8, 10, 6, 2, 4, 5, 1, 4, 3, 9, 6, 5])[0]


def generer_produits(dossier: Path) -> Path:
    chemin = dossier / "produits.csv"
    with chemin.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["produit_id", "nom", "categorie", "prix_catalogue"])
        w.writerows(PRODUITS)
    return chemin


def generer_boutique(dossier: Path, rng: random.Random, n: int, jours: int) -> Path:
    commandes = []
    for i in range(1, n + 1):
        date = _date_aleatoire(rng, jours)
        lignes = []
        for _ in range(rng.choice([1, 1, 1, 2, 3])):
            pid, _, _, prix = _produit(rng)
            lignes.append({"sku": pid, "quantity": rng.choice([1, 1, 2, 3]), "unit_price": prix})
        commandes.append({
            "order_id": f"WEB-{i:06d}",
            "created_at": date.isoformat(),
            "status": rng.choices(["paid", "shipped", "cancelled"], weights=[60, 35, 5])[0],
            "customer_country": rng.choice(["SN", "SN", "SN", "ML", "CI", "FR"]),
            "items": lignes,
        })
    # Doublons renvoyés par l'API (rejeu côté plateforme)
    commandes += rng.sample(commandes, k=max(1, n // 50))
    chemin = dossier / "boutique_en_ligne.json"
    chemin.write_text(json.dumps(commandes, ensure_ascii=False), encoding="utf-8")
    return chemin


def generer_magasins(dossier: Path, rng: random.Random, n: int, jours: int) -> Path:
    rep = dossier / "magasins"
    rep.mkdir(parents=True, exist_ok=True)
    for magasin in MAGASINS:
        lignes = []
        for i in range(1, n + 1):
            date = _date_aleatoire(rng, jours)
            pid, _, _, prix = _produit(rng)
            code = pid
            if rng.random() < 0.05:
                code = f" {pid.lower()} "
            if rng.random() < 0.01:
                code = "P999"  # produit inconnu
            qte = "" if rng.random() < 0.01 else str(rng.choice([1, 1, 2, 4]))
            lignes.append([
                f"{magasin[:3].upper()}-{i:06d}",
                date.strftime("%d/%m/%Y %H:%M"),
                code,
                qte,
                f"{prix:.2f}".replace(".", ","),
            ])
        lignes += rng.sample(lignes, k=max(1, n // 40))
        with (rep / f"{magasin}.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["ticket", "date", "code_produit", "qte", "prix_unitaire"])
            w.writerows(lignes)
    return rep


def generer_social(dossier: Path, rng: random.Random, n: int, jours: int) -> Path:
    chemin = dossier / "social.db"
    if chemin.exists():
        chemin.unlink()
    con = sqlite3.connect(chemin)
    con.execute(
        "CREATE TABLE ventes_sociales (id INTEGER PRIMARY KEY, plateforme TEXT, "
        "horodatage INTEGER, produit TEXT, quantite INTEGER, montant_total REAL)"
    )
    for i in range(1, n + 1):
        date = _date_aleatoire(rng, jours)
        pid, _, _, prix = _produit(rng)
        qte = rng.choice([1, 1, 2])
        montant = prix * qte * (0.9 if rng.random() < 0.2 else 1.0)  # code promo
        con.execute(
            "INSERT INTO ventes_sociales VALUES (?, ?, ?, ?, ?, ?)",
            (i, rng.choice(PLATEFORMES).capitalize(), int(date.timestamp()), pid.lower(),
             qte if rng.random() > 0.01 else 0, round(montant, 2)),
        )
    con.commit()
    con.close()
    return chemin


def generer(dossier: Path, seed: int = 42, n: int = 1500, jours: int = 330) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    generer_produits(dossier)
    generer_boutique(dossier, rng, n, jours)
    generer_magasins(dossier, rng, n // 2, jours)
    generer_social(dossier, rng, n // 3, jours)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dossier", default="data/sources")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--n", type=int, default=1500)
    a = p.parse_args()
    generer(Path(a.dossier), seed=a.seed, n=a.n)
    print(f"Données générées dans {a.dossier}")
