# Prompt : slides de l'étape 5 (propagation des débits)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre étape du plan des ports (`docs/PORTS_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de l'étape ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec l'exemple chiffré avant/après. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste. Ici, le schéma central est la **chaîne** : Excavation → rover régolithe → Usine ISRU → rover LOX → Dépôt, avec le débit écrit sur chaque flèche, et le chiffre de LOX « avant » barré à côté du chiffre « après ».
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Ports plan · Step 5 of 7 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Les chiffres de l'exemple viennent de la vérification de compatibilité (débits estimés à partir des modèles), pas de la simulation : ne les présente pas comme des résultats de simulation.

## Contexte (une phrase sur la slide au plus)

ECLIPSE vérifie que les modules d'une base lunaire peuvent fonctionner ensemble, lien par lien, en comparant l'offre et le besoin de chaque flux (énergie, régolithe, oxygène liquide ou LOX). Le régolithe et le LOX sont transportés par des rovers, sur des routes. Le plan des ports compte 7 étapes ; celle-ci est la sixième réalisée (après les étapes 3, 1, 2, 4 et 6).

## Contenu de l'étape : 5 · Propagation des débits (faite le 28 décembre 2026)

**Problème avant :** chaque lien était vérifié seul. Une usine ISRU qui reçoit très peu de régolithe était quand même comptée à pleine production de LOX sur sa route LOX : le transport de LOX était vérifié contre une production qui ne peut pas avoir lieu.

**Ce qui change :** un manque se propage le long de la chaîne. Une usine qui manque de régolithe produit moins de LOX, et ses routes LOX sont vérifiées contre ce qu'elle peut réellement produire.

**Règle (une ligne) :** LOX produit ≤ régolithe reçu × rendement de conversion de l'usine.

**Exemple réel, mission de référence ISRU_Mission (usine n° 1) :**
| | Avant | Après |
|---|---|---|
| Régolithe reçu par l'usine | 96,3 kg/h (pour un besoin de 1 600 kg/h) | inchangé |
| LOX pris en compte sur la route LOX | 4,04 kg/h (pleine production) | **0,24 kg/h** |

Même effet sur l'usine n° 2 : 102,25 kg/h de régolithe reçu, LOX ramené de 4,04 à 0,26 kg/h.

**Comment ça marche (slide 2, si besoin) :**
- Le régolithe reçu est la somme de ce qu'apportent les routes de l'usine.
- Chaque route apporte le plus petit de deux débits : ce que le rover peut transporter, et ce que la source peut fournir.
- La source peut elle-même être plafonnée de la même façon : le calcul suit toute la chaîne.
- Le message de la vérification montre le plafond et la valeur d'origine, par exemple « limited by the Regolith received (96.3 kg/h): 0.24 kg/h instead of 4.04 kg/h ».
- La règle est écrite dans un fichier de règles, pas dans le code : d'autres modules pourront en avoir une.
- Même calcul côté serveur et dans la page web, vérifié par un test.

**Limites (une ligne chacune) :**
- Un manque d'énergie ne se propage pas encore : les liens d'énergie sont vérifiés en bloc (offre totale contre besoin total).
- Une usine sans aucune route de régolithe n'est pas plafonnée : elle est signalée « Not connected » (étape 6).
- Sur la mission de référence, les statuts ne changent pas ; seuls les chiffres vérifiés changent.

**Suite :** étape 7, les essais avec les modèles de test du DoE (valeurs de port, dont un modèle exprès incompatible) et un essai dans la page.

**Fichiers (en petit, en bas) :** `clean_database/library/flow_rates.json`, `S24/library/compatibility.py`.
