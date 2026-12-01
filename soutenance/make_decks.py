"""
Génère les deux supports de soutenance (16:9) à partir des résultats du dépôt.
  soutenance/pitch_technique.pptx     : jury informé (données, croisement, validation, chiffrage, limites)
  soutenance/pitch_grand_public.pptx  : décideur non spécialiste (enjeu, idée reçue, choix, conseil)
Usage : .venv/bin/python soutenance/make_decks.py
"""
import json
from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
FIG, OUT = ROOT / "rapport" / "figures", ROOT / "soutenance"
S = json.loads((ROOT / "results/summary.json").read_text())
A = json.loads((ROOT / "results/audit.json").read_text())
M = pd.read_csv(ROOT / "results/metrics_model.csv")
ST = pd.read_csv(ROOT / "results/stores_scored.csv", dtype={"dep": str})
Z = pd.read_csv(ROOT / "results/zones.csv", dtype={"code_bv": str})
P = json.loads((ROOT / "params.json").read_text())

INK, INK2, MUTED = RGBColor(0x1d, 0x1d, 0x1f), RGBColor(0x52, 0x51, 0x4e), RGBColor(0x8c, 0x8c, 0x94)
ACC, RED, GREEN, ORANGE, BG = (RGBColor(0x2a, 0x5b, 0xd7), RGBColor(0xb3, 0x26, 0x1e), RGBColor(0x1f, 0x7a, 0x4d),
                               RGBColor(0xc9, 0x82, 0x2b), RGBColor(0xfc, 0xfc, 0xfb))
FONT = "Arial"
W, H = Inches(13.333), Inches(7.5)
fr = lambda x, d=0: f"{x:,.{d}f}".replace(",", " ").replace(".", ",")
meur = lambda x: ("+" if x > 0 else "") + fr(x / 1e6, 1) + " M€"

# ------------------------------------------------------------------ chiffres
lab = ST.territoire_verite.notna()
n_ver = int(lab.sum())
osm10, vrai10 = int((ST.loc[lab, "d_osm"] > 10).sum()), int((ST.loc[lab, "d_vraie"] > 10).sum())
iso_nat, osm_nat = S["par_seuil"]["10km"]["isoles_attendus_modele"], S["par_seuil"]["10km"]["isoles_selon_osm_brut"]
pct_proche = 100 * (1 - S["part_tonnes_perdues_chez_isoles"])
O, MC = S["options"], S["monte_carlo"]
t_perdu = O["A"]["tonnes_non_recuperees_an"]
repas_perdus = t_perdu * 1000 * P["repas_par_kg"]["central"]
m10 = M[(M.seuil_km == 10) & (M.territoire_test == "tous")].set_index("modele")
CAL = json.loads((ROOT / "results/calibration.json").read_text())["10km"]
iso_corr = round(iso_nat * CAL["total"]["reel"] / CAL["total"]["predit"], -1)
auc, prec_l, prec_o = m10.loc["logistique", "auc"], m10.loc["logistique", "precision_rappel80"], m10.loc["regle_osm", "precision_rappel80"]


