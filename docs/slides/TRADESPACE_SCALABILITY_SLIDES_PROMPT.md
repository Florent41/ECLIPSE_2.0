# Prompt : slides sur la scalabilité des ports et de l'étude tradespace

Copier tout ce qui suit la ligne dans une conversation Claude. Source du contenu : `docs/TRADESPACE_SCALABILITY.md`.

---

Fais une ou deux slides (16:9) qui répondent à une question de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui donne la réponse, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : la réponse, en trois couches.** Le visuel central est une **pile de trois bandes horizontales**, de bas en haut :
  1. **Generic logic** (en couleur d'accent pleine) : marquée « ready » ;
  2. **Data** (contour seulement) : marquée « add files » ;
  3. **Simulation engine** (contour en pointillés) : marquée « ISRU only ».
  Chaque bande porte 3 ou 4 mots-clés (voir le contenu). Titre suggéré : « The method scales; the data and the engine are still ISRU_Mission's ».
- **Slide 2 (seulement si nécessaire) : la taille de l'espace, et les prochaines étapes.** À gauche, un **petit graphique en barres, échelle logarithmique**, du nombre de combinaisons : 216 (aujourd'hui), 864 (deux rovers de régolithe de modèles différents), environ 1 000 000 (10 types à 4 modèles). Une ligne horizontale à 2 000 marquée « sampled above », une autre à 5 000 marquée « page limit (~40 min) ». À droite, les 4 prochaines étapes numérotées, une ligne chacune.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Tradespace (step g) · Scalability ».
- N'invente aucun chiffre ni aucune capacité : utilise seulement le contenu ci-dessous. Ce qui n'a pas été essayé doit rester présenté comme non essayé.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire (DES) avec un modèle de la bibliothèque par type de module. Nous avons ajouté la vérification des ports entre modules et une étude qui essaie toutes les combinaisons de modèles. Question : est-ce que cela marche pour n'importe quel scénario du lunar spaceport, avec toute architecture et tous les modules ?

## Contenu

**Réponse courte :** la méthode est générique ; les données et le moteur de simulation sont encore ceux de la mission de référence (ISRU_Mission). Un module ou un flux du même genre s'ajoute surtout avec des données ; une architecture vraiment différente bute sur le moteur ISRU ; une étude avec beaucoup de types bute sur le nombre de combinaisons.

**Couche 1 · Generic logic (prête) :**
- l'étude : modèles par type de module, combinaisons, Pareto, cache, faisabilité ; aucun nom de module dans le code ;
- les règles des ports : comparaison d'intervalles, liens impossibles, entrées non alimentées, propagation le long des routes ;
- les exigences de la forme « attribut opérateur nombre », sur n'importe quel type ;
- la conversion d'unités.

**Couche 2 · Data (à compléter par fichiers) :**
- flux : aujourd'hui Power, LOX, Regolith ; ajouter Water, Heat, Data… ;
- règles de débit : 6 types ; une règle par nouveau type ;
- schémas de la bibliothèque : 8 types, recopiés d'un classeur ; à terme générés depuis le template SysML ;
- correspondance exigence → sortie : moteur ISRU seulement, 7 entrées.

**Couche 3 · Simulation engine (ISRU seulement) :**
- les études tournent sur le moteur ISRU, qui ne connaît que ses modules (usines, rovers, solaire, habitat, dépôt, zone d'atterrissage) ;
- un moteur générique existe et Run DES sait le lancer, mais **aucune étude n'a encore tourné dessus** ;
- les valeurs des modèles passent au moteur type par type ;
- un seul modèle par type de module dans un scénario.

**Taille de l'espace (slide 2) :**
- le nombre de combinaisons est le produit du nombre de modèles par type : 216 aujourd'hui ; 864 avec deux rovers de régolithe de modèles différents ; environ 1 000 000 avec 10 types à 4 modèles ;
- au-delà de 2 000 : échantillon aléatoire de 2 000, sans garantie de trouver le vrai front de Pareto ;
- environ 0,05 s par simulation aujourd'hui, une à la fois ; la page plafonne une étude à 5 000 simulations (environ 40 min).

**Prochaines étapes (slide 2, une ligne chacune) :**
1. Une étude sur le moteur générique, avec un petit scénario non-ISRU : le vrai test de généralité.
2. Schémas et flux générés depuis le template SysML (en attente du format du template).
3. Un modèle par module, et non plus par type.
4. Grands espaces : simulations en parallèle, plan plus économe (hypercube latin) ou recherche guidée (algorithme génétique), élagage plus fort avant de simuler.

**Non essayé (une ligne, en petit) :** étude sur le moteur générique ; temps de simulation sur une base plus grande.

**Fichiers (en petit, en bas) :** `docs/TRADESPACE_SCALABILITY.md`.
