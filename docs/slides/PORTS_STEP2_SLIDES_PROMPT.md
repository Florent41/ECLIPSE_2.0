# Prompt : slides de l'étape 2 (valeurs de port)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre étape du plan des ports (`docs/PORTS_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de l'étape ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec un exemple concret avant/après. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste : par exemple une usine avec ses ports, chaque port portant sa valeur (« Power in : 40–60 kW, 110–130 V »).
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide. Les trois lignes de soumission données plus bas peuvent être montrées telles quelles, comme exemple.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Ports plan · Step 2 of 7 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Les valeurs de l'exemple sont des valeurs de test, pas celles d'un vrai modèle : ne les présente pas comme les performances d'un système réel.

## Contexte (une phrase sur la slide au plus)

ECLIPSE vérifie que les modules d'une base lunaire (panneaux solaires, usine ISRU, rovers, dépôt de LOX…) peuvent fonctionner ensemble : les débits d'énergie, de régolithe et d'oxygène liquide (LOX) de chaque lien sont comparés (offre contre besoin). Les fournisseurs soumettent leurs modèles à une bibliothèque, qui contrôle chaque valeur (le « gatekeeper »). Depuis l'étape 1, chaque port a un type de flux (Power, LOX, Regolith). Le plan des ports compte 7 étapes ; celle-ci est la troisième réalisée, après la conversion d'unités (étape 3) et les types de flux (étape 1).

## Contenu de l'étape : 2 · Valeurs de port (faite le 27 décembre 2026)

**Problème avant :** un modèle de la bibliothèque ne pouvait rien dire de ses ports. Le débit d'un port était toujours calculé par une règle à partir des attributs du modèle, et un module sans règle (par exemple le besoin en énergie de l'usine ISRU) n'avait pas de débit du tout.

**Ce qui change :**
1. **À la soumission :** un fournisseur peut donner, pour chaque port, son débit et les propriétés de son flux (la tension pour un port Power), en valeur ou en plage min–max.
   Exemple (valeurs de test) :
   ```
   ISRU_PowerPortIn.rate,kW,40..60
   ISRU_PowerPortIn.voltage,V,110 to 130
   ISRU_RegolithPortIn.rate,t/h,1.2..1.6   → stocké en 1200–1600 kg/h
   ```
2. **Contrôle à l'entrée :** le gatekeeper refuse un port qui n'existe pas pour ce type de module, une propriété qui n'appartient pas au flux (une tension sur un port LOX), une unité incompatible (des kg/h sur un port Power) et une plage inversée (9..2). Il convertit l'unité dans celle du flux.
3. **Dans les vérifications de compatibilité :** un débit déclaré sur les ports remplace le débit calculé par la règle, côté serveur comme dans la page web.

**Comment ça marche (slide 2, si besoin) :**
- Offre d'un module = somme de ses ports de sortie pour ce flux ; besoin = somme de ses ports d'entrée.
- Le débit déclaré n'est utilisé que si tous ces ports en ont un ; sinon, la règle s'applique comme avant.
- Les ports entrée/sortie des rovers gardent la règle de transport, qui dépend de la distance parcourue.
- Les valeurs sont rangées avec le modèle, dans sa catégorie « Ports / Flows », visible dans le panneau Library de la page.

**Limites (une ligne chacune) :**
- La tension est stockée mais pas encore comparée entre les deux bouts d'un lien : ce sera l'étape 4.
- Aucun modèle de la bibliothèque n'a encore de valeurs de port : elles viendront avec les modèles de test du DoE (étape 7).
- Les valeurs de port ne changent pas la simulation : elles servent aux vérifications de compatibilité.

**Suite :** étape 4, la comparaison des plages (en dessous, au-dessus, plus large, plus étroite) et le blocage des liens impossibles (tensions qui ne se recouvrent pas, flux ou sens qui ne correspondent pas).

**Fichiers (en petit, en bas) :** `S24/library/gatekeeper.py`, `examples/submissions/README.md`.