class Deck:
    def __init__(self, tag):
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = W, H
        self.tag, self.n = tag, 0

    def txt(self, s, x, y, w, h, text, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap, tf.vertical_anchor = True, anchor
        tf.margin_left = tf.margin_right = Inches(0.05)
        for i, line in enumerate(text if isinstance(text, list) else [text]):
            par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            par.alignment = align
            r = par.add_run()
            r.text = line
            r.font.size, r.font.name, r.font.bold, r.font.color.rgb = Pt(size), FONT, bold, color
            par.space_after = Pt(size * 0.45)
        return tb

    def slide(self, kicker, title, notes=""):
        s = self.p.slides.add_slide(self.p.slide_layouts[6])
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = BG
        self.n += 1
        if kicker:
            self.txt(s, .6, .35, 9, .4, kicker.upper(), 12, ACC, True)
        if title:
            self.txt(s, .6, .7, 12.1, 1.1, title, 28, INK, True)
        self.txt(s, .6, 7.0, 9, .3, self.tag, 10, MUTED)
        self.txt(s, 12.0, 7.0, .8, .3, str(self.n), 10, MUTED, align=PP_ALIGN.RIGHT)
        if notes:
            s.notes_slide.notes_text_frame.text = notes
        return s

    def bullets(self, s, items, x=.6, y=1.9, w=12.1, h=4.9, size=20):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        for i, it in enumerate(items):
            sub = it.startswith("  ")
            par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            r = par.add_run()
            r.text = ("– " if sub else "• ") + it.strip()
            r.font.size, r.font.name = Pt(size - (3 if sub else 0)), FONT
            r.font.color.rgb = INK2 if sub else INK
            par.level = 1 if sub else 0
            par.space_after = Pt(8)
        return tb

    def image(self, s, path, x, y, w=None, h=None):
        return s.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w) if w else None, Inches(h) if h else None)

    def big(self, s, x, y, w, value, label, color=INK, vsize=48):
        hv = vsize / 72 * 1.5 + .15
        self.txt(s, x, y, w, hv, value, vsize, color, True)
        self.txt(s, x, y + hv + .05, w, 1.3, label, 15, INK2)

    def table(self, s, rows, x, y, col_w, size=14):
        shp = s.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y), Inches(sum(col_w)), Inches(.42 * len(rows)))
        t = shp.table
        for j, cw in enumerate(col_w):
            t.columns[j].width = Inches(cw)
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                c = t.cell(i, j)
                c.fill.solid()
                c.fill.fore_color.rgb = RGBColor(0xee, 0xed, 0xe9) if i == 0 else BG
                c.text = ""
                par = c.text_frame.paragraphs[0]
                r = par.add_run()
                bold = i == 0 or str(val).startswith("**")
                r.text = str(val).strip("*")
                r.font.size, r.font.name, r.font.bold = Pt(size), FONT, bold
                r.font.color.rgb = INK2 if i == 0 else INK
                par.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT
                c.margin_top = c.margin_bottom = Inches(.04)
        return shp

    def save(self, name):
        self.p.save(OUT / name)
        print("écrit :", OUT / name, f"({self.n} diapos)")


# ====================================================================== technique
d = Deck("Data to Decision · Invendus alimentaires · pitch technique · [noms]")

s = d.slide("", "")
d.txt(s, .6, 1.3, 12, .5, "EPITECH · D-DAT-904 · DATA TO DECISION", 13, ACC, True)
d.txt(s, .6, 1.9, 12, 2.7, ["Invendus des grandes surfaces :", "le problème n'est pas la distance,", "c'est la capacité de ramasse"], 38, INK, True)
d.txt(s, .6, 4.75, 12, 1.4, "Problématique : où les invendus alimentaires des grandes surfaces finissent-ils à la poubelle faute "
      "d'association pour les récupérer, et où le réseau d'aide alimentaire doit-il investir en priorité ?", 18, INK2)
d.txt(s, .6, 6.2, 12, .4, "Données publiques uniquement : INSEE, OpenStreetMap, annuaires régionaux et départementaux", 13, MUTED)
s.notes_slide.notes_text_frame.text = ("Une phrase : on a testé l'idée de la carte des déserts, elle est fausse ; "
                                       "le levier est la capacité des associations, pas la distance. 20 secondes.")

s = d.slide("Contexte", "La loi oblige à proposer le don, personne ne mesure le don",
            "Loi Garot : convention obligatoire au-delà de 400 m², pas de quantité. Les chiffres qu'on a sont nationaux ou locaux.")
d.big(s, .6, 2.0, 3.9, f"{fr(A['magasins_metropole_geolocalises'])}", "grandes surfaces alimentaires de plus de 400 m² en métropole (INSEE BPE 2025, codes B104/B105)")
d.big(s, 4.7, 2.0, 3.9, "< 24 %", "des invendus des grandes surfaces récupérés par les associations (ADEME, étude Grenoble)", ACC)
d.big(s, 8.8, 2.0, 3.9, "0", "donnée publique sur ce que chaque magasin donne réellement", RED)
d.txt(s, .6, 5.3, 12, 1, "Décideur visé : la fédération d'un réseau d'aide alimentaire et ses financeurs publics, "
      "qui arbitrent chaque année l'ouverture de tournées de ramasse et l'équipement des associations.", 16, INK2)

s = d.slide("Point de départ et hypothèse", "On a testé la « carte des déserts » au lieu de la dessiner",
            "La méthode venait d'un assistant IA : codes INSEE périmés (B101/B102) et hypothèse implicite qu'OSM est complet. "
            "Hypothèse fixée avant l'entraînement, avec sa règle de décision.")
