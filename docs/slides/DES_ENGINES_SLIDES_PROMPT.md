# Prompt : slides sur les moteurs de simulation (DES)

Copier tout ce qui suit la ligne dans une conversation Claude. Source du contenu : `docs/DES_ENGINES.md`.

---

Fais une ou deux slides (16:9) qui expliquent les moteurs de simulation de notre projet. Elles seront montrées à l'équipe ECLIPSE (ingénieurs système, outil de conception d'une base lunaire) en réunion d'avancement, puis gardées comme trace. Une série de slides de ce type est faite pour chaque étape, avec le même style.

## Consignes

- **Simple, clair, minimaliste.** Un titre qui donne la réponse, peu de texte, beaucoup d'espace. Pas de paragraphe : des phrases courtes ou un schéma.
- **Slide 1 : deux moteurs côte à côte.** Deux colonnes de même taille :
  - à gauche, **ISRU engine** (en couleur d'accent pleine), marqué « default · validated » ; au centre de la colonne, la **chaîne en 4 boîtes reliées par des flèches** : Regolith rovers → ISRU plant → LOX rovers → Landing zone, avec sous la chaîne une bande « Power manager · battery · POWER FAILURE stops the run » ;
  - à droite, **Generic engine** (contour seulement), marqué « open · not yet used in a study » ; au centre, une boîte « scenario + equations » qui mène par une flèche à 6 petites boîtes de rôles : source, processor, storage, consumer, generator, transporter.
  - Une ligne au-dessus des deux colonnes : « The engine simulates the mission (SimPy, discrete events, hours); Run DES and every tradespace run call it; `engine.mode` picks one. »
  - Titre suggéré : « Two engines: one precise but fixed, one open but still permissive ».
- **Slide 2 (seulement si nécessaire) : l'objectif, et ce qui manque.** En haut, la phrase objectif (voir le contenu). En dessous, un **tableau de 8 lignes à deux colonnes** : « Today » / « Needed ». Les 8 lignes sont toutes à faire ; mets la colonne « Needed » en couleur d'accent.
- Pas de détails de code : au plus un ou deux noms de fichiers, en petit, en bas de slide.
- Langue des slides : anglais (langue de travail de l'équipe).
- Style sobre : fond clair, une seule couleur d'accent, une police sans empattement. Pas d'icônes décoratives ni de dégradés.
- Petit bandeau en haut ou en bas de chaque slide : « Simulation engines (DES) ».
- N'invente aucun chiffre ni aucune capacité : utilise seulement le contenu ci-dessous. Ce qui n'a pas été essayé doit rester présenté comme non essayé.

## Contexte (une phrase sur la slide au plus)

ECLIPSE simule une base lunaire : le « moteur » est le programme qui fait tourner cette simulation à partir des modules placés, de leurs valeurs (modèles de la bibliothèque), des routes et des réglages, et qui rend les indicateurs (MoEs).

## Contenu

**Le moteur ISRU (slide 1, gauche) :**
- simulation d'une usine qui produit de l'oxygène liquide (LOX) à partir du régolithe ; s'appuie sur un article PNAS (doi 10.1073/pnas.2306146122) ;
- chaîne : les rovers de régolithe vont vers l'usine la moins remplie ; l'usine traite par lots (LOX = rendement × masse de régolithe ; durée = masse ÷ débit) ; les rovers de LOX partent quand le stock atteint un seuil ; le LOX arrive à la zone d'atterrissage ou à un dépôt ;
- énergie : à chaque pas, solaire + batterie contre la demande de tous les modules ; quand la batterie ne suffit plus, la simulation s'arrête (POWER FAILURE) — c'est ce qui a arrêté 54 simulations de l'étude ISRU_Mission ;
- indicateurs : LOX produit, LOX livré, demande totale d'énergie, énergie par module ;
- limites : une classe de code par type de module (ne connaît pas un nouveau type) ; un seul modèle par type ; simulations l'une après l'autre.

**Le moteur générique (slide 1, droite) :**
- ne connaît aucun module à l'avance : il compile le scénario (modules, liens, routes, équations de la phase « SysML Interfaces and Equations ») en processus de simulation ;
- chaque module a un rôle : source, processor, storage, consumer, generator, transporter (rover) ;
- un modèle différent par instance de module ;
- indicateurs : ressource transportée, ressource livrée, demande et production d'énergie, énergie non servie, distance, trajets ;
- aucune étude tradespace n'a encore tourné sur ce moteur.

**Objectif (slide 2, en haut) :** le moteur général doit simuler n'importe quelle chaîne qui a un sens physique et qui est réalisable (exemple : glace d'eau → électrolyse → H₂ et O₂ → liquéfaction → stockage), et la simuler précisément : conservation de la masse et de l'énergie, capacités, débits et durées, effets des manques, règles de pilotage.

**Ce qui manque (slide 2, tableau Today / Needed) :**
1. Conservation : aucun contrôle / vérifier le bilan de masse des équations.
2. Plusieurs entrées : chaque arrivée est traitée seule / recettes (attendre H₂ et O₂ dans la bonne proportion).
3. Capacités : stocks illimités, sources inépuisables / capacités des modèles, gisements finis.
4. Manque d'énergie : compté mais sans effet / arrêter ou ralentir les modules, par priorité.
5. Pilotage du transport : prend tout ce qui est disponible / seuils, priorités, destination la moins remplie.
6. Flux sans rover : seulement l'énergie, un seul réseau / liens continus (canalisations), plusieurs réseaux.
7. Indicateurs : totaux toutes ressources / un indicateur par flux, utilisable comme critère du tradespace.
8. Validation : jamais comparé / rejouer ISRU_Mission et comparer au moteur ISRU.

**Non essayé (une ligne, en petit) :** étude tradespace sur le moteur générique ; comparaison des deux moteurs sur ISRU_Mission.

**Fichiers (en petit, en bas) :** `docs/DES_ENGINES.md`.
