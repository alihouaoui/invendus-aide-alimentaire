"""
Étape 6 : figures et tableaux du rapport LaTeX.
Sorties : rapport/figures/*.pdf, rapport/tables/*.tex, rapport/chiffres.tex (macros \\newcommand)
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import costs

ROOT = Path(__file__).resolve().parents[1]
FIG, TAB = ROOT / "rapport/figures", ROOT / "rapport/tables"
FIG.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

# palette : 2 séries catégorielles + rampe séquentielle bleue ; encre neutre pour le texte
C_OSM, C_VRAI, INK, MUTED, GRID = "#c9822b", "#2a5bd7", "#1c1c1e", "#6b6b70", "#e8e6e0"
GOOD, BAD = "#1f7a4d", "#b3261e"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": .6, "axes.axisbelow": True})
fr = lambda x, d=0: f"{x:,.{d}f}".replace(",", " ").replace(".", ",")

S = pd.read_csv(ROOT / "results/stores_scored.csv", dtype={"dep": str, "bv": str})
aid = pd.read_csv(ROOT / "data/aid.csv")
off = pd.read_csv(ROOT / "data/aid_officiel.csv")
M = pd.read_csv(ROOT / "results/metrics_model.csv")
summ = json.loads((ROOT / "results/summary.json").read_text())
audit = json.loads((ROOT / "results/audit.json").read_text())
sens = pd.read_csv(ROOT / "results/sensitivity.csv")
coef = json.loads((ROOT / "results/coefficients_10km.json").read_text())
cal = json.loads((ROOT / "results/calibration.json").read_text())
lab = S.territoire_verite.notna()


def save(fig, name):
    fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(FIG / f"{name}.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


# 1. OSM brut vs réalité, territoires de vérité
ver = [(T, int((S.loc[lab, "d_osm"] > T).sum()), int((S.loc[lab, "d_vraie"] > T).sum())) for T in (5, 10, 15)]
fig, ax = plt.subplots(figsize=(6.2, 2.8))
x = np.arange(3)
for j, (k, c, l) in enumerate([(1, C_OSM, "selon OSM seul"), (2, C_VRAI, "en réalité (annuaires officiels + OSM)")]):
    vals = [v[k] for v in ver]
    b = ax.bar(x + (j - .5) * .36, vals, .34, color=c, label=l, edgecolor="white", linewidth=1.5)
    for xi, v in zip(x + (j - .5) * .36, vals):
        ax.text(xi, v + 12, fr(v), ha="center", va="bottom", fontsize=8, color=INK)
ax.set_xticks(x, [f"plus de {v[0]} km" for v in ver])
ax.set_ylabel(f"magasins (sur {fr(lab.sum())})")
ax.legend(frameon=False, loc="upper right")
ax.grid(axis="x", visible=False)
save(fig, "osm_vs_verite")

# 2. Comparaison des méthodes par territoire test (10 km)
m10 = M[(M.seuil_km == 10) & (M.territoire_test != "tous")]
fig, axs = plt.subplots(1, 2, figsize=(6.6, 2.6))
noms = {"regle_osm": "Règle OSM", "logistique": "Logistique", "boosting": "Boosting"}
terrs = ["occitanie", "isere", "finistere"]
cols = {"regle_osm": C_OSM, "logistique": C_VRAI, "boosting": "#8fa9e8"}
for ax, met, titre in [(axs[0], "auc", "AUC (territoire jamais vu)"), (axs[1], "precision_rappel80", "Précision à 80 % de rappel")]:
    for j, mo in enumerate(noms):
        v = [m10[(m10.modele == mo) & (m10.territoire_test == t)][met].iloc[0] for t in terrs]
        ax.bar(np.arange(3) + (j - 1) * .26, v, .24, color=cols[mo], label=noms[mo], edgecolor="white", linewidth=1)
    ax.set_xticks(range(3), ["Occitanie", "Isère", "Finistère"])
    ax.set_title(titre, fontsize=9, color=INK, loc="left")
    ax.grid(axis="x", visible=False)
axs[0].set_ylim(.5, 1)
axs[0].axhline(.8, color=MUTED, lw=.8, ls="--")
axs[0].text(-.45, .81, "seuil visé 0,80", fontsize=7, color=MUTED, ha="left", va="bottom")
axs[1].legend(frameon=False, fontsize=7.5, loc="upper left")
save(fig, "modeles_territoires")

# 3. Carte statique : probabilité d'isolement (PDF) + points d'aide
fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.9))
ramp = matplotlib.colors.LinearSegmentedColormap.from_list("b", ["#dfe8fb", "#7fa0e6", "#2a54b6", "#0f2a6b"])
ax = axs[0]
o = S.sort_values("p_isole_10km")
sc = ax.scatter(o.lon, o.lat, c=o.p_isole_10km, cmap=ramp, s=2.2, vmin=0, vmax=1, linewidths=0)
ax.set_title("Probabilité d'être à plus de 10 km\nd'un point d'aide (modèle)", fontsize=8.5, loc="left", color=INK)
cb = fig.colorbar(sc, ax=ax, fraction=.035, pad=.01)
cb.outline.set_visible(False)
cb.ax.tick_params(labelsize=7)
ax2 = axs[1]
ax2.scatter(S.lon, S.lat, s=1.2, color="#d0d4dc", linewidths=0, label="grandes surfaces")
ax2.scatter(aid.lon, aid.lat, s=3, color=C_OSM, linewidths=0, label=f"aide OSM ({fr(len(aid))})")
ax2.scatter(off.lon, off.lat, s=3, color="#1f9d6b", linewidths=0, label=f"aide officielle ({fr(len(off))})")
ax2.set_title("Lieux d'aide connus :\nOSM et annuaires officiels", fontsize=8.5, loc="left", color=INK)
ax2.legend(frameon=False, fontsize=7, loc="upper left", bbox_to_anchor=(0, 0.02), markerscale=4)
for a in axs:
    a.set_aspect(1 / np.cos(np.radians(46.5)))
    a.axis("off")
save(fig, "carte_france")

# 4. Occitanie : ce que dit OSM et ce qui est vrai
occ = S[S.territoire_verite == "occitanie"]
fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.2), sharey=True)
for ax, col, titre in [(axs[0], "d_osm", "Isolés > 10 km selon OSM seul"), (axs[1], "d_vraie", "Isolés > 10 km en réalité")]:
    iso = occ[col] > 10
    ax.scatter(occ.lon[~iso], occ.lat[~iso], s=3, color="#c9cdd6", linewidths=0)
    ax.scatter(occ.lon[iso], occ.lat[iso], s=9, color=BAD, linewidths=0)
    ax.set_title(f"{titre} : {fr(iso.sum())} magasins", fontsize=8.5, loc="left", color=INK)
    ax.set_aspect(1 / np.cos(np.radians(43.6)))
    ax.axis("off")
save(fig, "occitanie_osm_vs_vrai")
# version grand public, sans jargon
fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.2), sharey=True)
for ax, col, titre in [(axs[0], "d_osm", "Loin de tout (+ de 10 km)\nselon une carte en ligne"), (axs[1], "d_vraie", "Loin de tout (+ de 10 km)\nselon la liste officielle")]:
    iso = occ[col] > 10
    ax.scatter(occ.lon[~iso], occ.lat[~iso], s=3, color="#c9cdd6", linewidths=0)
    ax.scatter(occ.lon[iso], occ.lat[iso], s=9, color=BAD, linewidths=0)
    ax.set_title(f"{titre} : {fr(iso.sum())} magasins", fontsize=8.5, loc="left", color=INK)
    ax.set_aspect(1 / np.cos(np.radians(43.6)))
    ax.axis("off")
save(fig, "occitanie_public")

# 5. Options : gain net central + intervalle Monte-Carlo
mc = summ["monte_carlo"]
fig, ax = plt.subplots(figsize=(6.2, 2.2))
rows = [("A. Ne rien faire", 0, (0, 0, 0)), ("B. Tournées vers les isolés", summ["options"]["B"]["net_3ans"], mc["B_net_p5_p50_p95"]),
        ("C. Capacité, 30 bassins", summ["options"]["C"]["net_3ans"], mc["C_net_p5_p50_p95"])]
for i, (l, v, q) in enumerate(rows[::-1]):
    ax.barh(i, v / 1e6, color=GOOD if v > 0 else BAD if v < 0 else MUTED, height=.5)
    if q[0] != q[2]:
        ax.plot([q[0] / 1e6, q[2] / 1e6], [i, i], color=INK, lw=1)
        ax.plot([q[0] / 1e6] * 2, [i - .12, i + .12], color=INK, lw=1)
        ax.plot([q[2] / 1e6] * 2, [i - .12, i + .12], color=INK, lw=1)
    ax.text(max(v / 1e6, q[2] / 1e6) + 2, i, f"{'+' if v > 0 else ''}{fr(v / 1e6, 1)} M€", va="center", fontsize=8, color=INK)
ax.set_yticks(range(3), [r[0] for r in rows[::-1]])
ax.axvline(0, color=MUTED, lw=.8)
ax.set_xlabel("gain net sur 3 ans (M€) — barre : scénario central ; trait : 5 %–95 % des scénarios")
ax.grid(axis="y", visible=False)
save(fig, "options")

# 6. Sensibilité (tornado) sur l'option C
lib = {"C_taux_recuperation_cible": "Taux visé (C)", "valeur_euros_par_kg": "Valeur d'un kg", "taux_recuperation_proche": "Taux récupéré aujourd'hui",
       "tonnes_donnables_supermarche_an": "Invendus / supermarché", "C_cout_magasin_euros_an": "Coût par magasin (C)",
       "tonnes_donnables_hypermarche_an": "Invendus / hypermarché", "cout_logistique_euros_par_tonne": "Coût logistique / t",
       "C_cout_bassin_euros_an": "Coût par bassin (C)", "seuil_isolement_km": "Seuil d'isolement", "taux_recuperation_isole": "Taux récupéré si isolé",
       "cout_mise_en_place_euros": "Mise en place"}
t = sens[sens.parametre.isin(lib)].pivot(index="parametre", columns="cote", values="net_C")
t["amp"] = (t.haut - t.bas).abs()
t = t.sort_values("amp").tail(8)
base = summ["options"]["C"]["net_3ans"] / 1e6
fig, ax = plt.subplots(figsize=(6.2, 2.8))
for i, (p, r) in enumerate(t.iterrows()):
    for side, c in (("bas", "#8fa9e8"), ("haut", C_VRAI)):
        ax.barh(i, r[side] / 1e6, left=base, color=c, height=.55, label={"bas": "valeur basse", "haut": "valeur haute"}[side] if i == 0 else None)
ax.set_yticks(range(len(t)), [lib[p] for p in t.index])
ax.axvline(base, color=INK, lw=.8)
ax.axvline(0, color=BAD, lw=.8, ls="--")
ax.set_xlabel("gain net de l'option C sur 3 ans (M€) ; trait plein = scénario central, pointillé = 0")
ax.legend(frameon=False, fontsize=7.5, loc="lower right")
ax.grid(axis="y", visible=False)
save(fig, "sensibilite_C")

# ------------------------------------------------------------------ tableaux LaTeX
def tex_table(df, path, colfmt, header):
    lines = [r"\begin{tabular}{" + colfmt + "}", r"\toprule", " & ".join(header) + r" \\", r"\midrule"]
    lines += [" & ".join(str(v) for v in row) + r" \\" for row in df.values.tolist()]
    lines += [r"\bottomrule", r"\end{tabular}"]
    (TAB / path).write_text("\n".join(lines))

mt = M[(M.seuil_km == 10)].copy()
mt["methode"] = mt.modele.map({"regle_osm": "Règle OSM brute", "logistique": "Régression logistique", "boosting": "Gradient boosting"})
mt["terr"] = mt.territoire_test.map({"occitanie": "Occitanie", "isere": "Isère", "finistere": "Finistère", "tous": r"\textbf{Ensemble}"})
mt = mt.sort_values(["territoire_test", "modele"])
tex_table(pd.DataFrame({"t": mt.terr, "m": mt.methode, "n": mt.n.map(fr), "y": mt.n_loin, "auc": mt.auc.map(lambda v: fr(v, 2)),
                        "a": mt.alertes_rappel80.map(lambda v: fr(v)), "p": mt.precision_rappel80.map(lambda v: fr(100 * v) + r"\,\%")}),
          "metriques.tex", "llrrrrr", ["Territoire test", "Méthode", "Magasins", "Isolés", "AUC", "Signalés", r"Précision"])

z = pd.read_csv(ROOT / "results/zones.csv", dtype={"code_bv": str}).head(15)
tex_table(pd.DataFrame({"b": z.bassin, "d": z.code_bv.str[:2], "m": z.magasins.map(fr), "t": z.tonnes_non_recuperees.map(fr),
                        "p": z.taux_pauvrete.map(lambda v: fr(v, 1) + r"\,\%" if pd.notna(v) else "--")}),
          "zones.tex", "llrrr", ["Bassin de vie", "Dép.", "Magasins", "t/an non récupérées", "Pauvreté"])

iso = S.sort_values("p_isole_10km", ascending=False).head(12)
tex_table(pd.DataFrame({"c": iso.commune.str.title(), "d": iso.dep, "t": iso.type.map({"supermarche": "super", "hypermarche": "hyper"}),
                        "o": iso.d_osm.map(lambda v: fr(v, 1)), "p": iso.p_isole_10km.map(lambda v: fr(100 * v) + r"\,\%")}),
          "isoles.tex", "llrrr", ["Commune", "Dép.", "Type", "Distance OSM (km)", "Proba isolé"])

P = json.loads((ROOT / "params.json").read_text())
esc = lambda s: s.replace("%", r"\%").replace("&", r"\&").replace("_", r"\_").replace("€", r"\euro{}").replace("≈", r"$\approx$").replace("²", r"\textsuperscript{2}").replace(">", r"$>$")
nd = lambda x: 0 if float(x).is_integer() else 2 if abs(x) < 1 else 1
rows = [(r"\texttt{" + esc(k).replace(r"\_", r"\_\allowbreak{}") + "}", fr(v["central"], nd(v["central"])), fr(v["bas"], nd(v["bas"])),
         fr(v["haut"], nd(v["haut"])), esc(v["source"])) for k, v in P.items() if isinstance(v, dict)]
lines = [r"\begin{longtable}{p{4.2cm}rrrp{6.3cm}}", r"\toprule", r"Paramètre & Central & Bas & Haut & Source \\", r"\midrule", r"\endhead"]
lines += [" & ".join(r) + r" \\" for r in rows] + [r"\bottomrule", r"\end{longtable}"]
(TAB / "params.tex").write_text("\n".join(lines))

ct = pd.DataFrame(summ["options"]).T
KS = ["A", "B", "B_ref", "C", "C_ref"]
LAB = {"A": "A. Ne rien faire", "B": "B. Tournées, ciblage par le modèle", "B_ref": r"\quad B avec la référence (règle OSM)",
       "C": "C. Capacité, bassins par le modèle", "C_ref": r"\quad C avec la référence (règle OSM)"}
PK = {"A": "--", "B": mc["P(B>0)"], "B_ref": mc["P(Bref>0)"], "C": mc["P(C>0)"], "C_ref": mc["P(Cref>0)"]}
tex_table(pd.DataFrame({"o": [LAB[k] for k in KS],
                        "t": [fr(ct.loc[k, "tonnes_en_plus_an"]) for k in KS], "c": [fr(ct.loc[k, "cout_3ans"] / 1e6, 1) for k in KS],
                        "v": [fr(ct.loc[k, "valeur_3ans"] / 1e6, 1) for k in KS],
                        "n": [("+" if ct.loc[k, "net_3ans"] > 0 else "") + fr(ct.loc[k, "net_3ans"] / 1e6, 1) for k in KS],
                        "p": [PK[k] if PK[k] == "--" else fr(100 * PK[k]) + r"\,\%" for k in KS]}),
          "options.tex", "lrrrrr", ["Option", "t/an en plus", r"Coût (M\euro{})", r"Valeur (M\euro{})", r"Net (M\euro{})", "P(rentable)"])

# ------------------------------------------------------------------ chiffres (macros)
v10 = [v for v in ver if v[0] == 10][0]
L10 = M[(M.seuil_km == 10) & (M.territoire_test == "tous")].set_index("modele")
ch = {
    "nMagasins": fr(len(S)), "nSuper": fr(audit["par_type"]["supermarche"]), "nHyper": fr(audit["par_type"]["hypermarche"]),
    "nBPE": fr(audit["magasins_B104_B105"]), "nOSMbrut": fr(audit["osm_elements"]), "nOSM": fr(audit["osm_retenus"]),
    "nOSMrues": fr(audit["osm_rejets"]["nom_de_lieu_ou_rue"]), "nOSMhors": fr(audit["osm_rejets"]["emmaus_ou_hors_aide_alim"]),
    "nOSMcr": fr(audit["osm_rejets"]["croix_rouge_ou_sc_non_social"]),
    "nOffOcc": fr(audit["points_officiels"]["occitanie"]), "nOffIsere": fr(audit["points_officiels"]["isere"]),
    "nOffFin": fr(audit["points_officiels"]["finistere"]), "nVerite": fr(lab.sum()),
    "osmDixVerite": fr(v10[1]), "vraiDixVerite": fr(v10[2]), "facteurOSM": fr(v10[1] / v10[2]),
    "pctOSMDix": fr(100 * v10[1] / lab.sum()), "pctVraiDix": fr(100 * v10[2] / lab.sum(), 1),
    "isolesNat": fr(summ["par_seuil"]["10km"]["isoles_attendus_modele"]), "isolesOSMNat": fr(summ["par_seuil"]["10km"]["isoles_selon_osm_brut"]),
    "isolesNatQuinze": fr(summ["par_seuil"]["15km"]["isoles_attendus_modele"]), "isolesOSMNatQuinze": fr(summ["par_seuil"]["15km"]["isoles_selon_osm_brut"]),
    "pctPerduProche": fr(100 * (1 - summ["part_tonnes_perdues_chez_isoles"])),
    "aucLog": fr(L10.loc["logistique", "auc"], 2), "aucOSM": fr(L10.loc["regle_osm", "auc"], 2), "aucBoost": fr(L10.loc["boosting", "auc"], 2),
    "precLog": fr(100 * L10.loc["logistique", "precision_rappel80"]), "precOSM": fr(100 * L10.loc["regle_osm", "precision_rappel80"]),
    "ratioPrec": fr(L10.loc["logistique", "precision_rappel80"] / L10.loc["regle_osm", "precision_rappel80"], 1),
    "netB": fr(summ["options"]["B"]["net_3ans"] / 1e6, 1), "netC": fr(summ["options"]["C"]["net_3ans"] / 1e6, 1),
    "pB": fr(100 * mc["P(B>0)"]), "pC": fr(100 * mc["P(C>0)"]), "pCB": fr(100 * mc["P(C>B)"]),
    "seuilB": fr(summ["seuil_rentabilite_euros_par_kg"]["B"], 2), "seuilC": fr(summ["seuil_rentabilite_euros_par_kg"]["C"], 2),
    "tPerdues": fr(summ["options"]["A"]["tonnes_non_recuperees_an"]), "valPerdue": fr(summ["options"]["A"]["valeur_non_recuperee_3ans"] / 1e6),
    "tB": fr(summ["options"]["B"]["tonnes_en_plus_an"]), "tC": fr(summ["options"]["C"]["tonnes_en_plus_an"]),
    "coutB": fr(summ["options"]["B"]["cout_3ans"] / 1e6, 1), "coutC": fr(summ["options"]["C"]["cout_3ans"] / 1e6, 1),
    "magC": fr(summ["options"]["C"]["magasins_couverts"]), "repasC": fr(summ["options"]["C"]["repas_en_plus_an"] / 1e6, 1),
    "mcClo": fr(mc["C_net_p5_p50_p95"][0] / 1e6, 1), "mcChi": fr(mc["C_net_p5_p50_p95"][2] / 1e6, 1),
    "mcBlo": fr(mc["B_net_p5_p50_p95"][0] / 1e6, 1), "mcBhi": fr(mc["B_net_p5_p50_p95"][2] / 1e6, 1),
    "communesPauv": fr(audit["communes_avec_taux_pauvrete"]), "communes": fr(audit["communes"]),
    "netBref": fr(summ["options"]["B_ref"]["net_3ans"] / 1e6, 1), "netBrefPromis": ("+" if summ["options"]["B_ref"]["net_promis_3ans"] > 0 else "") + fr(summ["options"]["B_ref"]["net_promis_3ans"] / 1e6, 2),
    "isoB": fr(summ["options"]["B"]["isoles_vises"]), "isoBref": fr(summ["options"]["B_ref"]["isoles_vises"]), "pBref": fr(100 * mc["P(Bref>0)"]),
    "netCref": fr(summ["options"]["C_ref"]["net_3ans"] / 1e6, 1),
    "calPred": fr(cal["10km"]["total"]["predit"]), "calReel": fr(cal["10km"]["total"]["reel"]),
    "calPredOcc": fr(cal["10km"]["occitanie"]["predit"]), "calReelOcc": fr(cal["10km"]["occitanie"]["reel"]),
    "isolesNatCorr": fr(round(summ["par_seuil"]["10km"]["isoles_attendus_modele"] * cal["10km"]["total"]["reel"] / cal["10km"]["total"]["predit"], -1)),
}
(ROOT / "rapport/chiffres.tex").write_text("\n".join(rf"\newcommand{{\{k}}}{{{v}}}" for k, v in ch.items()))
NOMS = {"n_magasins_10": "Grandes surfaces à moins de 10 km", "n_osm_10": "Lieux d'aide OSM à moins de 10 km",
        "log_pop_commune": "Population de la commune (log)", "d_osm_3e": "Distance au 3e lieu OSM", "d_osm": "Distance au lieu OSM le plus proche",
        "hyper": "Hypermarché (et non supermarché)", "densite": "Grille de densité (7 = très peu dense)", "taux_pauvrete": "Taux de pauvreté",
        "n_osm_30": "Lieux d'aide OSM à moins de 30 km"}
tex_table(pd.DataFrame([(NOMS.get(k, esc(k)), fr(v, 2)) for k, v in sorted(coef.items(), key=lambda kv: -abs(kv[1]))]),
          "coefficients.tex", "lr", ["Variable (standardisée)", "Coefficient"])
print(json.dumps(ch, indent=0, ensure_ascii=False))