d.bullets(s, ["Méthode courante : magasins BPE + associations OpenStreetMap ; un magasin à plus de 15-20 km « jette au lieu de donner »",
              "  Codes INSEE à jour : B104 / B105 (B101 / B102 = millésimes 2016-2021)",
              "  Hypothèse cachée : OpenStreetMap connaît toutes les associations",
              "Hypothèse fixée le 01/12/2026, avant d'entraîner : en territoire jamais vu, notre méthode repère les magasins "
              "réellement à plus de 10 km avec une AUC ≥ 0,80 ET une précision au moins 2× celle de la règle OSM brute",
              "Règle de décision : si les deux sont atteints, on cible magasin par magasin ; sinon on ne fait que compter par zone"], size=19)

s = d.slide("Données", f"{fr(A['osm_elements'])} « lieux d'aide » OSM, dont {fr(A['osm_rejets']['nom_de_lieu_ou_rue'])} noms de rues",
            "Le nettoyage est la première trouvaille : la requête naïve compte « Carrefour de la Croix Rouge » comme une association.")
d.table(s, [["Source", "Utilisé", "Licence"],
            ["INSEE BPE 2025", f"{fr(A['magasins_metropole_geolocalises'])} magasins (APE 47.11D / 47.11F)", "Licence ouverte"],
            ["INSEE comparateur", "population 2023, taux de pauvreté par commune", "Licence ouverte"],
            ["OpenStreetMap", f"{fr(A['osm_elements'])} trouvés → {fr(A['osm_retenus'])} retenus", "ODbL"],
            ["DREAL Occitanie", f"{A['points_officiels']['occitanie']} points officiels (2021)", "non précisée"],
            ["Isère, Finistère", f"{A['points_officiels']['isere']} + {A['points_officiels']['finistere']} points officiels", "Licence ouverte"]],
        .6, 1.9, [3.0, 6.4, 2.7], 15)
d.txt(s, .6, 5.0, 12, 1.6, [f"Écartés d'OSM : {fr(A['osm_rejets']['nom_de_lieu_ou_rue'])} rues, arrêts, lieux-dits ; "
                            f"{fr(A['osm_rejets']['emmaus_ou_hors_aide_alim'])} lieux sans aide alimentaire ; "
                            f"{A['osm_rejets']['croix_rouge_ou_sc_non_social']} sites de secours ou de santé.",
                            "Les annuaires officiels deviennent la vérité terrain. Aucune donnée personnelle : mails et téléphones supprimés à l'import."], 15, INK2)

s = d.slide("Vérité terrain", f"OSM signale {fr(osm10 / vrai10)} fois trop de magasins isolés",
            f"Sur les {n_ver} magasins des trois territoires avec annuaire officiel. Vérité = annuaire officiel + OSM.")
d.image(s, FIG / "osm_vs_verite.png", .5, 1.9, w=6.2)
d.image(s, FIG / "occitanie_osm_vs_vrai.png", 6.8, 2.0, w=6.1)
d.txt(s, .6, 5.6, 12, 1.2, f"À 10 km : {osm10} magasins « isolés » selon OSM, {vrai10} en réalité ({fr(100 * vrai10 / n_ver, 1)} %). "
      "OSM ne retrouve qu'environ un point officiel sur quatre en Occitanie.", 16, INK2)

s = d.slide("Méthode", "Corriger OSM avec ce qu'on sait partout en France",
            "Validation honnête : on n'a jamais le département testé dans l'entraînement. C'est la situation réelle.")
d.bullets(s, ["Cible : le magasin est-il à plus de 10 km d'un point d'aide (annuaire officiel + OSM) ?",
              "Variables : distance OSM (1er et 3e point), points OSM à 10 et 30 km, grandes surfaces à 10 km, "
              "grille de densité INSEE, population et pauvreté de la commune, type de magasin",
              "Comparés : règle OSM brute, régression logistique, gradient boosting",
              "Validation « territoire inconnu » : entraîné sur 2 territoires, testé sur le 3e (×3)"], 0.6, 1.9, 6.4, 4.8, 17)
rows = [["Méthode (10 km)", "AUC", "Précision*"]]
for k, n in [("regle_osm", "Règle OSM brute"), ("logistique", "**Régression logistique"), ("boosting", "Gradient boosting")]:
    rows.append([n, fr(m10.loc[k, "auc"], 2), fr(100 * m10.loc[k, "precision_rappel80"]) + " %"])
