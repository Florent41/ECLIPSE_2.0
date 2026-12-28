# Prompt : slides de l'étape 6 (liens inférés)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre étape du plan des ports (`docs/PORTS_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de l'étape ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec un exemple concret. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste. Ici : quelques modules en boîtes, les liens existants en traits pleins, un port d'entrée sans lien marqué d'un petit cercle vide, et le lien proposé en pointillés vers les fournisseurs possibles.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Ports plan · Step 6 of 7 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous.

## Contexte (une phrase sur la slide au plus)

ECLIPSE vérifie que les modules d'une base lunaire (panneaux solaires, usine ISRU, excavation, rovers, dépôt de LOX…) peuvent fonctionner ensemble, lien par lien. Chaque module a des ports typés par leur flux (Power, LOX, Regolith), en entrée ou en sortie. L'énergie passe par des liens directs ; le régolithe et le LOX sont transportés par des rovers, sur des routes tracées dans la page web. Le plan des ports compte 7 étapes ; celle-ci est la cinquième réalisée, après les étapes 3, 1, 2 et 4.

## Contenu de l'étape : 6 · Liens inférés (faite le 27 décembre 2026)

**Problème avant :** l'outil ne vérifiait que les liens tracés. Un module dont un port d'entrée n'était relié à rien (une usine sans alimentation, sans route de régolithe…) passait inaperçu.

**Ce qui change :** un port d'entrée qu'aucun lien n'alimente est signalé « Not connected », avec une suggestion :
- les **fournisseurs possibles** : les autres modules placés qui ont un port de sortie de ce flux ;
- le **type de rover** qui transporte ce flux, s'il y en a un.

**Exemple (essai sur une copie de la mission de référence, dont on a retiré deux liens) :**
- Excavation sans lien d'énergie → « Not connected » ; possible supplier : SolarPowerSystem.
- Usine ISRU n° 2 sans route de régolithe → « Not connected » ; possible suppliers : les modules d'excavation ; carried by RegolithRover.

**Ce que ça ne fait pas :** aucun lien n'est ajouté automatiquement. C'est l'utilisateur qui trace le lien : l'outil signale et propose.

**Comment ça marche (slide 2, si besoin) :**
- Seuls les ports d'entrée comptent : un module peut produire sans que toute sa production soit consommée.
- Les ports des rovers (entrée et sortie à la fois) ne comptent pas : ils transportent le flux sans le consommer.
- Un fournisseur n'est proposé que s'il peut vraiment servir ce module : un panneau solaire dont les sorties sont réservées à d'autres types de modules n'est pas proposé.
- C'est un signalement, pas un blocage : la simulation reste possible (le scénario peut être en cours de construction).
- Même vérification côté serveur et dans la page web, vérifiée par un test.

**Limites (une ligne chacune) :**
- La mission de référence (ISRU_Mission) n'a aucun port sans lien : rien ne change pour elle.
- Le moteur de simulation générique n'affiche pas encore ce signalement.

**Suite :** étape 5, la propagation des débits (une usine qui manque de régolithe produit moins de LOX), puis étape 7, les essais avec les modèles de test du DoE.

**Fichiers (en petit, en bas) :** `S24/library/compatibility.py`, `ScenarioIndex.html`.
