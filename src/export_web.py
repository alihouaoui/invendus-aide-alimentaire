"""Étape 4 : données compactes pour la page de rendu (index.html). Sortie : results/web_data.json"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

import costs

ROOT = Path(__file__).resolve().parents[1]
S = costs.S
m = pd.read_csv(ROOT / "results/metrics_model.csv")
summary = json.loads((ROOT / "results/summary.json").read_text())
audit = json.loads((ROOT / "results/audit.json").read_text())

lab = S.territoire_verite.notna()
verite = []
for T in (5, 10, 15):
    verite.append(dict(seuil=T, osm_brut=int((S.loc[lab, "d_osm"] > T).sum()), vrai=int((S.loc[lab, "d_vraie"] > T).sum()),
                       national_osm=int((S.d_osm > T).sum()), national_modele=round(float(S[f"p_isole_{T}km"].sum()))))

inB = np.zeros(len(S), bool)
inB[costs.CIBLES_B] = True
inC = np.zeros(len(S), bool)
inC[costs.CIBLES_C] = True

z = costs.bassins(costs.CENTRAL)
zones = z.head(15).reset_index()
zones["dep"] = zones.bv.str[:2]  # département du chef-lieu du bassin
iso = S.assign(p=S.p_isole_10km).sort_values("p", ascending=False).head(15)

data = {
    "params": costs.PARAMS,
    "stores": {"hyper": (S.type == "hypermarche").astype(int).tolist(),
               "p5": S.p_isole_5km.round(3).tolist(), "p10": S.p_isole_10km.round(3).tolist(), "p15": S.p_isole_15km.round(3).tolist(),
               "inB": inB.astype(int).tolist(), "inC": inC.astype(int).tolist()},
    "nC_bassins": len(costs.TOP_BV),
    "verite": verite,
    "metrics10": m[(m.seuil_km == 10) & (m.territoire_test == "tous")].fillna("").to_dict("records"),
    "metrics10_terr": m[(m.seuil_km == 10)].fillna("").to_dict("records"),
    "summary": summary,
    "audit": audit,
    "calibration": json.loads((ROOT / "results/calibration.json").read_text()),
    "zones": [dict(bassin=r.bassin, dep=r.dep, magasins=int(r.magasins), tonnes=round(r.tonnes_non_recuperees),
                   isoles=round(r.isoles_attendus, 1), pauvrete=r.taux_pauvrete) for r in zones.itertuples()],
    "isoles": [dict(commune=r.commune, dep=r.dep, type=r.type, p=round(r.p, 2), d_osm=round(r.d_osm, 1)) for r in iso.itertuples()],
}
(ROOT / "results/web_data.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
print("web_data.json :", round((ROOT / "results/web_data.json").stat().st_size / 1024), "Ko")
print(zones[["bassin", "dep", "magasins", "tonnes_non_recuperees"]].head(5))
print(iso[["commune", "dep", "type", "p", "d_osm"]].head(8))