d.table(s, rows, 7.3, 2.0, [3.0, 1.1, 1.5], 15)
d.txt(s, 7.3, 3.75, 5.6, .7, "* part des magasins signalés réellement isolés, en signalant assez de magasins pour retrouver 80 % des vrais isolés.", 12, MUTED)
d.image(s, FIG / "modeles_territoires.png", 7.4, 4.4, w=5.2)

s = d.slide("Verdict", "Hypothèse rejetée : on sait compter, pas désigner",
            "Selon la règle fixée à l'avance, on ne cible pas magasin par magasin. La calibration permet de compter par zone.")
d.big(s, .6, 1.9, 3.9, fr(auc, 2), "AUC en territoire jamais vu : objectif ≥ 0,80 atteint", GREEN)
d.big(s, 4.7, 1.9, 3.9, f"×{fr(prec_l / prec_o, 1)}", f"précision vs règle OSM ({fr(100 * prec_l)} % contre {fr(100 * prec_o)} %) : objectif ×2 non atteint", RED)
d.big(s, 8.8, 1.9, 3.9, f"{fr(iso_corr)} à {fr(iso_nat)}", f"magasins réellement isolés en métropole (OSM brut : {fr(osm_nat)})", ACC, 40)
d.txt(s, .6, 5.2, 12, 1.4, [f"Hors territoire d'apprentissage, le modèle prédit {fr(CAL['total']['predit'])} isolés pour {CAL['total']['reel']} réels (+50 %) : l'estimation nationale est une fourchette.",
                            "Même la borne haute reste 6 fois sous la règle OSM : la conclusion « l'isolement est rare » tient."], 16, INK2)

s = d.slide("Limites du modèle", "Ce que le modèle ne sait pas faire",
            "Demandé par l'encadrant : dire clairement les limites du modèle. Chaque limite a une conséquence sur l'usage qu'on en fait.")
d.table(s, [["Limite", "Chiffre", "Conséquence"],
            ["Précision faible au magasin près", f"{fr(100 * prec_l)} % à 80 % de rappel", "on compte par zone, on ne désigne pas"],
            ["Calibration hors territoire", f"{fr(CAL['total']['predit'])} prédits / {CAL['total']['reel']} réels", "fourchette nationale, pas un point"],
            ["Peu d'exemples pour apprendre", f"{vrai10} isolés, 3 territoires", "modèle simple ; boosting instable"],
            ["Vérité terrain imparfaite", "annuaires incomplets, Occitanie 2021", "isolement réel = borne haute"],
            ["Territoires absents", "montagne, Île-de-France, Corse", "à valider ailleurs avant usage"],
            ["Ne prédit pas les dons", "distance seulement", "tonnes = calcul à hypothèses"],
            ["Meilleure méthode selon le seuil", "5 km boosting, 15 km règle OSM", "seuil de 10 km fixé avant les tests"]],
        .6, 1.9, [4.0, 3.9, 4.2], 14)

s = d.slide("Croisement", f"{fr(pct_proche)} % des invendus perdus le sont près d'une association",
            "Tonnes : 7,3 t/an par supermarché, 25 par hypermarché ; 24 % récupérés près d'une association, 5 % si isolé.")
d.image(s, ROOT / "soutenance/capture_carte_complete.png", .5, 1.8, w=7.4)
d.bullets(s, [f"≈ {fr(t_perdu)} t/an d'invendus donnables non récupérées",
              f"dont {fr(100 - pct_proche)} % seulement chez les magasins isolés",
              "Les tonnes sont là où sont les magasins : Paris, Lille, Toulouse, Lyon, Bordeaux…",
              "Carte interactive : départements ou hexagones de 10 km, 10 indicateurs, cercles proportionnels, filtres"], 8.2, 1.9, 4.6, 4.8, 16)

s = d.slide("Options chiffrées sur 3 ans", "La carte des déserts perd de l'argent, la capacité en gagne",
            "Gain net = valeur des denrées récupérées en plus (2 €/kg) − coûts. Toutes les hypothèses sont dans params.json avec leur source.")
