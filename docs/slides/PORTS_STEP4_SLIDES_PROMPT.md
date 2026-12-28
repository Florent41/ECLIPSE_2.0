# Prompt : slides de l'étape 4 (comparaison des plages et blocages)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre étape du plan des ports (`docs/PORTS_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de l'étape ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec un exemple concret. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste. Ici, le schéma central est celui des **six positions d'une plage A par rapport à une plage B** : une barre horizontale B, et six barres A placées dessous (en dessous, au-dessus, chevauche par le bas, chevauche par le haut, plus large, plus étroite), chacune avec son nom et son verdict.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés. Pour les verdicts, trois marques discrètes suffisent (par exemple : coche, point d'interrogation, croix).
- Petit bandeau en haut ou en bas de chaque slide : « Ports plan · Step 4 of 7 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Les tensions de l'exemple sont des valeurs de test, pas celles de vrais modèles : ne les présente pas comme les performances d'un système réel.

## Contexte (une phrase sur la slide au plus)

ECLIPSE vérifie que les modules d'une base lunaire (panneaux solaires, usine ISRU, rovers, dépôt de LOX…) peuvent fonctionner ensemble, lien par lien. Depuis les étapes précédentes, les unités se convertissent (étape 3), chaque port a un type de flux, Power, LOX ou Regolith (étape 1), et un modèle peut déclarer des valeurs sur ses ports, en valeur ou en plage min–max, par exemple une tension de 110–130 V (étape 2). Le plan des ports compte 7 étapes ; celle-ci est la quatrième réalisée.

## Contenu de l'étape : 4 · Comparaison des plages et blocages (faite le 27 décembre 2026)

**Règle de conception (rappel, une ligne) :** on **bloque** un lien qui ne peut pas exister physiquement ; on **signale** un écart de performance, que la simulation mesure.

**1. Six positions d'une plage A (offre) par rapport à une plage B (besoin) :**
| Position | Débit (A = offre, B = besoin) | Tension (A = ce que donne le fournisseur, B = ce qu'accepte le consommateur) |
|---|---|---|
| En dessous (below) | insuffisant (signalé) | **bloqué** |
| Au-dessus (above) | suffisant | **bloqué** |
| Chevauche par le bas (overlaps low) | incertain | incertain |
| Chevauche par le haut (overlaps high) | incertain (le minimum de l'offre est sous le maximum du besoin) | incertain |
| Plus large (contains) | incertain (le minimum de l'offre est sous le maximum du besoin) | incertain (la tension peut sortir de la tolérance) |
| Plus étroite (inside) | incertain | **compatible** (la tension reste dans la tolérance) |

Pour un débit, l'offre est suffisante dès que son minimum atteint le maximum du besoin, et surdimensionnée à partir de 2 fois le besoin. Pour une tension, la plage du fournisseur (les tensions que le bus peut prendre) doit rester dans celle du consommateur (les tensions qu'il tolère), comme dans une spécification d'interface électrique.

**2. Exemple (valeurs de test) :** un panneau solaire donne 100–140 V.
- Usine ISRU, tolère 90–150 V → compatible (la tension du fournisseur reste dans la tolérance).
- Zone d'atterrissage, tolère 120–160 V → incertain (la tension peut descendre sous 120 V).
- Habitat, tolère 200–240 V → **bloqué** (aucun recouvrement).

**3. Nouveau statut bloquant « mismatch » (incompatible)**, en plus du « port manquant » qui existait déjà :
- un port porte un autre flux que le lien (par exemple un lien LOX branché sur deux ports Power) ;
- un port va dans le mauvais sens (une sortie utilisée comme entrée) ;
- deux plages de tension sans recouvrement.

**Effet :** dans la page web, le badge affiche « Incompatible: blocks Run DES » et la simulation est refusée ; la simulation lancée directement s'arrête aussi. Le futur plan d'expériences (DoE) pourra écarter ces combinaisons avant de les simuler.

**Comment ça marche (slide 2, si besoin) :**
- La même comparaison est faite côté serveur et dans la page web ; un test vérifie qu'elles donnent les mêmes résultats.
- Pour un débit incertain, le message dit maintenant la position (par exemple « supply range inside the need range »).
- La tension n'est comparée que si les deux bouts du lien la déclarent.
- Sur la mission de référence (ISRU_Mission), aucun lien n'est bloqué : rien ne change pour elle.

**Limites (une ligne chacune) :**
- Seule la tension est comparée pour l'instant (pas de pression ni de température).
- Les routes de rover n'ont pas de comparaison de tension.
- Les modèles de la bibliothèque n'ont pas encore de valeurs de port : la tension sera testée en vrai avec les modèles du DoE (étape 7).

**Suite :** étape 6, les liens inférés (un port d'entrée relié à rien est signalé, avec les fournisseurs possibles).

**Fichiers (en petit, en bas) :** `S24/library/compatibility.py`, `ScenarioIndex.html`.
