# Ports et étude tradespace : passent-ils à un scénario quelconque ?

*Analyse du 29 décembre 2026, faite sur le code de la branche `florent-tradespace` (pull request #3). Question : le travail sur les ports (`docs/PORTS_PLAN.md`) et l'étude tradespace / DoE (étape g, `docs/TRADESPACE.md`, `docs/TRADESPACE_METHOD.md`) s'appliquent-ils à n'importe quel scénario du lunar spaceport, avec toute architecture et tous les modules ?*

## Réponse courte

**La mécanique est générique, mais les données et le moteur de simulation sont encore ceux d'ISRU_Mission.**

- Ajouter un module ou un flux du même genre se fait surtout en ajoutant des données.
- Une architecture vraiment différente bute sur le moteur ISRU.
- Une étude avec beaucoup de types de module bute sur le nombre de combinaisons.

## 1. Ce qui est déjà générique (ne dépend d'aucun type de module)

- **Le DoE lui-même** (`S24/tradespace/`) :
  - les facteurs sont les types actifs du scénario, quels qu'ils soient ;
  - l'énumération, l'échantillonnage, le Pareto, le cache et la faisabilité ne connaissent aucun nom de module.
- **La logique des ports** (`S24/library/compatibility.py`) :
  - les statuts : `missing_port`, `mismatch`, `insufficient`, `unconnected`, `uncertain`, `unrated`, `surplus`, `compatible` ;
  - la comparaison d'intervalles et la règle « l'intervalle fourni doit rester dans l'intervalle accepté » ;
  - les ports d'entrée non alimentés, avec les fournisseurs possibles ;
  - la propagation le long des routes (`limited_by`).
  
  Tout cela s'applique à n'importe quel flux et n'importe quelle propriété déclarés dans les fichiers de données.
- **Les exigences** (`S24/sysml/requirements.py`) : la forme `type.attribut op nombre` se lit sur n'importe quel type, en statique comme en résultat.
- **Les unités** : la conversion passe par `units.json` (`S24/library/units.py`).

## 2. Ce qui est générique mais rempli seulement pour ISRU_Mission (il suffit d'ajouter des données)

| Élément | Aujourd'hui | Pour un autre scénario |
|---|---|---|
| Flux (`clean_database/library/flows.json`) | Power, LOX, Regolith | ajouter Water, Heat, Data… avec leurs propriétés partagées (tension, pression, connecteur) |
| Règles de débit (`flow_rates.json`) | 6 types : SolarPowerSystem, HabitationModule, LaunchLandingZone, ISRUPlant, RegolithRover, LOXRover | une règle par nouveau type qui consomme ou produit un flux |
| Schémas de la bibliothèque (`clean_database/library/schema/`) | 8 types, recopiés du classeur Excel | un schéma par nouveau type ; à terme générés depuis le template SysML d'Elizabeth (plan a) |
| Correspondance exigence → sortie (`requirements/result_outputs.json`) | moteur `isru` seulement, 7 entrées | des entrées pour chaque nouvelle exigence de résultat, et pour le moteur générique |
| Critères de l'étude | les 8 indicateurs (MoEs) du moteur ISRU | les indicateurs du moteur utilisé |

## 3. Ce qui est structurellement lié à l'ISRU (du code à changer)

1. **Le moteur.**
   - Les études ne tournent qu'avec le moteur ISRU (`ISRU_DES_Model_V5_2_PV`). Il ne connaît que ses classes : usines, rovers de régolithe et de LOX, solaire, habitat, dépôt, zone d'atterrissage. Un nouveau module n'y a pas de comportement.
   - Le moteur générique (`S24/DES_pipeline_version/generic_scenario.py`) existe, et Run DES peut le lancer (`engine.mode = "generic"`). Mais **aucune étude tradespace n'a jamais tourné dessus**. Il faudrait aussi des correspondances d'exigences pour lui.
2. **Le passage des valeurs du modèle au moteur.**
   - `apply_library_values` (`S24/library/scenario_overrides.py`) est codé type par type : HabitationModule, ISRUPlant, SolarPowerSystem, LaunchLandingZone, et les rovers par flux.
   - `S24/tradespace/runner.py` contient aussi une règle propre à ISRU : l'usine reprend le coefficient d'énergie d'excavation.
   - Avec le moteur générique, la valeur du modèle se pose directement sur le module, ce qui est plus général.
3. **Un modèle par type.** Le moteur ISRU charge un fichier par nom de type. On ne peut donc pas avoir deux rovers de régolithe de modèles différents dans le même scénario. Le moteur générique accepte un modèle par module (`model_assignments`, commit 487dbf2), mais l'étude ne propose pas encore ce choix.
4. **Les rovers comme transporteurs.** La compatibilité reconnaît les routes de rover d'Urban Planning, ce qui couvre tout véhicule déclaré comme rover. Un autre moyen de transport (pipeline, câble, convoyeur) devrait être modélisé comme un lien direct entre modules.

## 4. Le passage à l'échelle (taille et temps)

- **Nombre de combinaisons.** Il croît comme le **produit** du nombre de modèles par type. Exemples :
  - 10 types à 4 modèles donnent environ 10⁶ combinaisons ;
  - avec deux rovers de régolithe de modèles différents, 216 combinaisons deviennent 216 × 4.
- **Au-delà de 2 000 combinaisons**, l'étude n'en simule qu'un échantillon aléatoire de 2 000. Rien ne garantit alors que le vrai front de Pareto soit trouvé.
- **Simulations l'une après l'autre**, dans un seul processus, parce que le moteur écrit ses résultats dans un fichier à nom fixe.
- **Durée.**
  - Environ 0,05 s par simulation sur ISRU_Mission (270 simulations en 12,5 s sur GitHub Actions).
  - Une requête lancée depuis la page est plafonnée à 5 000 simulations (environ 40 min, sous la limite de 60 min du workflow).
  - Une base plus grosse ou une mission plus longue rallonge chaque simulation.
- **Le calcul du front** compare toutes les paires de simulations ($O(n^2)$). Il reste rapide jusqu'à quelques dizaines de milliers de simulations.

## 5. Ce qu'il faudrait, par ordre d'utilité

1. **Faire tourner une étude sur le moteur générique**, sur un petit scénario non-ISRU. C'est le vrai test de généralité. Il faut aussi :
   - écrire les correspondances d'exigences pour ce moteur ;
   - choisir ses critères (par exemple `Unserved_Energy_kWh`, `Trips`).
2. **Générer les schémas et les flux depuis le template SysML** (plans a et c, qui attendent Elizabeth). Un nouveau type ou un nouveau flux n'aurait alors plus besoin d'être recopié à la main.
3. **Un modèle par instance dans l'étude**, avec les combinaisons non ordonnées pour les emplacements identiques. C'était prévu derrière l'interface `Enumerator`.
4. **Pour les grands espaces** :
   - simulations en parallèle, avec un dossier de travail par simulation ;
   - un plan plus économe que le tirage uniforme (hypercube latin), ou une recherche guidée (algorithme génétique, par exemple NSGA-II) ;
   - un élagage plus fort avant de simuler, sur les débits insuffisants et pas seulement sur les liens impossibles.

## En résumé

On peut ajouter des modules et des flux du même genre en complétant les fichiers de données (section 2).

Le point qui empêche aujourd'hui une architecture vraiment différente est le moteur ISRU (section 3). Le point 1 de la section 5 permettrait de le vérifier rapidement.

## Non vérifié

- Une étude tradespace sur le moteur générique : jamais lancée.
- Le temps d'une simulation sur une base plus grande que ISRU_Mission.
- Le comportement de la page avec un type de module absent des schémas de la bibliothèque.