d.table(s, [["Option", "t/an en plus", "Coût", "Gain net", "P(rentable)"],
            ["A. Ne rien faire", "0", "0", "0", "–"],
            ["B. Tournées vers 200 magasins isolés", fr(O["B"]["tonnes_en_plus_an"]), meur(O["B"]["cout_3ans"]).lstrip("+"), meur(O["B"]["net_3ans"]), f"{fr(100 * MC['P(B>0)'])} %"],
            ["**C. Capacité dans 30 bassins de vie", fr(O["C"]["tonnes_en_plus_an"]), meur(O["C"]["cout_3ans"]).lstrip("+"), meur(O["C"]["net_3ans"]), f"{fr(100 * MC['P(C>0)'])} %"]],
        .6, 1.9, [4.6, 1.7, 1.7, 1.7, 1.6], 15)
d.image(s, FIG / "options.png", .6, 4.0, w=6.4)
d.bullets(s, [f"B rentable seulement si 1 kg vaut plus de {fr(S['seuil_rentabilite_euros_par_kg']['B'], 2)} €",
              f"C rentable dès {fr(S['seuil_rentabilite_euros_par_kg']['C'], 2)} €/kg",
              f"Mais C va de {meur(MC['C_net_p5_p50_p95'][0])} à {meur(MC['C_net_p5_p50_p95'][2])} (5 %–95 %)"], 7.3, 4.2, 5.6, 2.6, 15)

s = d.slide("Modèle contre référence", "Avec la règle OSM, B aurait eu l'air rentable",
            "Exigence du cadrage : chaque option qui dépend du modèle est chiffrée avec le modèle, puis avec sa référence (règle OSM > 10 km).")
d.table(s, [["Option", "Isolés réellement visés", "Bilan réel 3 ans", "Bilan annoncé"],
            ["B ciblée par le modèle", f"≈ {fr(O['B']['isoles_vises'])} sur 200", meur(O["B"]["net_3ans"]), meur(O["B"]["net_3ans"])],
            ["B ciblée par la règle OSM", f"≈ {fr(O['B_ref']['isoles_vises'])} sur 200", meur(O["B_ref"]["net_3ans"]), "**" + meur(O["B_ref"]["net_promis_3ans"])],
            ["C, bassins choisis par le modèle", "30 bassins", meur(O["C"]["net_3ans"]), meur(O["C"]["net_3ans"])],
            ["C, bassins choisis par la règle OSM", "les mêmes 30", meur(O["C_ref"]["net_3ans"]), meur(O["C_ref"]["net_3ans"])]],
        .6, 1.9, [4.4, 2.9, 2.4, 2.4], 15)
d.bullets(s, ["B : la règle OSM croit les 200 magasins isolés et annonce un équilibre ; en réalité, B perd de l'argent dans les deux cas",
              "C : la règle OSM et le modèle choisissent les mêmes bassins, car les tonnes sont là où sont les magasins",
              "→ la recommandation ne dépend pas du modèle ; le modèle sert à ne pas se tromper sur B"], .6, 4.4, 12.1, 2.4, 17)

s = d.slide("Sensibilité", "Trois hypothèses décident du signe : il faut les mesurer",
            "Le seuil d'isolement (5, 10, 15 km), choix arbitraire, ne change presque rien à la décision.")
d.image(s, FIG / "sensibilite_C.png", .5, 1.8, w=7.6)
d.bullets(s, ["Taux récupéré aujourd'hui : si c'est déjà 50 %, il reste peu à gagner",
              "Taux visé après renforcement",
              "Valeur d'un kilo récupéré",
              "→ ce sont exactement les mesures d'un pilote"], 8.4, 2.0, 4.5, 4.5, 17)

s = d.slide("Cas pratique macro", "Même endroit, trois décisions : les flux changent",
            "Démo en direct : onglet « Macro » de carte.html. Liens : carte.html?onglet=macro&opt=C&dep=59 et ?onglet=macro&opt=B&dep=23. "
            "Le bouton « Jouer les 36 mois » anime le gain cumulé des trois options.")
d.image(s, ROOT / "soutenance/macro_C_nord.png", .5, 1.8, h=4.9)
d.image(s, ROOT / "soutenance/macro_B_creuse_carte.png", 7.3, 1.8, h=3.6)
d.txt(s, 7.3, 5.5, 5.6, 1.4, ["Nord, option C : 252 magasins couverts, +1 130 t sur 3 ans (377 t/an), +706 k€ sur 3 ans.",
                              "Creuse, option B : 2 magasins isolés ciblés, 11 t en plus sur 3 ans pour −72 k€ : les camions coûtent plus que la nourriture récupérée."], 14, INK2)

