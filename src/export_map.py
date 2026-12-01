"""
Étape 5 : données de la carte interactive en aplats (carte.html). Sortie : results/map_agg.json

Deux maillages :
  - départements (contours simplifiés Admin Express, via france-geojson, Licence ouverte)
  - grille hexagonale de 10 km de rayon, calculée ici (pas de contour administratif nécessaire)
Pour chaque zone et chaque type de magasin (s = supermarché, h = hypermarché) :
  [nb magasins, isolés attendus 5/10/15 km, isolés selon OSM brut 5/10/15 km, tonnes non récupérées / an]
"""
import json
import math
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
s = pd.read_csv(ROOT / "results/stores_scored.csv", dtype={"dep": str, "bv": str})
aid = pd.read_csv(ROOT / "data/aid.csv")
off = pd.read_csv(ROOT / "data/aid_officiel.csv")
terr = pd.read_csv(ROOT / "data/territoires.csv", dtype={"code": str})
P = json.loads((ROOT / "params.json").read_text())
c = lambda k: P[k]["central"]
pot = s.type.map({"hypermarche": c("tonnes_donnables_hypermarche_an"), "supermarche": c("tonnes_donnables_supermarche_an")})
s["perdu"] = pot * (1 - (c("taux_recuperation_proche") * (1 - s.p_isole_10km) + c("taux_recuperation_isole") * s.p_isole_10km))
s["t"] = s.type.map({"supermarche": "s", "hypermarche": "h"})

# ------------------------------------------------------------------ grille hexagonale (projection locale en km)
LAT0, KM = 46.5, 111.32
RHEX = 10.0
proj = lambda lon, lat: (lon * KM * math.cos(math.radians(LAT0)), lat * KM)
unproj = lambda x, y: (x / (KM * math.cos(math.radians(LAT0))), y / KM)


def hex_of(lon, lat):
    x, y = proj(lon, lat)
    q = (math.sqrt(3) / 3 * x - y / 3) / RHEX
    r = (2 / 3 * y) / RHEX
    # arrondi en coordonnées cubiques
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = round(cx), round(cy), round(cz)
    dx, dy, dz = abs(rx - cx), abs(ry - cy), abs(rz - cz)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        ry = -rx - rz
    else:
        rz = -rx - ry
    return int(rx), int(rz)


def hex_poly(q, r):
    cx = RHEX * math.sqrt(3) * (q + r / 2)
    cy = RHEX * 1.5 * r
    pts = []
    for k in range(7):
        a = math.radians(60 * k - 30)
        lon, lat = unproj(cx + RHEX * math.cos(a), cy + RHEX * math.sin(a))
        pts.append([round(lon, 4), round(lat, 4)])
    return pts, unproj(cx, cy)


def agg(keys):
    """keys : clé de zone pour chaque magasin -> {zone: {'s': [...], 'h': [...]}}"""
    out = defaultdict(lambda: {"s": [0] * 8, "h": [0] * 8})
    for k, r in zip(keys, s.itertuples()):
        v = out[k][r.t]
        v[0] += 1
        v[1] += r.p_isole_5km; v[2] += r.p_isole_10km; v[3] += r.p_isole_15km
        v[4] += r.d_osm > 5; v[5] += r.d_osm > 10; v[6] += r.d_osm > 15
        v[7] += r.perdu
    return {k: {t: [round(x, 2) for x in v[t]] for t in v} for k, v in out.items()}


def count(keys):
    d = defaultdict(int)
    for k in keys:
        d[k] += 1
    return d


