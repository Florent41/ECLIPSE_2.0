# Prompt : slides de l'étape 3 (conversion d'unités)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre étape du plan des ports (`docs/PORTS_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de l'étape ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec un exemple concret avant/après. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste : par exemple une flèche « soumis → gatekeeper → stocké ».
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Ports plan · Step 3 of 7 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous.

## Contexte (une phrase sur la slide au plus)

ECLIPSE vérifie que les modules d'une base lunaire (panneaux solaires, usine ISRU, rovers, dépôt de LOX…) peuvent fonctionner ensemble : les débits d'énergie, de régolithe et d'oxygène liquide (LOX) de chaque lien sont comparés (offre contre besoin). Les fournisseurs soumettent leurs modèles à une bibliothèque, qui contrôle chaque valeur (le « gatekeeper »). Le plan des ports compte 7 étapes ; celle-ci est la première réalisée.

## Contenu de l'étape : 3 · Conversion d'unités (faite le 27 décembre 2026)

**Problème avant :** une valeur soumise dans une autre unité que celle de la bibliothèque était refusée (par exemple une capacité de rover en tonnes au lieu de kg), et deux débits dans des unités différentes (W et kW) ne pouvaient pas être comparés.

**Ce qui change :**
1. **À la soumission :** une valeur dans une unité convertible est acceptée et stockée dans l'unité de la bibliothèque. La valeur et l'unité d'origine sont gardées (traçabilité).
   Exemple réel (essai du 27 décembre, un rover soumis) :
   | Soumis | Stocké |
   |---|---|
   | 3.5 t | 3500 kg |
   | 120000 Wh | 120 kWh |
   | 200 min/km | 3.33 h/km |
2. **Dans les vérifications de compatibilité :** les débits sont convertis avant d'être comparés ou additionnés (par exemple 60000 W de besoin comparés à 100 kW d'offre → compatible).
3. **Dans les exigences vérifiées après simulation :** le résultat est converti dans l'unité de l'exigence (par exemple une énergie en MJ comparée à une exigence en kWh).

**Comment ça marche (slide 2) :**
- Une seule table d'unités (kg, t, W, kW, kWh, h, km, %, V…), chacune avec un facteur et une dimension (masse, énergie, puissance…).
- Les unités composées sont lues : kWh/(kg·km), m², 1/°.
- Deux unités se convertissent si elles ont la même dimension. Sinon : refus à la soumission, ou vérification marquée « non évaluée ».
- La même table sert au calcul côté serveur et dans la page web : les deux donnent les mêmes résultats (vérifié par un test).

**Limites (une ligne chacune) :**
- Une unité illisible (« kWh/kg O₂ », « distance (unspecified) ») n'est acceptée que si elle est identique.
- Un pourcentage ne se convertit qu'en fraction, jamais en un autre rapport sans dimension.
- Les températures en °C ne sont pas converties.

**Suite :** étape 1, des types de flux (Power, LOX, Regolith) avec leur unité, pour typer les ports.

**Fichiers (en petit, en bas) :** `clean_database/library/units.json`, `S24/library/units.py`.
