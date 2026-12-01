"""
Étape 7 : rapport des bénéfices (rapport/benefices.tex).
Tous les chiffres viennent de costs.py (mêmes formules, mêmes hypothèses de params.json).
Sorties : rapport/figures/benef_*.pdf|png, rapport/tables/benef_*.tex, rapport/chiffres_benef.tex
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
P0, H = costs.CENTRAL, costs.H
S = costs.S
fr = lambda x, d=0: f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
INK, MUTED, GRID, GOOD, BAD, C_B, C_C = "#1c1c1e", "#6b6b70", "#e8e6e0", "#1f7a4d", "#b3261e", "#c9822b", "#2a5bd7"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "axes.axisbelow": True})


def save(fig, name):
    fig.savefig(FIG / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(FIG / f"{name}.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def sous_ensemble(idx, P, n_bassins, opt, cible):
    """Gain annuel, coût annuel et mise en place pour un sous-ensemble de magasins (même formule que costs.options)."""
    p, pot, _ = costs.par_magasin(P)
    g = costs.gain(pot[idx], p[idx], P, P[cible]).sum()
    if opt == "B":
        yr = np.ceil(len(idx) / P["B_magasins_par_tournee"]) * P["B_cout_tournee_euros_an"] + g * P["cout_logistique_euros_par_tonne"]
        su = P["cout_mise_en_place_euros"] * len(idx) / len(costs.CIBLES_B)
    else:
        yr = n_bassins * P["C_cout_bassin_euros_an"] + len(idx) * P["C_cout_magasin_euros_an"] + g * P["cout_logistique_euros_par_tonne"]
        su = P["cout_mise_en_place_euros"] * len(idx) / len(costs.CIBLES_C)
    return g, yr, su


O = costs.options(P0)
v = P0["valeur_euros_par_kg"] * 1000
rpk = P0["repas_par_kg"]
ind = {}
for k in "BC":
    o = O[k]
    ind[k] = dict(t=o["tonnes_en_plus_an"], repas=o["repas_en_plus_an"], cout=o["cout_3ans"], valeur=o["valeur_3ans"], net=o["net_3ans"],
                  roi=o["net_3ans"] / o["cout_3ans"], eur_repas=o["cout_3ans"] / (o["repas_en_plus_an"] * H),
                  eur_t=o["cout_3ans"] / (o["tonnes_en_plus_an"] * H), val_par_euro=o["valeur_3ans"] / o["cout_3ans"])

# ------------------------------------------------------------------ Monte-Carlo (tirages complets)
rng = np.random.default_rng(0)
mc = []
for _ in range(5000):
    P = dict(P0)
    for kk, vv in costs.PARAMS.items():
        if isinstance(vv, dict) and vv["bas"] != vv["haut"] and kk != "seuil_isolement_km":
            P[kk] = rng.triangular(vv["bas"], vv["central"], vv["haut"])
    oo = costs.options(P)
    mc.append((oo["B"]["net_3ans"], oo["C"]["net_3ans"], oo["C"]["tonnes_en_plus_an"]))
mc = np.array(mc)

# ------------------------------------------------------------------ par département (option C)
deps = []
for dep, grp in S.groupby("dep"):
    idx = np.intersect1d(grp.index.to_numpy(), costs.CIBLES_C)
    if not len(idx):
        continue
    nb = S.loc[idx, "bv"].nunique()
    g, yr, su = sous_ensemble(idx, P0, nb, "C", "C_taux_recuperation_cible")
    deps.append(dict(dep=dep, magasins=len(idx), t=g, repas=g * 1000 * rpk, net=H * (g * v - yr) - su))
D = pd.DataFrame(deps).sort_values("net", ascending=False)
noms = {f["properties"]["code"]: f["properties"]["nom"] for f in json.loads((ROOT / "data/raw/departements.geojson").read_text())["features"]}
D["nom"] = D.dep.map(noms)

# ------------------------------------------------------------------ pilote : 3 bassins, 6 mois
PILOTE = {"59350": "Lille", "76540": "Rouen", "62498": "Lens"}
pil = []
for code, nom in PILOTE.items():
    idx = np.intersect1d(np.flatnonzero(S.bv.to_numpy() == code), costs.CIBLES_C)
    g, yr, su = sous_ensemble(idx, P0, 1, "C", "C_taux_recuperation_cible")
    pil.append(dict(bassin=nom, magasins=len(idx), t6=g / 2, repas6=g * 1000 * rpk / 2, cout6=yr / 2 + su, net6=(g * v - yr) / 2 - su))
PL = pd.DataFrame(pil)
zz = costs.bassins(P0)

# ------------------------------------------------------------------ figures
# 1. ce que rapporte chaque euro
fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.4))
for ax, key, titre, fmtv in [(axs[0], "t", "Tonnes récupérées en plus / an", lambda x: fr(x)),
                             (axs[1], "eur_repas", "Coût d'un repas récupéré (€)", lambda x: fr(x, 2)),
                             (axs[2], "net", "Gain net sur 3 ans (M€)", lambda x: ("+" if x > 0 else "") + fr(x, 1))]:
    vals = [ind["B"][key], ind["C"][key]]
    if key == "net":
        vals = [x / 1e6 for x in vals]
    cols = [C_B, C_C] if key != "net" else [GOOD if x > 0 else BAD for x in vals]
    ax.bar(["B. Camions", "C. Capacité"], vals, color=cols, width=.55, edgecolor="white")
    for i, x in enumerate(vals):
        ax.text(i, x + (max(map(abs, vals)) * .03 if x >= 0 else -max(map(abs, vals)) * .03), fmtv(x), ha="center", va="bottom" if x >= 0 else "top", fontsize=8.5, color=INK)
    ax.set_title(titre, fontsize=8.5, loc="left", color=INK)
    ax.axhline(0, color=MUTED, lw=.8)
    ax.grid(axis="x", visible=False)
    ax.margins(y=.18)
fig.tight_layout()
save(fig, "benef_comparaison")

# 2. gain cumulé mois par mois
m = np.arange(0, 37)
fig, ax = plt.subplots(figsize=(6.4, 2.6))
for k, c, lab in (("B", C_B, "B. Camions vers les isolés"), ("C", C_C, "C. Capacité, 30 bassins")):
    o = O[k]
    yr = (o["cout_3ans"] - P0["cout_mise_en_place_euros"]) / H
    cum = (m / 12) * (o["tonnes_en_plus_an"] * v - yr) - P0["cout_mise_en_place_euros"]
    ax.plot(m, cum / 1e6, color=c, lw=2, label=lab)
    ax.text(36.4, cum[-1] / 1e6, ("+" if cum[-1] > 0 else "") + fr(cum[-1] / 1e6, 1) + " M€", va="center", fontsize=8, color=c)
ax.axhline(0, color=MUTED, lw=.8)
ax.set_xlabel("mois après le lancement")
ax.set_ylabel("gain net cumulé (M€)")
ax.set_xlim(0, 42)
ax.legend(frameon=False, loc="upper left")
save(fig, "benef_cumul")

# 3. distribution Monte-Carlo du gain net de C
fig, ax = plt.subplots(figsize=(6.4, 2.5))
ax.hist(mc[:, 1] / 1e6, bins=60, color=C_C, alpha=.85, edgecolor="white", linewidth=.4)
ax.axvline(0, color=BAD, lw=1, ls="--")
ax.axvline(np.median(mc[:, 1]) / 1e6, color=INK, lw=1)
ax.text(np.median(mc[:, 1]) / 1e6, ax.get_ylim()[1] * .92, f"  médiane {fr(np.median(mc[:, 1]) / 1e6, 1)} M€", fontsize=8, color=INK)
ax.set_xlabel("gain net de l'option C sur 3 ans (M€), 5 000 scénarios")
ax.set_ylabel("scénarios")
ax.grid(axis="x", visible=False)
save(fig, "benef_mc")

# 4. départements qui gagnent le plus avec C
t10 = D.head(10).iloc[::-1]
fig, ax = plt.subplots(figsize=(6.4, 2.9))
ax.barh(t10.nom, t10.net / 1e6, color=GOOD, height=.6)
for i, (n, t) in enumerate(zip(t10.net, t10.t)):
    ax.text(n / 1e6 + .05, i, f"+{fr(n / 1e6, 1)} M€ · {fr(t)} t/an", va="center", fontsize=7.5, color=INK)
ax.set_xlabel("gain net de l'option C sur 3 ans (M€)")
ax.grid(axis="y", visible=False)
ax.margins(x=.35)
save(fig, "benef_departements")


# ------------------------------------------------------------------ tableaux et chiffres
def tex_table(rows, path, colfmt, header):
    lines = [r"\begin{tabular}{" + colfmt + "}", r"\toprule", " & ".join(header) + r" \\", r"\midrule"]
    lines += [" & ".join(str(x) for x in r) + r" \\" for r in rows] + [r"\bottomrule", r"\end{tabular}"]
    (TAB / path).write_text("\n".join(lines))


eur = lambda x, d=1: ("+" if x > 0 else "") + fr(x / 1e6, d) + r"\,M\euro{}"
tex_table([["Tonnes récupérées en plus / an", fr(ind["B"]["t"]), fr(ind["C"]["t"])],
           ["Repas en plus / an", fr(ind["B"]["repas"] / 1e6, 1) + r"\,M", fr(ind["C"]["repas"] / 1e6, 1) + r"\,M"],
           ["Valeur des denrées sur 3 ans", eur(ind["B"]["valeur"]).lstrip("+"), eur(ind["C"]["valeur"]).lstrip("+")],
           ["Coût total sur 3 ans", eur(ind["B"]["cout"]).lstrip("+"), eur(ind["C"]["cout"]).lstrip("+")],
           [r"\textbf{Gain net sur 3 ans}", r"\textbf{" + eur(ind["B"]["net"]) + "}", r"\textbf{" + eur(ind["C"]["net"]) + "}"],
           ["Rendement (gain net / coût)", fr(100 * ind["B"]["roi"]) + r"\,\%", "+" + fr(100 * ind["C"]["roi"]) + r"\,\%"],
           [r"Valeur récupérée pour 1\,\euro{} dépensé", fr(ind["B"]["val_par_euro"], 2) + r"\,\euro{}", fr(ind["C"]["val_par_euro"], 2) + r"\,\euro{}"],
           ["Coût d'une tonne récupérée", fr(ind["B"]["eur_t"]) + r"\,\euro{}", fr(ind["C"]["eur_t"]) + r"\,\euro{}"],
           ["Coût d'un repas récupéré", fr(ind["B"]["eur_repas"], 2) + r"\,\euro{}", fr(ind["C"]["eur_repas"], 2) + r"\,\euro{}"],
           ["Chance d'être rentable (Monte-Carlo)", fr(100 * (mc[:, 0] > 0).mean()) + r"\,\%", fr(100 * (mc[:, 1] > 0).mean()) + r"\,\%"]],
          "benef_indicateurs.tex", "lrr", ["Indicateur", "B. Camions", "C. Capacité"])
tex_table([[r["nom"] + f" ({r['dep']})", fr(r["magasins"]), fr(r["t"]), fr(r["repas"] / 1e6, 2) + r"\,M", eur(r["net"], 2)] for _, r in D.head(10).iterrows()],
          "benef_departements.tex", "lrrrr", ["Département", "Magasins couverts", "t/an en plus", "Repas / an", "Gain net 3 ans"])
tex_table([[r.bassin, fr(r.magasins), fr(r.t6), fr(r.repas6 / 1e3) + r"\,000", fr(r.cout6 / 1e3) + r"\,k\euro{}", ("+" if r.net6 > 0 else "") + fr(r.net6 / 1e3) + r"\,k\euro{}"] for r in PL.itertuples()]
          + [[r"\textbf{Total}", fr(PL.magasins.sum()), fr(PL.t6.sum()), fr(PL.repas6.sum() / 1e3) + r"\,000", fr(PL.cout6.sum() / 1e3) + r"\,k\euro{}",
              "+" + fr(PL.net6.sum() / 1e3) + r"\,k\euro{}"]],
          "benef_pilote.tex", "lrrrrr", ["Bassin", "Magasins", "t en plus", "Repas", "Coût", "Gain net"])

q = lambda a, x: np.percentile(a, x)
ch = {
    "bTC": fr(ind["C"]["t"]), "bRC": fr(ind["C"]["repas"] / 1e6, 1), "bVC": fr(ind["C"]["valeur"] / 1e6, 1), "bCC": fr(ind["C"]["cout"] / 1e6, 1),
    "bNC": fr(ind["C"]["net"] / 1e6, 1), "bRoiC": fr(100 * ind["C"]["roi"]), "bVpeC": fr(ind["C"]["val_par_euro"], 2),
    "bErC": fr(ind["C"]["eur_repas"], 2), "bEtC": fr(ind["C"]["eur_t"]),
    "bTB": fr(ind["B"]["t"]), "bNB": fr(ind["B"]["net"] / 1e6, 1), "bCB": fr(ind["B"]["cout"] / 1e6, 1), "bErB": fr(ind["B"]["eur_repas"], 2),
    "bEtB": fr(ind["B"]["eur_t"]), "bVpeB": fr(ind["B"]["val_par_euro"], 2),
    "bPC": fr(100 * (mc[:, 1] > 0).mean()), "bPB": fr(100 * (mc[:, 0] > 0).mean()), "bPCB": fr(100 * (mc[:, 1] > mc[:, 0]).mean()),
    "bCq": fr(q(mc[:, 1], 5) / 1e6, 1), "bCmed": fr(np.median(mc[:, 1]) / 1e6, 1), "bCQ": fr(q(mc[:, 1], 95) / 1e6, 1),
    "bCtBas": fr(q(mc[:, 2], 5)), "bCtHaut": fr(q(mc[:, 2], 95)),
    "bSeuilC": fr(costs.seuil_rentabilite("C"), 2), "bSeuilB": fr(costs.seuil_rentabilite("B"), 2),
    "bPerdu": fr(O["A"]["tonnes_non_recuperees_an"]), "bPerduRepas": fr(O["A"]["tonnes_non_recuperees_an"] * 1000 * rpk / 1e6),
    "bPartC": fr(100 * ind["C"]["t"] / O["A"]["tonnes_non_recuperees_an"], 1),
    "bMagC": fr(len(costs.CIBLES_C)), "bPilT": fr(PL.t6.sum()), "bPilR": fr(PL.repas6.sum() / 1e3), "bPilC": fr(PL.cout6.sum() / 1e3),
    "bPilN": fr(PL.net6.sum() / 1e3), "bPilMag": fr(PL.magasins.sum()),
    "bDepUn": D.iloc[0].nom, "bDepUnN": fr(D.iloc[0].net / 1e6, 1), "bNbDep": fr(len(D)),
    "bParis": fr(zz.loc["75056", "tonnes_non_recuperees"]), "bValKg": fr(P0["valeur_euros_par_kg"], 0),
}
(ROOT / "rapport/chiffres_benef.tex").write_text("\n".join(rf"\newcommand{{\{k}}}{{{v}}}" for k, v in ch.items()))
print(json.dumps(ch, indent=0, ensure_ascii=False))
print(PL.round(0).to_string())
