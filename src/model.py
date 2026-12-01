"""
Étape 2 : le modèle « magasin réellement isolé ».

Question : pour chaque grande surface, est-elle à plus de T km du point d'aide alimentaire le plus proche ?
Problème : OpenStreetMap n'a qu'une partie des points d'aide. La distance OSM brute surestime donc l'isolement.
Vérité terrain : 3 annuaires officiels (Occitanie, Isère, Finistère), réunis avec OSM.

Hypothèse fixée AVANT d'entraîner le modèle (journal, 01/12/2026) :
  H : en territoire jamais vu, le modèle repère les magasins réellement à plus de 10 km avec une AUC >= 0,80,
      et une précision au moins 2 fois meilleure que la règle brute « distance OSM > 10 km » (15 % en Occitanie).

Comparés :
  regle_osm  : la méthode « distance OSM > T » (celle de départ)
  logistique : régression logistique sur les variables ci-dessous
  boosting   : gradient boosting (HistGradientBoosting)
Validation : « territoire inconnu » = on entraîne sur 2 territoires et on teste sur le 3e (x3).

Sorties : results/metrics_model.csv, results/stores_scored.csv (score national par magasin)
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.neighbors import BallTree
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
R = 6371.0
rad = lambda df: np.radians(df[["lat", "lon"]].to_numpy())


def features(s, aid, territoires):
    t_osm = BallTree(rad(aid), metric="haversine")
    d, _ = t_osm.query(rad(s), k=3)
    d = d * R
    f = pd.DataFrame(index=s.index)
    f["d_osm"] = d[:, 0]
    f["d_osm_3e"] = d[:, 2]
    f["n_osm_10"] = t_osm.query_radius(rad(s), r=10 / R, count_only=True)
    f["n_osm_30"] = t_osm.query_radius(rad(s), r=30 / R, count_only=True)
    t_s = BallTree(rad(s), metric="haversine")
    f["n_magasins_10"] = t_s.query_radius(rad(s), r=10 / R, count_only=True) - 1
    f["densite"] = pd.to_numeric(s.dens7, errors="coerce")  # grille de densité INSEE, 1 = très dense, 7 = très peu dense
    com = territoires[territoires.niveau == "COM"].set_index("code")
    dep = territoires[territoires.niveau == "DEP"].set_index("code")
    f["log_pop_commune"] = np.log1p(s.com.map(com["pop"]).fillna(0))
    f["taux_pauvrete"] = s.com.map(com.taux_pauvrete).fillna(s.dep.map(dep.taux_pauvrete))
    f["hyper"] = (s.type == "hypermarche").astype(int)
    return f


def precision_rappel(y, pred):
    tp = (pred & y).sum()
    return tp / max(pred.sum(), 1), tp / max(y.sum(), 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seuils", default="5,10,15")
    a = ap.parse_args()
    s = pd.read_csv(ROOT / "data/stores.csv", dtype={"dep": str, "com": str, "bv": str})
    aid = pd.read_csv(ROOT / "data/aid.csv")
    off = pd.read_csv(ROOT / "data/aid_officiel.csv")
    terr = pd.read_csv(ROOT / "data/territoires.csv", dtype={"code": str})
    deps = json.loads((ROOT / "data/territoires_verite.json").read_text())

    X = features(s, aid, terr)
    s["territoire"] = None
    for k, v in deps.items():
        s.loc[s.dep.isin(v), "territoire"] = k
    lab = s.territoire.notna()
    # vérité : distance au point le plus proche, officiel OU OSM
    allp = pd.concat([off[["lon", "lat"]], aid[["lon", "lat"]]])
    d_true = BallTree(rad(allp), metric="haversine").query(rad(s[lab]))[0][:, 0] * R
    s.loc[lab, "d_vraie"] = d_true

    calib = {}
    rows, scored = [], s[["type", "enseigne", "com", "commune", "dep", "bv", "lon", "lat"]].copy()
    scored["d_osm"] = X.d_osm.round(2)
    cols = list(X.columns)
    for T in [float(x) for x in a.seuils.split(",")]:
        y = (s.loc[lab, "d_vraie"] > T).to_numpy()
        Xl, g = X[lab], s.loc[lab, "territoire"].to_numpy()
        models = {
            "logistique": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000)),
            "boosting": lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                                              class_weight="balanced", random_state=0),
        }
        oof = {m: np.zeros(len(y)) for m in models}
        for test in np.unique(g):
            tr, te = g != test, g == test
            for m, mk in models.items():
                oof[m][te] = mk().fit(Xl[tr][cols], y[tr]).predict_proba(Xl[te][cols])[:, 1]
        oof["regle_osm"] = Xl.d_osm.to_numpy()
        # calibration HORS territoire d'entraînement (modèle non pondéré, comme le modèle final)
        pc = np.zeros(len(y))
        for test in np.unique(g):
            tr, te = g != test, g == test
            pc[te] = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)).fit(Xl[tr][cols], y[tr]).predict_proba(Xl[te][cols])[:, 1]
        calib[f"{int(T)}km"] = {t: {"predit": round(float(pc[g == t].sum()), 1), "reel": int(y[g == t].sum())} for t in np.unique(g)}
        calib[f"{int(T)}km"]["total"] = {"predit": round(float(pc.sum()), 1), "reel": int(y.sum())}
        for m, p in oof.items():
            for terr_test in list(np.unique(g)) + ["tous"]:
                msk = np.ones(len(y), bool) if terr_test == "tous" else g == terr_test
                yy, pp = y[msk], p[msk]
                r = dict(seuil_km=T, modele=m, territoire_test=terr_test, n=int(msk.sum()), n_loin=int(yy.sum()))
                if 0 < yy.sum() < len(yy):
                    r["auc"] = round(roc_auc_score(yy, pp), 3)
                    r["ap"] = round(average_precision_score(yy, pp), 3)
                # précision au même nombre d'alertes que la règle OSM brute, et à rappel 80 %
                n_alerte = int((Xl.d_osm.to_numpy()[msk] > T).sum())
                top = np.argsort(-pp)[:n_alerte]
                pred = np.zeros(len(yy), bool)
                pred[top] = True
                r["n_alertes_regle"] = n_alerte
                r["precision_meme_nb_alertes"], r["rappel_meme_nb_alertes"] = [round(v, 3) for v in precision_rappel(yy, pred)]
                if yy.sum():
                    thr = np.sort(pp[yy])[int(np.floor(0.2 * yy.sum()))]  # garde 80 % des vrais isolés
                    pr = pp >= thr
                    r["alertes_rappel80"] = int(pr.sum())
                    r["precision_rappel80"] = round(precision_rappel(yy, pr)[0], 3)
                rows.append(r)
        # modèle final : entraîné sur les 3 territoires, appliqué à toute la métropole
        # sans pondération des classes : les probabilités restent calibrées (on peut les additionner)
        best = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)).fit(Xl[cols], y)
        scored[f"p_isole_{int(T)}km"] = best.predict_proba(X[cols])[:, 1].round(4)
        if T == 10:
            coef = dict(zip(cols, best[-1].coef_[0].round(3)))
            (ROOT / "results/coefficients_10km.json").write_text(json.dumps(coef, indent=2))
    scored["territoire_verite"] = s.territoire
    scored["d_vraie"] = s.d_vraie.round(2)
    (ROOT / "results/calibration.json").write_text(json.dumps(calib, indent=2, ensure_ascii=False))
    print("calibration hors territoire :", json.dumps(calib["10km"], ensure_ascii=False))
    m = pd.DataFrame(rows)
    m.to_csv(ROOT / "results/metrics_model.csv", index=False)
    scored.to_csv(ROOT / "results/stores_scored.csv", index_label="id")
    pd.set_option("display.width", 200)
    print(m[m.territoire_test == "tous"].to_string(index=False))
    print(m[(m.seuil_km == 10)].to_string(index=False))
