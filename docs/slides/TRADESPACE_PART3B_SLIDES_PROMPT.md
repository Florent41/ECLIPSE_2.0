# Prompt : slides de l'étape g, partie 3 bis (LOX produit devient le critère X par défaut)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre partie de l'étape g (`docs/TRADESPACE_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : pourquoi le critère change, et ce que cela donne.** **Slide 2 (seulement si nécessaire) : où c'est changé et comment c'est vérifié.** Si tout tient sur une slide, n'en fais qu'une.
- Le visuel central est un **avant / après de deux petits nuages de points côte à côte**, même axe Y (énergie totale, kWh, à minimiser) :
  - **Avant (X = LOX livré, max)** : les points ne prennent que deux valeurs en X, 0 et 202 kg ; le front de Pareto n'a que deux points (202 kg pour 8 438 kWh, 0 kg pour 2 789 kWh).
  - **Après (X = LOX produit, max)** : les points s'étalent de 62 à 293 kg ; le front de Pareto, dessiné en escalier, a trois niveaux (293 kg pour 8 438 kWh, 144 kg pour 4 330 kWh, 96 kg pour 2 789 kWh).
  - Annote chaque front d'un mot (« 2 options » / « 3 options »). Pas de capture d'écran réelle : une maquette sobre dans le style des slides, sans graduations inventées entre les valeurs citées.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Tradespace (step g) · Part 3 of 4 · update ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Une partie des modèles sont **fictifs** (15 modèles de test, pas des produits réels). Les chiffres viennent de l'étude faite sur la mission de référence le 29 décembre, avec les réglages d'un Run DES du 5 novembre : présente-les comme un exemple, pas comme un résultat de référence.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire (DES) avec un modèle de la bibliothèque par type de module. L'étape g essaie toutes les combinaisons de modèles et les compare sur deux critères (axe X et axe Y) avec un front de Pareto. La partie 3 a mis cette étude dans la page ; cette mise à jour change le critère X proposé par défaut.

## Contenu : LOX produit remplace LOX livré comme critère X par défaut (29 décembre 2026)

**Problème avant :** sur la mission de référence, le LOX livré ne prend que deux valeurs (0 ou 202 kg). Beaucoup de combinaisons tombent sur le même point et le front de Pareto ne montre que deux options : il ne départage presque rien.

**Ce qui change :** le critère X par défaut devient le **LOX produit** (à maximiser), contre la demande d'énergie totale (à minimiser) en Y. Le LOX produit prend 8 valeurs différentes (62 à 293 kg), donc les combinaisons se séparent mieux.

**Résultat sur l'exemple (mission de référence) :**
- Même étude qu'avant : 1 152 combinaisons, 216 après les exigences statiques, 60 bloquées, 156 simulées (toutes reprises du cache, 13 s), 0 faisable.
- Front de Pareto à trois niveaux :
  - 293 kg pour 8 438 kWh (usine de base, centrale HL-150) ;
  - 144 kg pour 4 330 kWh (usine OF-3200, HL-150, rover ML Sprint 5) ;
  - 96 kg pour 2 789 kWh (usine OF-3200, rover SR Hauler 6).
- Plusieurs combinaisons partagent encore chaque point (le graphique l'indique par la taille du point et « ×n »).

**Où c'est changé (slide 2, si besoin) :**
- Dans la page : l'axe X s'ouvre sur LOX produit ; LOX livré reste dans la liste.
- En ligne de commande : même défaut ; l'ancien reste possible (`--x Total_LOX_Delivered_kg:max`).
- La décision et sa raison sont notées dans le plan de l'étape g.

**Comment c'est vérifié (une ligne) :** les 22 tests du tradespace passent, dont un test dans le navigateur qui vérifie le critère par défaut et qu'on peut revenir à LOX livré.

**Limites (une ligne chacune) :**
- Aucune combinaison n'est faisable sur cet exemple : toutes ratent les trois mêmes exigences de résultat.
- Le LOX produit ne dit pas si le LOX arrive à l'habitat : LOX livré reste à regarder.
- Le choix final des critères reste une question ouverte pour l'équipe.

**Suite :** partie 4, la documentation.

**Fichiers (en petit, en bas) :** `S24/tradespace/study.py`, `ScenarioIndex.html` (section 5).
