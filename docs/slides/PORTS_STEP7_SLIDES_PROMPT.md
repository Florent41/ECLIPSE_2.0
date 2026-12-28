# Prompt : slides de l'étape 7 (tests avec les modèles du DoE)

Copier tout ce qui suit la ligne dans une conversation Claude. Pour une autre étape du plan des ports (`docs/PORTS_PLAN.md`), copier ce fichier et remplacer seulement la partie « Contenu de l'étape ».

---

Fais une ou deux slides (16:9) sur une étape de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui dit le résultat, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : ce qui change**, avec l'exemple chiffré avant/après. **Slide 2 (seulement si nécessaire) : comment ça marche et ses limites.** Si tout tient sur une slide, n'en fais qu'une.
- Un petit schéma vaut mieux qu'une liste. Ici, le schéma central est une **grille** : les 3 panneaux solaires en lignes, les 3 usines × 2 habitats en colonnes, chaque case colorée (vert compatible, orange incertain, rouge bloqué). À défaut, trois barres de tension sur un même axe en volts : les plages des panneaux et celles acceptées par les consommateurs.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Ports plan · Step 7 of 7 ».
- N'invente aucun chiffre ni aucune fonctionnalité : utilise seulement le contenu ci-dessous. Les modèles du DoE sont **fictifs** (des modèles de test, pas des produits réels) : dis-le sur la slide. Les verdicts viennent de la vérification de compatibilité, pas de la simulation.

## Contexte (une phrase sur la slide au plus)

ECLIPSE vérifie que les modules d'une base lunaire peuvent fonctionner ensemble, lien par lien, avant de lancer la simulation (Run DES). Un DoE (plan d'expériences) essaie toutes les combinaisons de modèles de la bibliothèque. Le plan des ports compte 7 étapes ; celle-ci est la dernière (après les étapes 3, 1, 2, 4, 6 et 5).

## Contenu de l'étape : 7 · Tests avec les modèles du DoE (faite le 28 décembre 2026)

**Problème avant :** les étapes 1 à 6 permettaient de déclarer des valeurs sur les ports et de les comparer, mais aucun modèle n'en avait. Rien ne montrait que le blocage d'une combinaison incompatible marchait sur des modèles réalistes.

**Ce qui change :** les 15 modèles fictifs du DoE ont maintenant des valeurs de port, dont un panneau solaire incompatible exprès. La vérification écarte automatiquement les combinaisons qui ne peuvent pas fonctionner, avant toute simulation.

**Règle (rappel, une ligne) :** la tension que le panneau peut délivrer doit rester dans la plage que le consommateur accepte ; si elle peut en sortir → incertain ; si les plages ne se touchent pas → bloqué.

**Valeurs de port des modèles :**
| Modèle | Valeur |
|---|---|
| Panneau HL-80 | bus 118–122 V |
| Panneau HL-150 | bus 115–125 V |
| Panneau PB-300 | bus 270–290 V (incompatible exprès) |
| Usine IX-1200 | accepte 110–130 V, consomme 30–45 kW |
| Usine IX-2400 | accepte 112–128 V, consomme 60–80 kW |
| Usine OF-3200 | accepte 117–123 V, consomme 90–120 kW |
| Habitat H-2 | accepte 110–130 V |
| Habitat RD-8 | accepte 100–140 V |

**Résultat sur la mission de référence ISRU_Mission (18 combinaisons panneau × usine × habitat) :**
- 6 bloquées : toutes celles avec PB-300 (Run DES refusé) ;
- 2 incertaines : HL-150 avec OF-3200 (115–125 V peut sortir de 117–123 V), avec l'un ou l'autre habitat ;
- 10 compatibles.

**Comment c'est vérifié (slide 2, si besoin) :**
- Les 15 modèles passent le contrôle d'entrée de la bibliothèque, valeurs de port comprises.
- Un test les range dans une copie de la bibliothèque et vérifie les 18 combinaisons sur la mission de référence.
- La puissance déclarée par l'usine entre dans la vérification de l'énergie fournie.
- La page web donne les mêmes verdicts que le serveur (vérifié par un test dans un navigateur).

**Limites (une ligne chacune) :**
- Les modèles du DoE ne sont pas encore rangés dans la vraie bibliothèque : seulement dans le test.
- Le DoE lui-même (lancer les simulations sur toutes les combinaisons) reste à faire ; cette étape prépare le tri des combinaisons.

**Bilan du plan des ports (une ligne, en bas de slide 1 ou 2) :** 7 étapes sur 7 faites : conversion d'unités, types de flux, valeurs de port, comparaison des plages, liens manquants signalés, propagation, tests DoE.

**Fichiers (en petit, en bas) :** `tools/make_doe_submissions.py`, `tests/test_library_doe_ports.py`.
