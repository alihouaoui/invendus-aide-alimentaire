"""
Étape 3 : chiffrage des options sur 3 ans, sensibilité, Monte-Carlo, classement des zones.

  A. Ne rien faire
  B. « Carte » : tournées de ramasse vers les 200 magasins les plus isolés (score du modèle)
  C. « Capacité » : renforcer la logistique des associations dans les 30 bassins de vie
     où le plus de tonnes ne sont pas récupérées

Entrées : results/stores_scored.csv, data/territoires.csv, params.json
Sorties : results/costs.csv, results/sensitivity.csv, results/zones.csv, results/summary.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
S = pd.read_csv(ROOT / "results/stores_scored.csv", dtype={"dep": str, "com": str, "bv": str})
TERR = pd.read_csv(ROOT / "data/territoires.csv", dtype={"code": str})
PARAMS = json.loads((ROOT / "params.json").read_text())
CENTRAL = {k: v["central"] for k, v in PARAMS.items() if isinstance(v, dict)}
H = PARAMS["horizon_ans"]


def par_magasin(P):
    T = int(P["seuil_isolement_km"])
    p = S[f"p_isole_{T}km"].to_numpy()
    pot = np.where(S.type == "hypermarche", P["tonnes_donnables_hypermarche_an"], P["tonnes_donnables_supermarche_an"])
    recup = P["taux_recuperation_proche"] * (1 - p) + P["taux_recuperation_isole"] * p
    return p, pot, recup


def gain(pot, p, P, cible):
    """tonnes récupérées en plus par an si le taux devient `cible` (pour les isolés et les proches)."""
    return pot * (p * max(cible - P["taux_recuperation_isole"], 0) + (1 - p) * max(cible - P["taux_recuperation_proche"], 0))


def bassins(P):
    p, pot, recup = par_magasin(P)
    d = S.assign(p=p, pot=pot, perdu=pot * (1 - recup))
    z = d.groupby("bv").agg(magasins=("type", "size"), isoles_attendus=("p", "sum"), tonnes_donnables=("pot", "sum"),
                            tonnes_non_recuperees=("perdu", "sum"), dep=("dep", "first"))
    bv = TERR[TERR.niveau == "BV2022"].set_index("code")
    z["bassin"] = z.index.map(bv.libelle)
    z["population"] = z.index.map(bv["pop"])
    z["taux_pauvrete"] = z.index.map(bv.taux_pauvrete)
    z["personnes_pauvres"] = (z.population * z.taux_pauvrete / 100).round()
    return z.sort_values("tonnes_non_recuperees", ascending=False)


# classement des cibles figé au scénario central (on ne re-choisit pas les cibles à chaque tirage)
_p0, _, _ = par_magasin(CENTRAL)
CIBLES_B = np.argsort(-_p0)[: int(CENTRAL["B_magasins_cibles"])]
# référence (exigence du kickoff) : mêmes options, mais ciblage fait avec la règle OSM brute au lieu du modèle
CIBLES_B_REF = np.argsort(-S.d_osm.to_numpy())[: int(CENTRAL["B_magasins_cibles"])]
TOP_BV = bassins(CENTRAL).index[: int(CENTRAL["C_bassins_cibles"])]
CIBLES_C = np.flatnonzero(S.bv.isin(TOP_BV).to_numpy())
_Pref = dict(CENTRAL)
_d = S.d_osm.to_numpy() > CENTRAL["seuil_isolement_km"]
_pot = np.where(S.type == "hypermarche", CENTRAL["tonnes_donnables_hypermarche_an"], CENTRAL["tonnes_donnables_supermarche_an"])
_perdu_ref = _pot * (1 - (CENTRAL["taux_recuperation_proche"] * (1 - _d) + CENTRAL["taux_recuperation_isole"] * _d))
TOP_BV_REF = S.assign(x=_perdu_ref).groupby("bv").x.sum().sort_values(ascending=False).index[: int(CENTRAL["C_bassins_cibles"])]
CIBLES_C_REF = np.flatnonzero(S.bv.isin(TOP_BV_REF).to_numpy())


def _option_B(P, cibles, p_eval, pot, v):
    g = gain(pot[cibles], p_eval[cibles], P, P["B_taux_recuperation_cible"]).sum()
    nt = int(np.ceil(len(cibles) / P["B_magasins_par_tournee"]))
    c = P["cout_mise_en_place_euros"] + H * (nt * P["B_cout_tournee_euros_an"] + g * P["cout_logistique_euros_par_tonne"])
    return g, c, nt


def options(P):
    p, pot, recup = par_magasin(P)
    v = P["valeur_euros_par_kg"] * 1000  # € par tonne
    perdu = (pot * (1 - recup)).sum()
    out = {"A": dict(option="A. Ne rien faire", tonnes_en_plus_an=0.0, cout_3ans=0.0, valeur_3ans=0.0, net_3ans=0.0,
                     tonnes_non_recuperees_an=perdu, valeur_non_recuperee_3ans=perdu * v * H)}
    gB = gain(pot[CIBLES_B], p[CIBLES_B], P, P["B_taux_recuperation_cible"]).sum()
    n_tournees = int(np.ceil(len(CIBLES_B) / P["B_magasins_par_tournee"]))
    cB = P["cout_mise_en_place_euros"] + H * (n_tournees * P["B_cout_tournee_euros_an"] + gB * P["cout_logistique_euros_par_tonne"])
    out["B"] = dict(option="B. Tournées vers les magasins isolés", tonnes_en_plus_an=gB, cout_3ans=cB, valeur_3ans=gB * v * H,
                    net_3ans=gB * v * H - cB, isoles_vises=float(p[CIBLES_B].sum()), tournees=n_tournees)
    gC = gain(pot[CIBLES_C], p[CIBLES_C], P, P["C_taux_recuperation_cible"]).sum()
    cC = P["cout_mise_en_place_euros"] + H * (len(TOP_BV) * P["C_cout_bassin_euros_an"] + len(CIBLES_C) * P["C_cout_magasin_euros_an"] + gC * P["cout_logistique_euros_par_tonne"])
    out["C"] = dict(option="C. Capacité dans les 30 bassins prioritaires", tonnes_en_plus_an=gC, cout_3ans=cC,
                    valeur_3ans=gC * v * H, net_3ans=gC * v * H - cC, magasins_couverts=len(CIBLES_C))
    # --- variantes « référence » : ciblage par la règle OSM brute
    gR, cR, ntR = _option_B(P, CIBLES_B_REF, p, pot, v)
    out["B_ref"] = dict(option="B (référence). Tournées ciblées avec la règle OSM", tonnes_en_plus_an=gR, cout_3ans=cR, valeur_3ans=gR * v * H,
                        net_3ans=gR * v * H - cR, isoles_vises=float(p[CIBLES_B_REF].sum()), tournees=ntR)
    gP, cP, _ = _option_B(P, CIBLES_B_REF, np.ones_like(p), pot, v)  # ce que la règle OSM « promet » (elle croit les 200 isolés)
    out["B_ref"]["net_promis_3ans"] = gP * v * H - cP
    gCr = gain(pot[CIBLES_C_REF], p[CIBLES_C_REF], P, P["C_taux_recuperation_cible"]).sum()
    cCr = P["cout_mise_en_place_euros"] + H * (len(TOP_BV_REF) * P["C_cout_bassin_euros_an"] + len(CIBLES_C_REF) * P["C_cout_magasin_euros_an"]
                                               + gCr * P["cout_logistique_euros_par_tonne"])
    out["C_ref"] = dict(option="C (référence). Bassins choisis avec la règle OSM", tonnes_en_plus_an=gCr, cout_3ans=cCr, valeur_3ans=gCr * v * H,
                        net_3ans=gCr * v * H - cCr, magasins_couverts=len(CIBLES_C_REF))
    for o in out.values():
        o["repas_en_plus_an"] = o["tonnes_en_plus_an"] * 1000 * P["repas_par_kg"]
        o["euros_par_repas"] = o["cout_3ans"] / max(o["repas_en_plus_an"] * H, 1)
    return out


def sensitivity():
    base = options(CENTRAL)
    rows = []
    for k, v in PARAMS.items():
        if not isinstance(v, dict) or v["bas"] == v["haut"]:
            continue
        for side in ("bas", "haut"):
            P = dict(CENTRAL, **{k: v[side]})
            o = options(P)
            rows.append(dict(parametre=k, cote=side, valeur=v[side], net_B=o["B"]["net_3ans"] - base["B"]["net_3ans"],
                             net_C=o["C"]["net_3ans"] - base["C"]["net_3ans"]))
    return pd.DataFrame(rows)


def monte_carlo(n=5000, seed=0):
    rng = np.random.default_rng(seed)
    res = []
    for _ in range(n):
        P = dict(CENTRAL)
        for k, v in PARAMS.items():
            if isinstance(v, dict) and v["bas"] != v["haut"] and k != "seuil_isolement_km":
                P[k] = rng.triangular(v["bas"], v["central"], v["haut"])
        o = options(P)
        res.append((o["B"]["net_3ans"], o["C"]["net_3ans"], o["B_ref"]["net_3ans"], o["C_ref"]["net_3ans"]))
    r = np.array(res)
    q = lambda x: [round(float(np.percentile(x, a))) for a in (5, 50, 95)]
    return {"B_net_p5_p50_p95": q(r[:, 0]), "C_net_p5_p50_p95": q(r[:, 1]),
            "P(B>0)": round(float((r[:, 0] > 0).mean()), 3), "P(C>0)": round(float((r[:, 1] > 0).mean()), 3),
            "P(C>B)": round(float((r[:, 1] > r[:, 0]).mean()), 3),
            "Bref_net_p5_p50_p95": q(r[:, 2]), "P(Bref>0)": round(float((r[:, 2] > 0).mean()), 3),
            "Cref_net_p5_p50_p95": q(r[:, 3]), "P(Cref>0)": round(float((r[:, 3] > 0).mean()), 3)}


def seuil_rentabilite(opt):
    """valeur € par kg à partir de laquelle l'option devient rentable."""
    lo, hi = 0.0, 50.0
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (lo, m) if options(dict(CENTRAL, valeur_euros_par_kg=m))[opt]["net_3ans"] > 0 else (m, hi)
    return round(hi, 2)


