# Prompt : slides de l'étape g, partie 4 (documentation, et bilan de l'étape g)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre partie de l'étape g (`docs/TRADESPACE_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de la partie ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : l'étape g en entier, en une image.** **Slide 2 (seulement si nécessaire) : où trouver la documentation, et les limites.** Si tout tient sur une slide, n'en fais qu'une.
- Le visuel central de la slide 1 est une **frise de quatre cases de gauche à droite**, une par partie, chacune avec un mot et une ligne :
  1. **Engine** : toutes les combinaisons de modèles, simulées et classées ;
  2. **Workflow** : l'étude tourne sur GitHub Actions, en un seul job ;
  3. **Page** : choisir, lancer, comparer, appliquer ;
  4. **Docs** : un guide de référence et un pas-à-pas.
  Sous la frise, un **petit entonnoir** avec les chiffres de l'exemple : 1 152 combinaisons → 216 après les exigences statiques → 156 simulées → 3 niveaux sur le front de Pareto. Pas de capture d'écran réelle.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Tradespace (step g) · Part 4 of 4 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Une partie des modèles sont **fictifs** (15 modèles de test, pas des produits réels). Les chiffres viennent de l'étude faite sur la mission de référence le 29 décembre, avec les réglages d'un Run DES du 5 novembre : présente-les comme un exemple, pas comme un résultat de référence.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire (DES) avec un modèle de la bibliothèque par type de module. L'étape g compare toutes les combinaisons de modèles d'un scénario ; elle compte 4 parties, celle-ci est la dernière.

## Contenu de la partie : g.4 · Documentation, et bilan de l'étape g (faite le 29 décembre 2026)

**Problème avant :** l'étude existait (moteur, workflow, bloc dans la page), mais n'était décrite que dans un plan de travail en français, écrit avant le code.

**Ce qui change :**
- un **guide de référence** en anglais pour l'équipe : ce que fait une étude, comment la lancer depuis la page ou en ligne de commande, le format des résultats, un exemple et les limites ;
- un **pas-à-pas** dans le guide utilisateur de la page (« Run a tradespace study », 5 étapes) ;
- le README et le document de suivi du projet renvoient vers ce guide ;
- le document d'analyse des écarts marque l'étape g comme **ajoutée**.

**Bilan de l'étape g (slide 1) :**
- Une étude essaie **toutes les combinaisons** de modèles (un par type de module). Elle écarte d'abord les modèles qui cassent une exigence statique, et ne simule pas les combinaisons dont les liens ne peuvent pas exister (par exemple une tension incompatible).
- Chaque combinaison restante est simulée comme avec Run DES, puis classée sur **deux critères** avec un **front de Pareto**, et marquée faisable ou non selon les exigences.
- Depuis la page : choisir les modèles et les critères, « Run study », lire le nuage de points et le tableau, « Apply » pour reprendre une combinaison dans le scénario.
- Essayé dans le site en ligne le 29 décembre : l'étude lancée depuis la page a donné les mêmes résultats que l'étude locale, et « Apply » change bien les modèles.

**Exemple (mission de référence, entonnoir) :**
- 1 152 combinaisons → 216 après les exigences statiques → 60 bloquées (tension incompatible) → 156 simulées, dont 54 arrêtées par une panne d'énergie.
- Front de Pareto (LOX produit, énergie) : 293 kg pour 8 438 kWh, 144 kg pour 4 330 kWh, 96 kg pour 2 789 kWh.
- Aucune combinaison n'est faisable : toutes ratent les trois mêmes exigences de résultat.

**Limites (slide 2, une ligne chacune) :**
- Un seul modèle par type de module dans un scénario.
- Les nombres de rovers ne varient pas encore.
- L'étude reprend les réglages du dernier Run DES : il faut en avoir lancé un.
- Le choix des critères reste à décider avec l'équipe.

**Proposé à l'équipe (une ligne) :** tout ce travail (bibliothèque, ports, étude) est proposé pour la branche principale du projet dans la pull request n° 3, ouverte le 29 décembre.

**Suite :** les nombres de rovers comme facteurs, et plusieurs modèles d'un même type dans un scénario.

**Fichiers (en petit, en bas) :** `docs/TRADESPACE.md`, `docs/USER_GUIDE.md`.
