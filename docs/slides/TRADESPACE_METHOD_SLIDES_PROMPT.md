# Prompt : slides de la méthode du DoE (étude tradespace)

Copier tout ce qui suit la ligne dans une conversation Claude. Source du contenu : `docs/TRADESPACE_METHOD.md`.

---

Fais deux slides (16:9) sur la méthode de notre étude « tradespace » (plan d'expériences). Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Elles complètent une série de slides faites pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes, un schéma, au plus trois ou quatre formules courtes.
- **Slide 1 : la méthode en une image.** Un **entonnoir horizontal en cinq étapes**, de gauche à droite, chaque étape avec un mot, une formule ou une règle courte, et le nombre de combinaisons restantes (exemple ci-dessous) :
  1. **Prune** : modèles qui cassent une exigence statique écartés → $N = \prod_t |C_t|$ ;
  2. **Enumerate** : toutes les combinaisons (plan factoriel complet), échantillon aléatoire au-delà de 2 000 ;
  3. **Block** : liens impossibles (port manquant, tension disjointe) non simulés ;
  4. **Simulate** : une simulation DES par combinaison, comme Run DES, avec un cache ;
  5. **Rank** : faisabilité selon les exigences, puis front de Pareto sur deux critères.
- **Slide 2 : les règles de décision.** Trois petits blocs côte à côte, chacun avec sa formule et une phrase :
  - **Tension (bloque)** : l'intervalle fourni doit rester dans l'intervalle accepté ; disjoints → combinaison bloquée. Petit dessin de deux segments sur un axe en volts : 270–290 V fourni, 110–130 V accepté.
  - **Faisable** : aucune exigence de résultat non tenue, sur le total de la flotte de chaque type.
  - **Pareto** : $a$ domine $b$ si $a$ est au moins aussi bon sur les deux critères et meilleur sur un ; le front = les combinaisons non dominées. Petit nuage de points avec le front en escalier (3 points : 293 kg pour 8 438 kWh, 144 kg pour 4 330 kWh, 96 kg pour 2 789 kWh ; X = LOX produit, à maximiser ; Y = énergie, à minimiser).
  - En bas de la slide 2, une ligne « Limits » (voir plus bas).
- Formules : écris-les proprement (style mathématique), courtes. Pas de code.
- Au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Tradespace (step g) · Method ».
- N'invente aucun chiffre ni aucune règle : utilise seulement le contenu ci-dessous. Une partie des modèles sont **fictifs** (15 modèles de test, pas des produits réels). Les chiffres viennent de l'étude faite sur la mission de référence le 29 décembre, avec les réglages d'un Run DES du 5 novembre : présente-les comme un exemple, pas comme un résultat de conception.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire (DES) avec un modèle de la bibliothèque par type de module. L'étude tradespace essaie toutes les combinaisons de modèles d'un scénario et les compare.

## Contenu

**La méthode en une phrase :** plan d'expériences factoriel complet sur des facteurs qualitatifs (un facteur = un type de module, un niveau = un modèle de la bibliothèque), suivi d'un tri de Pareto sur deux critères. Chaque point du plan est une simulation DES complète.

**Étapes et règles :**
1. **Prune.** Un modèle est écarté s'il manque une valeur dont le DES a besoin, s'il casse une exigence statique du SysML (de la forme « attribut opérateur nombre », par exemple capacité du rover ≥ 5 000 kg), ou si l'utilisateur l'a décoché. Nombre de combinaisons : $N_{\text{all}} = \prod_t |A_t|$ avant, $N_{\text{static}} = \prod_t |C_t|$ après.
2. **Enumerate.** Si $N_{\text{static}} \le 2\,000$ : toutes les combinaisons (produit cartésien). Sinon : 2 000 combinaisons tirées au hasard sans remise, reproductibles (graine).
3. **Block.** Une combinaison n'est pas simulée si un lien ne peut pas exister : port manquant, flux ou sens incompatible, ou tension disjointe. Règle de la tension : fourni $[s_{lo}, s_{hi}]$, accepté $[d_{lo}, d_{hi}]$ ; compatible si $d_{lo} \le s_{lo}$ et $s_{hi} \le d_{hi}$, bloqué si les intervalles sont disjoints, incertain sinon (signalé). Un débit insuffisant est seulement signalé : c'est au DES d'en mesurer l'effet.
4. **Simulate.** Mêmes entrées que le dernier Run DES du scénario ; seuls les modèles changent. Une simulation déjà faite avec les mêmes entrées est reprise du cache.
5. **Rank.** Faisable si aucune exigence de résultat n'est ratée (sur le total de la flotte de chaque type). Deux critères, par défaut LOX produit (max) et demande d'énergie totale (min). Dominance : $a \succ b \iff \forall j:\ \tilde f_j(a) \ge \tilde f_j(b)$ et $\exists j:\ \tilde f_j(a) > \tilde f_j(b)$, avec $\tilde f = +f$ pour un critère à maximiser, $-f$ pour un critère à minimiser. Front de Pareto calculé sur toutes les simulations réussies, et sur les seules faisables.

**Exemple (mission de référence), pour l'entonnoir de la slide 1 :**
- 1 152 combinaisons ($3 \times 4 \times 4 \times 4 \times 6$)
- → 216 après exigences statiques ($2 \times 3 \times 3 \times 3 \times 4$, donc plan complet)
- → 60 bloquées (panneaux PB-300 : 270–290 V, l'habitat accepte 110–130 V)
- → 156 simulées, dont 54 arrêtées par une panne d'énergie, 102 réussies
- → 0 faisable (toutes ratent les mêmes trois exigences d'énergie) ; front de Pareto : 12 combinaisons sur 3 points.

**Pourquoi LOX produit plutôt que LOX livré (une ligne au plus) :** sur cet exemple, le LOX livré ne prend que 2 valeurs (0 ou 202 kg), le LOX produit en prend 7 (81 à 293 kg).

**Limits (une ligne, slide 2) :** un seul modèle par type ; nombres de rovers et réglages fixés par le dernier Run DES ; une seule simulation par combinaison (moteur supposé déterministe) ; l'étude explore et trie, elle n'estime pas l'effet de chaque type de module ; faisabilité oui/non, sans marge.

**Fichiers (en petit, en bas) :** `docs/TRADESPACE_METHOD.md`, `S24/tradespace/`.
