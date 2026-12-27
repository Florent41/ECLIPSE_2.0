# Prompt : slides de l'étape 1 (types de flux)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre étape du plan des ports (`docs/PORTS_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de l'étape ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec un exemple concret avant/après. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste : par exemple deux modules reliés par un port, avec le type du flux écrit sur le lien.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide. Une seule ligne de SysML est permise, comme exemple (voir plus bas).
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Ports plan · Step 1 of 7 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous.

## Contexte (une phrase sur la slide au plus)

ECLIPSE vérifie que les modules d'une base lunaire (panneaux solaires, usine ISRU, rovers, dépôt de LOX…) peuvent fonctionner ensemble : les débits d'énergie, de régolithe et d'oxygène liquide (LOX) de chaque lien sont comparés (offre contre besoin). Les modules sont décrits dans un modèle SysML, et chaque module a des ports par lesquels passent ces flux. Le plan des ports compte 7 étapes ; celle-ci est la deuxième réalisée, après la conversion d'unités (étape 3).

## Contenu de l'étape : 1 · Types de flux (faite le 27 décembre 2026)

**Problème avant :** un port n'avait pas de type. Son flux (Power, LOX ou Regolith) et son sens étaient devinés à partir de son nom (`ISRU_LOXPortOut` → LOX, sortie). Un port mal nommé n'était pas reconnu, et rien ne disait dans quelle unité comparer ses débits.

**Idée :** le type d'un port, c'est son flux. On déclare les flux une seule fois, et chaque port en référence un.

**Les trois types de flux :**
| Flux | Unité des débits | Propriété que les deux bouts d'un lien doivent partager |
|---|---|---|
| Power | kW | tension (V) |
| LOX | kg/h | — |
| Regolith | kg/h | — |

**Avant / après dans le modèle SysML (l'exemple à montrer) :**
- Avant : `in item PowerIn;` (type deviné à partir du nom du port)
- Après : `in item PowerIn : Power;` (type déclaré)

**Ce qui change :**
1. Le template SysML du projet déclare les trois flux et ses 16 ports sont typés.
2. L'outil lit ce type et s'en sert pour vérifier les liens entre modules, côté serveur comme dans la page web.
3. Un port typé n'a plus besoin de suivre une convention de nom.
4. Les scénarios existants, non typés, marchent comme avant : le flux reste lu dans le nom du port.

**Comment ça marche (slide 2, si besoin) :**
- Une seule liste de flux, avec leur unité et leurs propriétés partagées, sert à la fois au modèle SysML, à la bibliothèque et à la page.
- Toutes les règles qui calculent un débit sont vérifiées par un test : elles sont bien dans l'unité de leur flux.
- Typer les ports ne change rien d'autre au modèle (vérifié par un test).

**Limites (une ligne chacune) :**
- La tension est déclarée mais pas encore comparée entre les deux bouts d'un lien : ce sera l'étape 4.
- Un port dont le type ne correspond pas à son lien n'est pas encore bloqué : étape 4 aussi.
- Les scénarios existants ne sont pas encore typés.

**Suite :** étape 2, des valeurs de port dans la bibliothèque (débit et tension min–max pour chaque modèle).

**Fichiers (en petit, en bas) :** `clean_database/library/flows.json`, `clean_database/sysml/ECLIPSE_Project.sysml`.
