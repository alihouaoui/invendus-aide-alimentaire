# Data to Decision — Invendus alimentaires des grandes surfaces : où agir ?

> **En une phrase** : la « carte des déserts » d'aide alimentaire signale environ 7 fois trop de magasins isolés ; seuls ~5 % des grandes surfaces sont vraiment à plus de 10 km d'une association, et 95 % des invendus perdus le sont *près* d'une association. Le levier est la capacité de ramasse, pas la distance.

## Problématique

> **Où les invendus alimentaires des grandes surfaces finissent-ils à la poubelle faute d'association pour les récupérer, et où le réseau d'aide alimentaire doit-il investir en priorité ?**

- **Contexte** : depuis la loi Garot (2016), toute grande surface alimentaire de plus de 400 m² doit proposer une convention de don à une association. Aucune donnée publique ne dit combien chaque magasin donne réellement.
- **Hypothèse** (fixée le 01/12/2026 avant l'entraînement du modèle) : en territoire jamais vu, un modèle repère les magasins à plus de 10 km d'un point d'aide avec une AUC ≥ 0,80 et une précision au moins 2 fois meilleure que la règle « distance OSM > 10 km ».
- **Résultat** : AUC 0,88 (atteint), précision ×1,4 (non atteint) → **hypothèse rejetée**. Le modèle est bien calibré pour **compter** les magasins isolés, pas pour en désigner un à coup sûr.
- **Options chiffrées sur 3 ans** (scénario central, avec le modèle ; la référence « règle OSM » donne le même bilan réel mais aurait annoncé B à l'équilibre) : A. ne rien faire ; B. tournées vers les 200 magasins les plus isolés : **−1,7 M€** (rentable dans 19 % des scénarios) ; C. capacité de ramasse dans les 30 bassins de vie qui perdent le plus : **+15 M€** (rentable dans 66 % des scénarios, très incertain).

**En ligne** : [carte interactive](https://alihouaoui.github.io/invendus-aide-alimentaire/carte.html) · [synthèse et simulateur](https://alihouaoui.github.io/invendus-aide-alimentaire/)

Rendus :
- `carte.html`, onglet **Macro** : on choisit l'option A, B ou C, la France se colore selon les tonnes récupérées, et un clic sur un département montre les **flux animés** magasins → associations et compare les trois options au même endroit sur 36 mois (lien direct : `carte.html?onglet=macro&opt=C&dep=59`) ;
- `carte.html` : **carte interactive** (14 533 grandes surfaces colorées par probabilité d'isolement, distance OSM ou tonnes perdues ; lieux d'aide OSM et officiels ; filtres, seuil 5/10/15 km, indicateurs de la zone affichée, 30 bassins prioritaires cliquables) ;
- `index.html` : synthèse (chiffres clés, vérification OSM vs réalité, hypothèse, simulateur des options, classements) ;
- `soutenance/pitch_technique.pptx` (12 diapos) et `soutenance/pitch_grand_public.pptx` (7 diapos, sans jargon), notes de présentation incluses, régénérés par `soutenance/make_decks.py` ;
- `rapport/rapport_strategique.pdf` : **rapport stratégique** (4 pages) : situation, options A/B/C chiffrées avec le modèle **et avec la référence** (règle OSM), recommandation et pilote, personnes touchées, conformité, prochaines étapes ;
- `rapport/benefices.pdf` : rapport des bénéfices chiffrés (5 pages, généré par `src/benefices.py`) ;
- `rapport/rapport.pdf` : **rapport de recherche** (12 pages) : problématique, hypothèse, données, croisement, modèle et ses limites, options chiffrées, limites.

## Données

| Source | Contenu utilisé | Licence | Extraction |
|---|---|---|---|
| [INSEE, Base permanente des équipements 2025](https://www.insee.fr/fr/statistiques/8217525) | 14 533 grandes surfaces de métropole : codes B104/B105, APE 47.11D (supermarché) et 47.11F (hypermarché), coordonnées | Licence ouverte | 01/12/2026 |
| [INSEE, comparateur de territoires](https://www.insee.fr/fr/statistiques/2521169) | Population 2023, taux de pauvreté par commune et bassin de vie | Licence ouverte | 01/12/2026 |
| OpenStreetMap via Overpass API | Lieux d'aide alimentaire : 4 272 éléments trouvés, 1 115 gardés (1 862 noms de rues ou arrêts de bus écartés) | ODbL | 01/12/2026 |
| [DREAL Occitanie](https://www.data.gouv.fr/datasets/points-de-distribution-daide-alimentaire-en-occitanie) (610 points, 2021), [Isère](https://www.data.gouv.fr/datasets/dispositifs-daide-alimentaire-en-isere) (196, 2026), [Finistère](https://www.data.gouv.fr/datasets/aide-alimentaire-en-finistere) (137, 2024) | Annuaires officiels d'aide alimentaire = **vérité terrain**. Seuls le réseau, la commune et les coordonnées sont gardés (pas de mail ni de téléphone) | non précisée / Licence ouverte | 01/12/2026 |
| ADEME, Banques Alimentaires, estimations publiques | Hypothèses de `params.json` (champ `source` de chacune) | publications publiques | 01/12/2026 |

## Régénérer

```bash
python3.12 -m venv .venv && .venv/bin/pip install pandas pyarrow scipy scikit-learn matplotlib requests
# données brutes dans data/raw/ (non versées, ~180 Mo) : BPE25.parquet, comparateur.parquet,
# osm_aide.json (requête data/raw/q.overpass), officiel/{occitanie,isere,finistere}.geojson
.venv/bin/python src/prepare.py      # magasins, lieux d'aide, territoires
.venv/bin/python src/model.py        # modèle « magasin isolé », validation territoire inconnu
.venv/bin/python src/costs.py        # options A/B/C, sensibilité, Monte-Carlo, zones
.venv/bin/python src/export_web.py   # données de la synthèse
.venv/bin/python src/export_map.py   # données de la carte
.venv/bin/python src/figures.py      # figures, tableaux et chiffres du rapport
.venv/bin/python src/benefices.py    # chiffres du rapport des bénéfices
(cd rapport && for f in rapport rapport_strategique benefices; do xelatex $f.tex; xelatex $f.tex; done)  # PDF (TeX Live)
.venv/bin/python soutenance/make_decks.py   # présentations (pip install python-pptx)
.venv/bin/python -m http.server 5080 # puis http://localhost:5080 et /carte.html
```

Le port 5060 est bloqué par les navigateurs (port SIP), d'où 5080.

## Limites

- Aucune mesure publique des dons par magasin : les tonnes donnables sont estimées, avec des fourchettes larges.
- Les annuaires officiels sont eux aussi incomplets et datés : l'isolement « réel » est une borne haute.
- Modèle appris sur 3 territoires (15 départements) puis appliqué à toute la métropole.
- Le taux de récupération de 24 % (ADEME, Grenoble) est la donnée la plus influente et n'est pas nationale.

## Ce qui n'est pas versé

- `data/raw/` (~180 Mo) : fichiers sources INSEE, OSM, annuaires et contours, à retélécharger (voir « Données »).
- `data/aid_officiel.csv` : points des annuaires officiels. La licence de l'annuaire Occitanie n'est pas précisée, donc il n'est pas redistribué ; `src/prepare.py` le régénère depuis les sources.
- Aucune donnée personnelle, aucune clé d'API.

Les données dérivées d'OpenStreetMap (`data/aid.csv`) restent sous licence ODbL : © contributeurs OpenStreetMap.
