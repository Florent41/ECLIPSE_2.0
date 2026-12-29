# Les moteurs de simulation (DES) d'ECLIPSE

*29 décembre 2026, branche `florent-tradespace`.*

## 1. Qu'est-ce que « le moteur » ?

Le moteur est **le programme qui simule la mission**. C'est lui que lance Run DES, et c'est lui que l'étude tradespace relance pour chaque combinaison de modèles.

- **Entrées :** les modules placés, leurs valeurs (venues des modèles de la bibliothèque), les liens, les routes et les réglages de la section 5 (durée, pas de temps, rovers).
- **Sortie :** `des_results.json`, avec les indicateurs (MoEs), l'état de chaque module et un journal horaire.

C'est une **simulation à événements discrets** (DES, *discrete event simulation*) écrite avec la bibliothèque Python SimPy. Elle saute d'un événement au suivant : un rover arrive, un lot est traité, la batterie est vérifiée… Le temps est compté en heures, sur la durée de mission.

ECLIPSE a **deux moteurs**. Le réglage `engine.mode` du scénario choisit lequel tourne : `isru` par défaut, ou `generic` ([scenario_runner.py](../S24/DES_pipeline_version/scenario_runner.py)).

## 2. Le moteur ISRU

Fichier : [ISRU_DES_Model_V5_2_PV.py](../S24/DES_pipeline_version/ISRU_DES_Model_V5_2_PV.py). C'est le moteur par défaut et le seul validé.

