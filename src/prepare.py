"""
Étape 1 : prépare les trois tables de base (France métropolitaine).

  data/stores.csv   grandes surfaces alimentaires soumises à la loi Garot (BPE 2025, B104/B105, APE 47.11D/F)
  data/aid.csv      lieux d'aide alimentaire (OpenStreetMap, filtrés : les noms de rues sont exclus)
  data/communes.csv population 2023 et taux de pauvreté par commune (INSEE, comparateur de territoires)

Entrées (data/raw/, voir README pour les téléchargements) : BPE25.parquet, osm_aide.json, comparateur.parquet
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data"

# ------------------------------------------------------------------ magasins
cols = ["TYPEQU", "APET", "NOMRS", "DEP", "DEPCOM", "LIBCOM", "BV2022", "DENS7", "LONGITUDE", "LATITUDE", "QUALITE_XY"]
b = pd.read_parquet(RAW / "BPE25.parquet", columns=cols, filters=[("TYPEQU", "in", ["B104", "B105"])])
n0 = len(b)
b = b[b.APET.isin(["4711D", "4711F"])]                       # supermarchés et hypermarchés (alimentaires)
n_ape = len(b)
b = b[~b.DEP.str.startswith("97")]                           # métropole seulement
b = b.dropna(subset=["LONGITUDE", "LATITUDE"])
b["type"] = b.APET.map({"4711D": "supermarche", "4711F": "hypermarche"})
stores = b.rename(columns={"NOMRS": "enseigne", "LONGITUDE": "lon", "LATITUDE": "lat", "DEPCOM": "com",
                           "LIBCOM": "commune", "DEP": "dep", "BV2022": "bv", "DENS7": "dens7"})
stores = stores[["type", "enseigne", "com", "commune", "dep", "bv", "dens7", "lon", "lat"]].reset_index(drop=True)
stores.index.name = "id"
stores.to_csv(OUT / "stores.csv")

# ------------------------------------------------------------------ lieux d'aide (OSM)
RESEAUX = [
    ("restos_du_coeur", r"resto"),
    ("secours_populaire", r"secours\s*populaire"),
    ("banque_alimentaire", r"banque\s*alimentaire"),
    ("epicerie_solidaire", r"[ée]picerie\s*(solidaire|sociale)"),
    ("croix_rouge", r"croix[- ]rouge"),
    ("secours_catholique", r"secours\s*catholique"),
    ("emmaus", r"emma[üu]s"),
]
NON_LIEU = ("highway", "public_transport", "railway", "place", "route", "type", "historic", "landuse",
            "leisure", "tourism", "waterway", "natural")
SOCIAL = lambda t: (t.get("amenity") in ("social_facility", "social_centre", "community_centre")
                    or "office" in t or t.get("social_facility") == "food_bank")

rows, rejets = [], {"nom_de_lieu_ou_rue": 0, "emmaus_ou_hors_aide_alim": 0, "croix_rouge_ou_sc_non_social": 0,
                     "hors_metropole": 0}
for e in json.loads((RAW / "osm_aide.json").read_text())["elements"]:
    t = e["tags"]
    lat = e.get("lat", e.get("center", {}).get("lat"))
    lon = e.get("lon", e.get("center", {}).get("lon"))
    name = t.get("name", "")
    res = next((r for r, pat in RESEAUX if re.search(pat, name, re.I)), "autre_banque_alimentaire")
    if any(k in t for k in NON_LIEU) and not SOCIAL(t):
        rejets["nom_de_lieu_ou_rue"] += 1
        continue
    if res == "emmaus" or t.get("shop") in ("second_hand", "clothes", "charity") and res not in (
            "restos_du_coeur", "banque_alimentaire", "epicerie_solidaire"):
        rejets["emmaus_ou_hors_aide_alim"] += 1          # vestiboutiques, dépôts : pas d'aide alimentaire
        continue
    if res in ("croix_rouge", "secours_catholique") and not SOCIAL(t):
        rejets["croix_rouge_ou_sc_non_social"] += 1      # postes de secours, centres de santé...
        continue
    if res == "autre_banque_alimentaire" and t.get("social_facility") != "food_bank":
        rejets["emmaus_ou_hors_aide_alim"] += 1
        continue
    if lat is None or not (41 <= lat <= 51.5 and -5.5 <= lon <= 10):
        rejets["hors_metropole"] += 1
        continue
    rows.append(dict(osm=f"{e['type']}/{e['id']}", reseau=res, nom=name, lon=lon, lat=lat))
aid = pd.DataFrame(rows).drop_duplicates(subset=["reseau", "lon", "lat"])
aid.to_csv(OUT / "aid.csv", index=False)

# ------------------------------------------------------------------ communes
c = pd.read_parquet(RAW / "comparateur.parquet")
c = c[c.GEO_OBJECT.isin(["COM", "DEP", "BV2022"])]
pop = c[(c.TAB_MEASURE == "POP") & (c.TIME_PERIOD == "2023")]
pauv = c[c.TAB_MEASURE == "PR_MD60"]
pauv = pauv.sort_values("TIME_PERIOD").groupby(["GEO_OBJECT", "GEO"]).OBS_VALUE.last()
pop = pop.set_index(["GEO_OBJECT", "GEO"]).OBS_VALUE
geo = c[["GEO_OBJECT", "GEO", "GEO_LABEL"]].drop_duplicates(["GEO_OBJECT", "GEO"]).set_index(["GEO_OBJECT", "GEO"])
t = geo.join(pop.rename("pop")).join(pauv.rename("taux_pauvrete")).reset_index()
t.columns = ["niveau", "code", "libelle", "pop", "taux_pauvrete"]
t.to_csv(OUT / "territoires.csv", index=False)

# ------------------------------------------------------------------ annuaires officiels (vérité terrain)
# On ne garde que le réseau, la commune et les coordonnées : pas de mail ni de téléphone.
OFFICIEL = {
    "occitanie": ("occitanie.geojson", "associatio", ["09", "11", "12", "30", "31", "32", "34", "46", "48", "65", "66", "81", "82"]),
    "isere": ("isere.geojson", "structure", ["38"]),
    "finistere": ("finistere.geojson", "nom_de_la_structure_porteuse", ["29"]),
}
off = []
for terr, (f, col, deps) in OFFICIEL.items():
    for ft in json.loads((RAW / "officiel" / f).read_text())["features"]:
        g = ft["geometry"]
        if not g:
            continue
        lon, lat = g["coordinates"][0] if g["type"] == "MultiPoint" else g["coordinates"]
        off.append(dict(territoire=terr, structure=ft["properties"].get(col), lon=lon, lat=lat))
off = pd.DataFrame(off).dropna(subset=["lon", "lat"])
off.to_csv(OUT / "aid_officiel.csv", index=False)
(OUT / "territoires_verite.json").write_text(json.dumps({k: v[2] for k, v in OFFICIEL.items()}))

audit = {
    "points_officiels": off.territoire.value_counts().to_dict(),
    "magasins_B104_B105": n0, "magasins_alimentaires_4711DF": n_ape, "magasins_metropole_geolocalises": len(stores),
    "par_type": stores.type.value_counts().to_dict(),
    "osm_elements": sum(rejets.values()) + len(rows), "osm_retenus": len(aid), "osm_rejets": rejets,
    "osm_par_reseau": aid.reseau.value_counts().to_dict(),
    "communes_avec_taux_pauvrete": int(t[(t.niveau == "COM")].taux_pauvrete.notna().sum()),
    "communes": int((t.niveau == "COM").sum()),
}
(ROOT / "results").mkdir(exist_ok=True)
(ROOT / "results" / "audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False))
print(json.dumps(audit, indent=2, ensure_ascii=False))