if __name__ == "__main__":
    o = options(CENTRAL)
    c = pd.DataFrame(o.values())
    c.to_csv(ROOT / "results/costs.csv", index=False)
    sens = sensitivity()
    sens.to_csv(ROOT / "results/sensitivity.csv", index=False)
    z = bassins(CENTRAL)
    z.head(100).round(1).to_csv(ROOT / "results/zones.csv", index_label="code_bv")
    seuils = {}
    for T in (5, 10, 15):
        P = dict(CENTRAL, seuil_isolement_km=T)
        seuils[f"{T}km"] = {"isoles_attendus_modele": round(float(S[f"p_isole_{T}km"].sum())),
                            "isoles_selon_osm_brut": int((S.d_osm > T).sum()),
                            "net_B": round(options(P)["B"]["net_3ans"]), "net_C": round(options(P)["C"]["net_3ans"])}
    summary = {
        "magasins": len(S), "options": {k: {kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in o.items()},
        "monte_carlo": monte_carlo(), "seuil_rentabilite_euros_par_kg": {"B": seuil_rentabilite("B"), "C": seuil_rentabilite("C")},
        "par_seuil": seuils,
        "part_tonnes_perdues_chez_isoles": round(float((par_magasin(CENTRAL)[1] * par_magasin(CENTRAL)[0] * (1 - CENTRAL["taux_recuperation_isole"])).sum()
                                                 / c.loc[0, "tonnes_non_recuperees_an"]), 3),
    }
    (ROOT / "results/summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    pd.set_option("display.width", 220)
    print(c.round(0).to_string(index=False))
    print(json.dumps({k: summary[k] for k in ("monte_carlo", "seuil_rentabilite_euros_par_kg", "par_seuil", "part_tonnes_perdues_chez_isoles")}, indent=1, ensure_ascii=False))
    print(z.head(12)[["bassin", "dep", "magasins", "isoles_attendus", "tonnes_non_recuperees", "taux_pauvrete", "personnes_pauvres"]].round(1).to_string())
    print(sens.assign(amp=lambda d: d.net_C.abs()).sort_values("amp", ascending=False).head(8).round(0).to_string(index=False))