L'en-tête du fichier le décrit comme la simulation d'une usine ISRU (*In-Situ Resource Utilization* : produire de l'oxygène liquide, le LOX, à partir du sol lunaire). Il s'appuie sur un article de PNAS (doi 10.1073/pnas.2306146122). Il a été complété ensuite avec l'énergie, l'habitat, les communications, les rovers et la zone d'atterrissage.

### 2.1 La chaîne simulée

1. **Excavation → rovers de régolithe.** À intervalle régulier (le « Regolith dispatch check interval »), un contrôleur décide s'il faut envoyer une charge. Le rover va vers l'usine la moins remplie.
   - Temps de trajet : il dépend de la distance de la route, de la vitesse et de la pente.
   - Énergie : elle dépend de la distance et de la charge.
2. **Usine ISRU.** Elle traite le régolithe par lots :
   - LOX produit = rendement de conversion × masse de régolithe ;
   - durée du lot = masse ÷ débit de traitement (`processingRate`, kg/h) ;
   - le traitement et le stockage du LOX consomment de l'énergie.
3. **Rovers de LOX.** Quand le stock d'une usine atteint le seuil de transport, ils emportent le LOX vers la zone d'atterrissage ou un dépôt. C'est le « LOX livré ».
4. **Énergie.** À chaque pas de gestion, un gestionnaire compare la production solaire et la batterie à la demande de tous les modules :
   - un surplus charge la batterie ;
   - un déficit la vide ;
   - quand la batterie ne suffit plus, la simulation s'arrête (« POWER FAILURE »). Ce sont les 54 simulations arrêtées de l'étude ISRU_Mission.

### 2.2 Indicateurs

| Indicateur | Calcul |
|---|---|
| `Total_LOX_Produced_kg` | somme du LOX produit par les usines |
| `Total_LOX_Delivered_kg` | LOX stocké à la zone d'atterrissage + dans les dépôts |
| `Total_System_Demand_kWh` | somme de la demande vue par le gestionnaire d'énergie |

Il y a aussi le régolithe reçu, l'énergie de chaque module, les distances et l'état de la batterie.

### 2.3 Limites

- Les modules et leurs interactions sont **écrits dans le code**, avec une classe Python par type : ISRUPlant, LunarRover, SolarPowerSystem, HabitationModule, CommunicationModule, LandingLaunchZone… Le moteur ne connaît pas un type qu'il n'a pas déjà, comme un module de recyclage d'eau.
- Il charge **un fichier de valeurs par type**, d'où la limite d'un seul modèle par type.
- Il écrit des fichiers de sortie à nom fixe, donc les simulations tournent l'une après l'autre.

## 3. Le moteur générique

Fichier : [generic_scenario.py](../S24/DES_pipeline_version/generic_scenario.py).

Il ne connaît aucun module à l'avance. Il **compile la description du scénario en processus SimPy** à partir de trois éléments :

- les modules placés et leurs valeurs ;
- les liens et les routes ;
- les **équations** saisies dans la phase 3 de la 4.2 (« SysML Interfaces and Equations »).

Il accepte un modèle différent par instance de module. Aucune étude tradespace n'a encore tourné sur ce moteur.

### 3.1 Ce qu'il sait faire aujourd'hui

Chaque module reçoit un **rôle**, donné par l'utilisateur ou déduit de ses liens :

| Rôle | Comportement |
|---|---|
| `source` | fournit une ressource à la demande, sans limite de stock, selon ses équations (`<Flux>Out`, `ProcessingTime`, `EnergyConsumed`) |
| `processor` | met chaque arrivée en file, la transforme selon ses équations (sorties `<Flux>Out`, durée, énergie) et stocke le produit |
| `storage` | reçoit et stocke, avec éventuellement une équation `<Flux>Stored` |
| `consumer` | consomme de l'énergie (`PowerIn`) |
| `generator` | produit de l'énergie (`PowerOut`, `EnergyGenerated` ou `powerOutput`) ; ses `batteryCapacity` forment la batterie |
| `transporter` | un rover qui parcourt des routes |

- **Transport :** chaque rover parcourt ses routes à tour de rôle. Il prend dans la source ce qui est disponible (jusqu'à sa capacité), fait le trajet (équation `TravelTime`, sinon distance × heures/km), livre, puis revient.
- **Énergie :** à chaque pas, la production des générateurs est comparée à la demande continue (moyenne, profil horaire ou équation) plus la demande des événements. Un surplus charge la batterie ; un déficit la vide, puis est compté comme **énergie non servie** (`Unserved_Energy_kWh`).
- **Indicateurs :** `Total_Resource_Transported`, `Total_Resource_Delivered_To_Terminals`, `Total_System_Demand_kWh`, `Total_Energy_Generated_kWh`, `Unserved_Energy_kWh`, `Total_Transport_Distance_km`, et le nombre de trajets par rover.

## 4. L'objectif : simuler une chaîne quelconque mais précise

Le moteur général doit pouvoir modéliser et simuler **n'importe quelle chaîne qui a un sens physique et qui est réalisable**, pas seulement la chaîne régolithe → LOX. Exemples :

- de la glace d'eau, extraite dans un cratère, électrolysée en H₂ et O₂, puis liquéfiée et stockée ;
- un recyclage de l'eau et de l'air de l'habitat ;
- une production d'énergie mixte (solaire et nucléaire) avec stockage.

« **Précise** » veut dire que la simulation respecte ce qui contraint une vraie chaîne :

1. **la conservation** de la masse et de l'énergie à chaque transformation ;
2. **les capacités** : un stock ne déborde pas, un rover ne porte pas plus que sa charge utile ;
3. **les débits et les durées** : un module ne traite pas plus vite que son débit ;
4. **les conséquences des manques** : un module privé d'énergie ou d'entrée s'arrête ou ralentit ;
5. **les règles de pilotage** : seuils de départ, priorités, choix de destination.

Le moteur générique a déjà la bonne forme : des rôles génériques plus des équations par module. Mais il ne garantit pas encore ces cinq points.

## 5. Ce qui manque au moteur générique pour y arriver

Constaté dans le code au 29 décembre :

| Point | Aujourd'hui | À faire |
|---|---|---|
| Conservation | rien ne vérifie que les sorties d'un `processor` sont cohérentes avec ses entrées | contrôler le bilan de masse des équations (sorties ≤ entrées, pertes déclarées) |
| Plusieurs entrées | un `processor` traite chaque arrivée seule ; il ne peut pas attendre H₂ **et** O₂ pour produire de l'eau | des recettes : attendre chaque entrée dans la bonne proportion avant de lancer un lot |
| Capacités | les stocks sont illimités (`capacity=inf`) et les sources inépuisables | utiliser la capacité des modèles ; donner un gisement fini aux sources |
| Manque d'énergie | le déficit est compté mais n'a **aucun effet** : les modules continuent | arrêter ou ralentir les modules non servis, selon une priorité (l'habitat d'abord) |
| Pilotage du transport | le rover prend tout ce qui est disponible, route après route | seuils de départ, priorités, choix de la destination la moins remplie, comme dans le moteur ISRU |
| Flux sans rover | seule l'énergie passe sans rover (un seul réseau commun) ; pas de canalisation ni de convoyeur | des liens continus pour les fluides, et plusieurs réseaux électriques si besoin |
| Indicateurs | totaux toutes ressources confondues | des indicateurs par flux (« produit », « livré » pour chaque ressource) pour pouvoir les choisir comme critère du tradespace |
| Validation | jamais comparé au moteur ISRU | rejouer ISRU_Mission en générique et comparer les MoEs au moteur ISRU (étape 1 de [TRADESPACE_SCALABILITY.md](TRADESPACE_SCALABILITY.md)) |

## 6. En résumé

- **Moteur ISRU :** précis, validé, mais limité à une seule chaîne écrite dans le code.
- **Moteur générique :** ouvert à n'importe quelle architecture grâce aux rôles et aux équations, mais trop permissif pour l'instant : stocks illimités, manques sans effet, pas de recettes à plusieurs entrées, pas de contrôle des bilans.
- **Pour aller plus loin :** rendre le moteur générique aussi strict que le moteur ISRU (section 5), puis vérifier qu'il redonne les résultats du moteur ISRU sur ISRU_Mission. Après cela, le tradespace et les ports pourront s'appliquer à n'importe quelle chaîne.
