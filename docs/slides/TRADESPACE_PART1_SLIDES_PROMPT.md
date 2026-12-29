# Prompt : slides de l'étape g, partie 1 (moteur d'étude du tradespace)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre partie de l'étape g (`docs/TRADESPACE_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de la partie ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec les chiffres de la première étude. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste. Ici, le schéma central est un **entonnoir** : 1 152 combinaisons → 216 → 156 lancées → 102 réussies → 0 faisable, avec à chaque marche la raison en quelques mots. À défaut, ou en slide 2, un nuage de points schématique (LOX livré en X, énergie en Y) avec les deux points du front de Pareto annotés.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Tradespace (step g) · Part 1 of 4 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Une partie des modèles sont **fictifs** (15 modèles de test, pas des produits réels) : dis-le sur la slide. Les chiffres viennent de la simulation (DES) lancée avec les réglages d'un Run DES sauvegardé le 5 novembre : présente-les comme une première étude, pas comme un résultat de référence.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire (DES) avec un modèle de la bibliothèque par type de module (rovers, usine ISRU, panneaux solaires, habitat…). Jusqu'ici, comparer deux choix de modèles demandait de tout refaire à la main : choisir, lancer, sauvegarder, recommencer. L'étape g (tradespace / plan d'expériences) compte 4 parties ; celle-ci est la première.

## Contenu de la partie : g.1 · Moteur d'étude (faite le 29 décembre 2026)

**Problème avant :** une simulation à la fois, avec un seul jeu de modèles. Impossible de comparer 216 combinaisons à la main.

**Ce qui change :** une seule commande essaie automatiquement toutes les combinaisons de modèles (un modèle par type de module), les simule une par une et classe les résultats.

**Déroulé d'une étude (une ligne par étape) :**
1. Candidats : tous les modèles de la bibliothèque, pour chaque type de module du scénario.
2. On écarte d'abord les modèles qui cassent une exigence statique (par exemple une capacité de rover sous le minimum), avec la raison.
3. On écarte les combinaisons dont un lien ne peut pas exister (par exemple une tension incompatible) : elles ne sont pas simulées.
4. On simule les autres, puis on vérifie les exigences sur les résultats.
5. Classement sur deux critères : LOX livré (à maximiser) et énergie totale (à minimiser), avec le front de Pareto (les combinaisons qu'aucune autre ne bat sur les deux critères à la fois).

**Première étude, mission de référence ISRU_Mission :**
| Étape | Combinaisons |
|---|---|
| Toutes | 1 152 |
| Après les exigences statiques | 216 |
| Bloquées (tension incompatible, panneau PB-300) | 60 |
| Simulées | 156 (en 74 s) |
| Arrêtées par la simulation (panne d'énergie, batterie vide) | 54 |
| Réussies | 102 |
| Faisables (toutes les exigences de résultat respectées) | **0** |

**Ce que montre l'étude :**
- Aucune combinaison ne respecte toutes les exigences : les 102 réussies ratent les trois mêmes (LSP1_1_4, LSP1_2_3, LSP1_8_2). La question vient donc des exigences ou des réglages du scénario, pas du choix des modèles. Pour LSP1_1_4, quelle sortie de la simulation utiliser est déjà une question ouverte avec l'équipe des exigences.
- Front de Pareto : 202 kg de LOX pour 8 438 kWh, ou 0 kg de LOX pour 2 789 kWh.
- Le choix du rover LOX ne change pas les résultats sur ce scénario.

**Comment c'est fait (slide 2, si besoin) :**
- Rien n'est modifié : chaque simulation tourne sur une copie jetable du scénario (vérifié par un test).
- Une simulation déjà calculée n'est pas relancée (cache).
- Au-delà de 2 000 combinaisons, un échantillon aléatoire reproductible.
- Résultat dans un fichier `study.json`, avec la raison de chaque modèle écarté et de chaque combinaison bloquée.

**Limites (une ligne chacune) :**
- Pour l'instant en ligne de commande seulement ; pas encore de bouton dans la page.
- Un seul modèle par type (pas un modèle différent par rover) ; les nombres de rovers ne varient pas encore.
- Pas de coût : il n'existe pas dans les données.

**Suite :** partie 2, l'étude lancée depuis GitHub Actions ; partie 3, un bloc « Tradespace study » dans la page (nuage de points, tableau, bouton pour appliquer une combinaison) ; partie 4, la documentation.

**Fichiers (en petit, en bas) :** `S24/tradespace/`, `docs/TRADESPACE_PLAN.md`.