s = d.slide("Recommandation", "Abandonner B, tester C dans 3 bassins pendant 6 mois",
            "Pilote : Lille (grand), Rouen (moyen), Lens (bassin minier, 25 % de pauvreté). Aucun bassin rural dans les 30 : à traiter à part.")
d.bullets(s, ["Pilote : Lille, Rouen et Lens pendant 6 mois, mesure des tonnes données magasin par magasin",
              "Passage aux 30 bassins seulement si, fixé maintenant :",
              "  taux récupéré mesuré avant le pilote ≤ 35 %",
              "  hausse mesurée d'au moins 10 points",
              "  coût réel par magasin couvert ≤ 2 000 €/an",
              "  au moins 80 % des denrées en plus distribuées avant leur date limite",
              "Conformité : aucune donnée personnelle ; OSM sous ODbL (attribution) ; un magasin isolé n'est pas en infraction"], size=18)

s = d.slide("Limites des données et du chiffrage", "Ce que nos chiffres ne disent pas", "Être explicite sur les limites rend la recommandation plus solide.")
d.bullets(s, ["Aucune mesure publique des dons par magasin : tonnes estimées, fourchettes larges",
              "Annuaires officiels incomplets et datés (Occitanie 2021) : l'isolement réel est une borne haute",
              "Appris sur 3 territoires (15 départements), appliqué à toute la métropole",
              "Distance à vol d'oiseau : sous-estime l'isolement en montagne",
              "Taux de 24 % : une seule étude locale, et c'est l'hypothèse la plus influente",
              "Capacité des associations non observée"], size=19)
d.save("pitch_technique.pptx")

# ====================================================================== grand public
g = Deck("Invendus alimentaires : où agir ? · [noms]")
s = g.slide("", "")
g.txt(s, .6, 1.4, 12, 3.3, ["Des invendus encore bons", "finissent à la poubelle.", "Où agir en priorité ?"], 42, INK, True)
g.txt(s, .6, 5.0, 12, 1, "Ce qu'on a appris en croisant les supermarchés, les associations d'aide alimentaire et la pauvreté, partout en France.", 20, INK2)
s.notes_slide.notes_text_frame.text = "Commencer par la question, pas par la méthode."

s = g.slide("L'enjeu", "Chaque année, des milliers de tonnes ne vont pas aux associations",
            "Ordre de grandeur, pas une mesure exacte : personne ne publie ce que chaque magasin donne.")
g.big(s, .6, 2.0, 5.8, f"≈ {fr(t_perdu / 1000)} 000 t", "d'invendus encore consommables qui pourraient être donnés et ne le sont pas, chaque année", RED, 54)
g.big(s, 6.9, 2.0, 5.8, f"≈ {fr(repas_perdus / 1e6)} millions", "de repas, si l'on compte un repas pour 500 g de nourriture", INK, 54)
g.txt(s, .6, 5.6, 12, .8, "Depuis 2016, chaque grand magasin doit proposer de donner ses invendus à une association. Proposer ne veut pas dire donner.", 17, INK2)

s = g.slide("L'idée reçue", f"« Les magasins sont trop loin des associations » : c'est faux {fr(osm10 / vrai10)} fois sur {fr(osm10 / vrai10)}…",
            "Les cartes en ligne oublient les trois quarts des lieux d'aide : elles font croire à des déserts qui n'existent pas.")
g.image(s, FIG / "occitanie_public.png", .5, 2.2, w=7.6)
occ = ST[ST.territoire_verite == "occitanie"]
g.bullets(s, [f"En Occitanie, une carte en ligne laisse croire que {fr(100 * (occ.d_osm > 10).mean())} % des magasins sont loin de toute association",
              f"Avec la liste officielle, ils ne sont que {fr(100 * (occ.d_vraie > 10).mean(), 1)} %",
              f"Dans toute la France : entre {fr(iso_corr)} et {fr(iso_nat)} magasins vraiment isolés sur {fr(len(ST))}"], 8.4, 2.2, 4.5, 4.4, 17)
