# Prompt : slides de l'étape g, partie 2 (l'étude lancée sur GitHub Actions)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre partie de l'étape g (`docs/TRADESPACE_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de la partie ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec les chiffres de l'étude lancée en ligne. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste. Ici, le schéma central est un **circuit en 4 boîtes reliées par des flèches** : Page (requête) → Dépôt GitHub (fichier de requête) → GitHub Actions (un seul job : toutes les simulations) → Dépôt (résultat `study.json`, relu par la page). Sous la boîte GitHub Actions, le chiffre clé : 270 simulations en 12,5 s.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Tradespace (step g) · Part 2 of 4 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Une partie des modèles sont **fictifs** (15 modèles de test, pas des produits réels) : dis-le sur la slide. Les chiffres viennent d'un essai sur une branche de test (`page-test`), avec les réglages du dernier Run DES de ce scénario de test : présente-les comme un essai technique, pas comme un résultat de référence.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire (DES) avec un modèle de la bibliothèque par type de module. La partie 1 de l'étape g a créé le moteur qui essaie toutes les combinaisons de modèles, mais seulement en ligne de commande, sur un ordinateur. L'étape g compte 4 parties ; celle-ci est la deuxième.

## Contenu de la partie : g.2 · Étude lancée sur GitHub Actions (faite le 29 décembre 2026)

**Problème avant :** l'étude ne tournait qu'en local, en ligne de commande. L'équipe ne pouvait pas la lancer depuis le site.

**Ce qui change :** une étude peut être demandée depuis le site et tourne sur GitHub Actions, comme Run DES. Toutes les simulations se font dans un seul job (pas un job par combinaison).

**Le circuit (une ligne par étape) :**
1. La page écrit une requête dans le dépôt (le scénario ; en option : les modèles retenus, les critères, le nombre maximal de simulations).
2. Elle lance le workflow avec le seul identifiant de la requête.
3. Le workflow fait toute l'étude, avec par défaut les réglages du dernier Run DES du scénario.
4. Il écrit le résultat (`study.json`) et une réponse courte que la page relit. Il répond toujours, même à une requête invalide (avec la raison).

**Essai en ligne (branche de test, scénario de test, 25 modèles de la bibliothèque) :**
| | |
|---|---|
| Combinaisons | 1 344 |
| Après les exigences statiques | 270 |
| Simulées, en un seul job | 270 en **12,5 s** |
| Arrêtées (panne d'énergie) | 30 |
| Réussies | 240 |
| Faisables | 0 |

**Ce que l'essai a appris :**
- Le scénario de test n'avait aucun module placé (Urban Planning) : la compatibilité ne pouvait pas être vérifiée, et le panneau incompatible PB-300 a été simulé comme les autres (la simulation ne modélise pas la tension). L'étude le signale maintenant par un avertissement, comme Run DES.
- Comme en local, aucune combinaison ne respecte toutes les exigences de résultat.

**Comment c'est fait (slide 2, si besoin) :**
- Même principe que la soumission d'un modèle à la bibliothèque : requête déposée dans le dépôt, puis workflow lancé avec son identifiant (les paramètres d'un lancement GitHub sont trop limités pour une requête complète).
- Rien n'est écrit dans le scénario : chaque simulation tourne sur une copie jetable.
- Les simulations déjà calculées pour ce scénario sont relues depuis un cache.

**Limites (une ligne chacune) :**
- Pas encore de bouton dans la page : l'essai a été lancé à la main (partie 3).
- Au plus 5 000 simulations par étude.

**Suite :** partie 3, un bloc « Tradespace study » dans la page (choix des modèles, bouton « Run study », nuage de points avec le front de Pareto, tableau, bouton pour appliquer une combinaison) ; partie 4, la documentation.

**Fichiers (en petit, en bas) :** `.github/workflows/run_tradespace.yml`, `S24/tradespace/request.py`.