# ------------------------------------------------------------------ départements
geo = json.loads((ROOT / "data/raw/departements.geojson").read_text())
dep_t = terr[terr.niveau == "DEP"].set_index("code")
A = agg(s.dep)
from sklearn.neighbors import BallTree  # noqa: E402  (affectation des lieux d'aide au département du magasin le plus proche)
import numpy as np  # noqa: E402
tree = BallTree(np.radians(s[["lat", "lon"]].to_numpy()), metric="haversine")
dep_of = lambda df: s.dep.to_numpy()[tree.query(np.radians(df[["lat", "lon"]].to_numpy()))[1][:, 0]]
aosm, aoff = count(dep_of(aid)), count(dep_of(off))
deps = []
for f in geo["features"]:
    code = f["properties"]["code"]
    if code not in A:
        continue
    pr = {"id": code, "nom": f["properties"]["nom"], **A[code], "aosm": aosm.get(code, 0), "aoff": aoff.get(code, 0),
          "pop": float(dep_t["pop"].get(code, float("nan"))), "pauv": float(dep_t.taux_pauvrete.get(code, float("nan")))}
    pr = {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in pr.items()}
    deps.append({"type": "Feature", "properties": pr, "geometry": f["geometry"]})

# ------------------------------------------------------------------ hexagones
hk = [hex_of(lo, la) for lo, la in zip(s.lon, s.lat)]
H = agg(hk)
haosm = count(hex_of(lo, la) for lo, la in zip(aid.lon, aid.lat))
haoff = count(hex_of(lo, la) for lo, la in zip(off.lon, off.lat))
nom_hex = s.assign(h=hk).groupby("h").commune.agg(lambda x: x.value_counts().index[0].title())
hexes = []
for k, v in H.items():
    poly, (clon, clat) = hex_poly(*k)
    hexes.append({"type": "Feature", "properties": {"id": f"{k[0]}_{k[1]}", "nom": f"autour de {nom_hex[k]}", **v,
                                                    "aosm": haosm.get(k, 0), "aoff": haoff.get(k, 0)},
                  "geometry": {"type": "Polygon", "coordinates": [poly]}})

zones = pd.read_csv(ROOT / "results/zones.csv", dtype={"code_bv": str}).head(30)
out = {"departements": {"type": "FeatureCollection", "features": deps},
       "hexagones": {"type": "FeatureCollection", "features": hexes},
       "rayon_hex_km": RHEX,
       "zones": zones[["code_bv", "bassin", "magasins", "tonnes_non_recuperees"]].values.tolist()}
(ROOT / "results/map_agg.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
print(len(deps), "départements,", len(hexes), "hexagones,", round((ROOT / "results/map_agg.json").stat().st_size / 1024), "Ko")

# ------------------------------------------------------------------ onglet Macro : un enregistrement par magasin
# [lon, lat, hyper, p10, cible B, cible C, index du lieu d'aide OSM le plus proche, dep]
import costs  # noqa: E402

inB = np.zeros(len(s), int); inB[costs.CIBLES_B] = 1
inC = np.zeros(len(s), int); inC[costs.CIBLES_C] = 1
near = BallTree(np.radians(aid[["lat", "lon"]].to_numpy()), metric="haversine").query(np.radians(s[["lat", "lon"]].to_numpy()))[1][:, 0]
macro = {
    "stores": [[round(r.lon, 4), round(r.lat, 4), int(r.type == "hypermarche"), round(r.p_isole_10km, 3), int(b), int(c), int(n), r.dep]
               for r, b, c, n in zip(s.itertuples(), inB, inC, near)],
    "aid": [[round(r.lon, 4), round(r.lat, 4)] for r in aid.itertuples()],
    "bassins_C": int(len(costs.TOP_BV)),
    "bassins_C_par_dep": s[s.bv.isin(costs.TOP_BV)].groupby("dep").bv.nunique().to_dict(),
    "params": {k: v["central"] for k, v in P.items() if isinstance(v, dict)},
    "horizon": P["horizon_ans"],
}
(ROOT / "results/macro.json").write_text(json.dumps(macro, ensure_ascii=False, separators=(",", ":")))
print("macro.json :", round((ROOT / "results/macro.json").stat().st_size / 1024), "Ko")