# titre plus simple : remplacer la formule mathématique par une phrase
s.shapes[1].text_frame.paragraphs[0].runs[0].text = f"« Les magasins sont trop loin des associations » : en réalité, rarement"

s = g.slide("Ce qui bloque vraiment", f"{fr(pct_proche)} % des invendus perdus sont à côté d'une association",
            "Le problème n'est pas la route, c'est ce qu'il faut pour récupérer du frais tous les jours.")
g.image(s, ROOT / "soutenance/capture_carte_france.png", .6, 1.8, h=4.9)
g.bullets(s, ["Il manque du froid pour garder les produits frais",
              "Il manque des bénévoles pour passer tous les jours",
              "Il manque des camions adaptés",
              "Les tonnes perdues sont surtout dans les grandes villes, là où il y a le plus de magasins (cercles orange)"], 6.4, 2.0, 6.5, 4.6, 18)

s = g.slide("Trois choix", "Aller chercher les invendus loin coûte plus que ça ne rapporte",
            "Valeur : ce que les associations devraient payer pour acheter la même nourriture (2 € le kilo).")
g.table(s, [["Choix sur 3 ans", "Nourriture en plus", "Bilan"],
             ["Ne rien faire", "0", "0"],
             ["Des camions vers les 200 magasins isolés", f"{fr(O['B']['tonnes_en_plus_an'])} t/an", meur(O["B"]["net_3ans"])],
             ["**Équiper les associations de 30 bassins de vie", f"{fr(O['C']['tonnes_en_plus_an'])} t/an", meur(O["C"]["net_3ans"])]],
         .6, 2.0, [6.4, 2.8, 2.6], 18)
g.txt(s, .6, 4.4, 12, 2, [f"Équiper les associations rapporte plus dans {fr(100 * MC['P(C>0)'])} % de nos scénarios.",
                          "Mais le chiffre est très incertain : on ne sait pas combien les associations récupèrent déjà."], 19, INK2)

s = g.slide("Exemple concret", "Dans le Nord, équiper les associations change tout",
            "Démo : carte.html, onglet Macro, option C, département du Nord. Les traits bleus animés montrent la nourriture qui part vers les associations.")
g.image(s, ROOT / "soutenance/macro_C_nord_carte.png", .5, 1.8, h=4.9)
g.bullets(s, ["Chaque trait bleu : de la nourriture qui va d'un magasin vers une association",
              "En 3 ans : environ 1 130 tonnes en plus, soit près de 2,3 millions de repas",
              "Des camions vers les magasins isolés n'apporteraient rien ici : il n'y en a presque pas"], 7.2, 2.0, 5.7, 4.5, 18)

s = g.slide("Notre conseil", "Essayer dans 3 territoires pendant 6 mois, puis décider",
            "On décide maintenant des conditions de réussite, pour ne pas les adapter après coup.")
g.bullets(s, ["Lille, Rouen et Lens : une grande ville, une ville moyenne, un ancien bassin minier",
              "On mesure ce que chaque magasin donne, avant et pendant",
              "On étend à 30 territoires seulement si :",
              "  les associations récupèrent aujourd'hui moins d'un tiers des invendus",
              "  l'essai fait gagner au moins 10 points",
              "  chaque magasin équipé coûte moins de 2 000 € par an",
              "  la nourriture en plus est distribuée avant sa date limite"], size=20)

s = g.slide("À retenir", "", "Finir sur les trois idées, dans cet ordre.")
g.txt(s, .6, 1.2, 12, 5, ["1. Les « déserts » d'aide alimentaire sont surtout une erreur de carte.",
                          "2. Les invendus se perdent à côté des associations, faute de moyens pour les récupérer.",
                          "3. On teste d'abord, petit et mesuré, avant d'investir partout."], 30, INK, True)
g.save("pitch_grand_public.pptx")

# garde-fou : vocabulaire interdit dans le pitch grand public
txt = " ".join(sh.text_frame.text for sl in g.p.slides for sh in sl.shapes if sh.has_text_frame).lower()
txt += " ".join(c.text for sl in g.p.slides for sh in sl.shapes if sh.has_table for r in sh.table.rows for c in r.cells).lower()
for mot in ("modèle", "modele", "accuracy", "dataset", "auc", "osm", "openstreetmap", "régression", "algorithme"):
    assert mot not in txt, f"mot interdit dans le pitch grand public : {mot}"
print("pitch grand public : aucun mot interdit")
