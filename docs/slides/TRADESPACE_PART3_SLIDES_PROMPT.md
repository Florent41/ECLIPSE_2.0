# Prompt : slides de l'étape g, partie 3 (le bloc « Tradespace Study » dans la page)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre partie de l'étape g (`docs/TRADESPACE_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de la partie ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec une maquette simplifiée du bloc. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste. Ici, le visuel central est une **maquette simplifiée du bloc**, en trois zones de haut en bas : (1) les cases à cocher des modèles par type, avec un modèle barré ; (2) le compteur « 216 runs · ~1 min » et le bouton « Run study » ; (3) un nuage de points (LOX livré en X, énergie en Y) avec le front de Pareto relié, et dessous un tableau de 3 lignes avec un bouton « Apply ». Annote chaque zone d'un mot (Choose · Run · Compare & apply). Pas de capture d'écran réelle : une maquette sobre dans le style des slides.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Tradespace (step g) · Part 3 of 4 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Une partie des modèles sont **fictifs** (15 modèles de test, pas des produits réels). Les chiffres de l'exemple viennent de l'étude faite sur la mission de référence le 29 décembre, avec les réglages d'un Run DES du 5 novembre : présente-les comme un exemple, pas comme un résultat de référence.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire (DES) avec un modèle de la bibliothèque par type de module. Les parties 1 et 2 de l'étape g ont créé le moteur qui essaie toutes les combinaisons de modèles et l'ont fait tourner sur GitHub Actions. L'étape g compte 4 parties ; celle-ci est la troisième.

## Contenu de la partie : g.3 · Le bloc « Tradespace Study » dans la page (faite le 29 décembre 2026)

**Problème avant :** l'étude ne se lançait qu'à la main (ligne de commande ou console du navigateur) et ses résultats étaient un fichier JSON.

**Ce qui change :** un bloc « Tradespace Study (DoE) » dans la section 5 de la page, sous les résultats de Run DES. On choisit, on lance, on compare, et on applique la combinaison retenue, sans quitter la page.

**Les trois gestes (une ligne chacun) :**
1. **Choose** : pour chaque type de module, les modèles de la bibliothèque sont cochés par défaut ; ceux qui cassent une exigence statique sont barrés, avec la raison au survol. Un compteur donne le nombre de simulations et la durée (par exemple « 2 × 3 × 3 × 3 × 4 = 216 runs · ~1 min »). On choisit les deux critères (axe X et axe Y, à maximiser ou minimiser).
2. **Run** : « Run study » lance l'étude sur GitHub Actions et affiche le résultat quand elle se termine.
3. **Compare & apply** : un nuage de points avec le front de Pareto, et un tableau classé ; « Apply » met les modèles d'une ligne dans le choix des modèles (Phase 0), pour la simuler en entier avec Run DES puis la sauvegarder et la comparer.

**Exemple (mission de référence) :**
- 216 combinaisons possibles après les exigences statiques, 60 bloquées (tension incompatible), 102 simulations réussies, 0 faisable.
- Front de Pareto : 202 kg de LOX pour 8 438 kWh, ou 0 kg pour 2 789 kWh.

**Comment c'est vérifié (slide 2, si besoin) :**
- Le bloc écarte les mêmes modèles que le moteur de l'étude (vérifié par un test).
- Le bloc est testé dans un navigateur sur la vraie bibliothèque et une vraie étude : cases, compteur, nuage, tableau, bouton « Apply », lancement.
- Les études précédentes du scénario restent consultables dans une liste.

**Limites (une ligne chacune) :**
- Les réglages de l'étude sont ceux du dernier Run DES du scénario : il faut en avoir lancé un.
- Un seul modèle par type ; les nombres de rovers ne varient pas encore.
- Essayé dans le site en ligne le 29 décembre : la study tourne depuis la page, et « Apply » change bien les modèles de la Phase 0.

**Suite :** partie 4, la documentation.

**Fichiers (en petit, en bas) :** `ScenarioIndex.html` (section 5), `docs/TRADESPACE_PLAN.md`.
