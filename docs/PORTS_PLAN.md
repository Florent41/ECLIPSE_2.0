# Ports, types de flux et interactions : feuille de route

27 décembre 2026. Branche prévue : `florent-ports`, créée depuis `florent-next`. On fait nous-mêmes la partie « ports et interfaces » du travail d'Elizabeth (décision 6 de `TARGET_PIPELINE_STATUS.md`), sans attendre son format.

## Où on en est

**Ports.** Un port a un nom, un flux (Power, LOX, Regolith) et un sens (in, out, in/out). Le flux et le sens sont lus dans le nom du port, avec une expression régulière (`parse_port`, `S24/library/compatibility.py`). Dans le SysML, `in item PowerIn;` ne référence aucun `item def`. Les `interface def` (`LOXMovement`, `RegolithMovement`, `PowerMovement`) n'ont que deux bouts, `suppliedBy` et `consumedBy`, sans propriété. Aucun modèle de la bibliothèque n'a de valeurs de port.

**Interactions déduites (débits).** Les débits sont calculés à partir des attributs du modèle choisi, avec les règles de `clean_database/library/flow_rates.json`. Ce sont des intervalles min–max. L'offre est comparée au besoin sur chaque lien ; quand une source alimente plusieurs modules, la somme des offres est comparée à la somme des besoins. Statuts : `missing_port` (seul cas bloquant), `insufficient`, `uncertain`, `unrated`, `surplus`, `compatible`. Les mêmes vérifications tournent dans la page (copie JS), dans `run_des.yml` (`check_before_run`) et serviront à écarter des combinaisons dans le DoE (`TRADESPACE_PLAN.md`).

**Unités.** Le gatekeeper refuse une valeur soumise dans une autre unité que celle de la bibliothèque (`unit_mismatch`, `gatekeeper.py`). Dans les comparaisons de débits, les unités sont comparées comme du texte.

**Ce qui manque.**
1. Les ports n'ont pas de type déclaré : le type d'un port, c'est son flux, mais il n'est déduit que du nom.
2. Il n'y a pas de valeurs de port (ni débit déclaré, ni propriétés comme la tension).
3. Il n'y a pas de conversion d'unités.
4. Plusieurs cas bloquants ne sont pas codés : flux ou sens qui ne correspondent pas, unité impossible à convertir, propriétés partagées dont les plages ne se recouvrent pas.
5. Les débits ne se propagent pas : une usine qui manque de régolithe est comptée à pleine production sur sa route LOX.
6. Un port d'entrée relié à rien n'est pas signalé.

## Principe

Le type d'un port, c'est son flux. On déclare une seule fois trois types de flux, chacun avec son unité de débit et ses éventuelles propriétés partagées, et chaque port en référence un. Sans valeur de port déclarée, le débit reste déduit des attributs par `flow_rates.json`.

## Étapes

| # | Étape | Fichiers | Ce qui existe déjà |
|---|---|---|---|
| 0 | Ce plan, avant de coder | `docs/PORTS_PLAN.md` | même démarche que `TRADESPACE_PLAN.md` |
| 1 | **Types de flux** : Power, LOX, Regolith, chacun avec son unité de débit et ses propriétés partagées (pour commencer, la tension sur Power). Dans le template SysML : des `item def` et des ports typés (`in item PowerIn : Power;`). Le parser lit le type, sinon il revient au nom du port. | `clean_database/library/flows.json` (nouveau), `ECLIPSE_Project.sysml`, `parse_port` | le flux est déjà déduit du nom |
| 2 | **Valeurs de port dans la bibliothèque** : un fichier `ports_flows.json` par modèle (débit min–max, propriétés min–max), facultatif. Dans les soumissions, des lignes `port.<Port>.<propriété>`, contrôlées par le gatekeeper. | `schema.py`, `gatekeeper.py`, `submit.py`, `store.py` | le panneau Library prévoit déjà la branche Ports/Flows |
| 3 | **Conversion d'unités** : une table de facteurs écrite à la main (W/kW/MW, kg/h, kg/j, t/h…), sans bibliothèque externe. Le gatekeeper convertit au lieu de refuser et garde l'unité d'origine dans `source_unit` ; les comparaisons de débits convertissent aussi. | `S24/library/units.py` (nouveau), `gatekeeper.py`, `compatibility.py`, copie JS | le champ `source_unit` existe déjà |
| 4 | **Comparaison de plages et blocages** (voir plus bas) | `compare`, `BLOCKING` (`compatibility.py`), moteur JS de `ScenarioIndex.html` | `insufficient`, `uncertain`, `surplus`, `compatible` |
| 5 | **Propagation** : les flux sont traités dans l'ordre Power → Regolith → LOX. Une usine qui reçoit moins de régolithe que son `processingRate` fournit régolithe reçu × `conversionEfficiency` en LOX. Règle `limited_by` ajoutée dans `flow_rates.json`. | `check_network`, `flow_rates.json`, moteur JS | les débits sont calculés lien par lien |
| 6 | **Liens inférés** : un port d'entrée sans lien donne le statut `unconnected`, avec les fournisseurs possibles (modules placés qui ont un port de sortie du même flux). C'est une suggestion : aucun lien n'est ajouté automatiquement. | `check_network`, badges de la page | `missing_port` |
| 7 | **Tests et vérification** : des valeurs de port dans les modèles fictifs du DoE, dont un exprès incompatible (tension). Tests unitaires, essai dans la page, mise à jour de `TARGET_PIPELINE_STATUS.md` et de l'artefact gap. | `tools/make_doe_submissions.py`, `tests/` | 15 modèles DoE (`examples/submissions/doe/`) |

## Avancement

- **Étape 3 (conversion d'unités) : faite le 27 décembre.** Table `clean_database/library/units.json` (atomes avec facteur et dimension ; produits, quotients et puissances lus : `kWh/(kg·km)`, `m²`, `1/°`), parseur `S24/library/units.py` et sa copie JS dans `ScenarioIndex.html` (la page reçoit la table par l'index, `compatibility.units`). Le gatekeeper convertit au lieu de refuser (`unit_converted`, valeur et unité d'origine gardées dans la provenance) et ne refuse que les unités d'une autre dimension ou illisibles (`unit_mismatch`). Les débits sont convertis avant d'être comparés ou additionnés, en Python et en JS. Les exigences de résultat sont comparées dans l'unité de l'exigence. Une unité illisible (`kWh/kg O₂`, `distance (unspecified)`, `—`) ne correspond qu'à elle-même ; `%` et `fraction` ont la pseudo-dimension `ratio`, pour qu'un rapport sans dimension comme `J/kWh` ne devienne jamais un pourcentage ; les °C ne sont pas convertis. Tests : `tests/test_library_units.py`, gatekeeper, exigences de résultat, et parité Python/JS dans Edge (`tests/test_library_page_checks.py`).
- **Étape 1 (types de flux) : faite le 27 décembre.** `clean_database/library/flows.json` déclare Power (débit en kW, propriété partagée `voltage` en V), LOX et Regolith (débit en kg/h, pas de propriété). Le template `ECLIPSE_Project.sysml` a trois `item def` (`Power` avec `rate` et `voltage`, `LOX` et `Regolith` avec `rate`) et ses 16 ports sont typés (`in item PowerIn : Power;`). Le parser lit les `item def` (`Model.item_defs`) et le type des items (`item_types`, en plus des noms d'items, inchangés) ; il lit aussi les ports écrits sur une ligne, qui décalaient avant le suivi des accolades. Le JSON d'un port typé porte son `flow`. Le moteur de compatibilité (Python et JS) prend le flux du type, sinon du nom ; un port typé n'a plus besoin de suivre la convention de nom. La page reçoit les flux par l'index (`compatibility.flows`). Les scénarios existants (dont ISRU_Mission, gardé tel qu'il est sur main) ne sont pas typés : leurs ports gardent le flux lu dans le nom. Tests : `tests/test_library_flows.py` (dont : toute règle de `flow_rates.json` est dans l'unité de son flux ; typer le template ne change rien d'autre à la conversion). Remarque : `validate_connections` signale déjà avant cette étape un sens inversé sur `ISRUPlantToRover` (écrite du rover vers l'usine) ; le moteur de compatibilité, lui, retourne ce lien.
- **Étape 2 (valeurs de port) : faite le 27 décembre.** Une soumission peut donner, pour chaque port de son type, `<Port>.rate` et `<Port>.<propriété>` (les propriétés du flux, `voltage` pour Power), en nombre ou en plage (`40..60`, `110 to 130`, ou une liste `[110, 130]` en JSON/YAML). Le gatekeeper vérifie que le port existe pour le type, que la propriété appartient à son flux, que l'unité se convertit dans celle du flux (et convertit), et que la plage est dans l'ordre. Les valeurs sont stockées avec le statut `port` dans `ports_flows.json` (catégorie qui existait déjà), et le panneau Library les affiche sous « Ports / Flows ». Le moteur de compatibilité (Python et JS) lit ces valeurs : un débit déclaré remplace la règle de `flow_rates.json` (offre = ports de sortie du flux, besoin = ports d'entrée, additionnés s'il y en a plusieurs, seulement si tous en ont un ; les ports in/out des rovers gardent la règle de transport). Un débit déclaré donne aussi un débit là où il n'y avait pas de règle (par exemple le besoin en énergie de l'usine ISRU). Le writer de scénario n'écrit pas ces valeurs dans le scénario (seulement performances et CAD). Pas encore de modèle de la bibliothèque avec des valeurs de port : elles viendront avec les modèles DoE (étape 7). La tension est stockée mais pas encore comparée (étape 4). Tests : `tests/test_library_port_values.py` et un test de parité Python/JS avec des valeurs de port (`tests/test_library_page_checks.py`).
- **Étape 4 (comparaison des plages et blocages) : faite le 27 décembre.** `relation(A, B)` (Python et JS) donne l'une des six positions : `below`, `above`, `overlaps_low`, `overlaps_high`, `contains` (A couvre B, plages égales comprises), `inside`. **Débits** : les statuts ne changent pas (`compare` donnait déjà ces verdicts) ; la raison d'un `uncertain` dit maintenant la position (« supply range inside the need range »…). **Propriétés partagées** (la tension pour Power) : quand les deux bouts d'un lien direct ont une valeur de port, la plage du fournisseur doit couvrir celle du consommateur : `contains` → `compatible`, chevauchement partiel → `uncertain`, aucun recouvrement → `mismatch`. **Règle inversée le 28 décembre (décision de Florent, convention des spécifications d'interface) :** la plage du fournisseur est la tension que le bus peut prendre, celle du consommateur la tension qu'il tolère ; compatible si la plage du fournisseur est **comprise dans** celle du consommateur (`inside` ou égale), `uncertain` si elle peut en sortir, `mismatch` si elles sont disjointes. Le port comparé est celui que le lien nomme (interface SysML), sinon le port du flux dans le bon sens, de préférence celui dirigé vers le type de l'autre bout (`...PortOutTo<Type>`). **Nouveau statut bloquant `mismatch`** (après `missing_port`) : un port nommé par le lien porte un autre flux ou va dans le mauvais sens, un module a des ports du flux mais aucun dans le sens voulu, ou des plages de propriété disjointes. `BLOCKING = {missing_port, mismatch}` : la page refuse Run DES (badge « Incompatible: blocks Run DES ») et Run DES s'arrête (`check_before_run`) ; le DoE écartera ces combinaisons. Les liens connaissent maintenant les ports de leurs deux bouts (`source_port`, `destination_port`). Pas de changement sur ISRU_Mission (aucun lien bloqué). Choix : des unités de débit qui ne se convertissent pas restent `unrated` (et non bloquantes) : depuis l'étape 1, un test garantit que toutes les règles sont dans l'unité de leur flux, et le gatekeeper convertit les valeurs de port. Les routes de rover n'ont pas de vérification de propriété. Tests : `tests/test_library_ranges.py` et le test de parité Python/JS avec tensions et lien mal typé (`tests/test_library_page_checks.py`).
- **Étape 6 (liens inférés) : faite le 27 décembre.** Nouveau statut `unconnected` (signalé, non bloquant ; rang après `insufficient`) : un module placé a un port d'entrée d'un flux (port « in » seulement, les ports in/out des rovers sont des transporteurs) et aucun lien de ce flux n'arrive à lui (ni lien direct, ni route de rover). La vérification propose les fournisseurs possibles : les autres modules placés avec un port de sortie du flux dirigé vers ce type ou sans type cible (un panneau solaire sans port `...PortOutTo<Type>` vers ce type n'est pas proposé), et le type de rover qui transporte ce flux s'il y en a un. Rien n'est ajouté au réseau : l'utilisateur trace le lien. Python (`_unconnected_checks`) et JS (`compatUnconnectedChecks`) ; la page et Run DES l'affichent comme avertissement, sans autre changement. Aucun cas sur ISRU_Mission. Le moteur générique ne le remonte pas (ses avertissements gardent leur liste de statuts). Tests : `tests/test_library_unconnected.py` et un test de parité Python/JS (mission sans le lien d'énergie de l'excavation ni les routes de régolithe vers une usine).
- **Étape 5 (propagation) : faite le 28 décembre.** Une règle d'offre de `flow_rates.json` peut porter `limited_by` : l'offre est plafonnée par ce que le module reçoit d'un autre flux par route de rover. L'usine ISRU : LOX fourni ≤ régolithe reçu × `conversionEfficiency`. Le régolithe reçu est la somme de ses routes (chacune : le plus petit de ce que le rover transporte et de ce que sa source fournit, elle-même plafonnée de la même façon : la chaîne se propage). Le plafond s'applique aussi à un débit déclaré sur le port (étape 2). La note de la vérification donne le plafond et la valeur d'origine (« limited by the Regolith received (96.3 kg/h): 0.24 kg/h instead of 4.04 kg/h »). Un module sans route de ce flux n'est pas plafonné (l'étape 6 le signale). Python (`_supplied`, `_received`) et JS. Sur ISRU_Mission, les statuts ne changent pas, mais les routes LOX sont maintenant vérifiées contre 0,24 et 0,26 kg/h au lieu de 4,04 kg/h par usine. Au passage, formulation de la position d'une plage corrigée (« supply range inside the need range »). Non fait : la propagation d'un manque d'énergie (les liens directs sont vérifiés en bloc). Tests : `tests/test_library_propagation.py` ; la parité Python/JS sur ISRU_Mission couvre la propagation.
- **Étape 7 (tests DoE) : faite le 28 décembre.** `tools/make_doe_submissions.py` ajoute des valeurs de port aux modèles fictifs du DoE : tension du bus des panneaux (HL-80 118–122 V, HL-150 115–125 V, **PB-300 270–290 V, incompatible exprès**), tension acceptée et puissance consommée des usines (IX-1200 110–130 V / 30–45 kW, IX-2400 112–128 V / 60–80 kW, OF-3200 117–123 V / 90–120 kW), tension acceptée des habitats (H-2 110–130 V, RD-8 100–140 V). Les 15 fichiers passent le gatekeeper. Sur ISRU_Mission, des 18 combinaisons panneau × usine × habitat, les 6 avec PB-300 sont bloquées (`mismatch`), HL-150 avec OF-3200 est `uncertain` (115–125 V peut sortir de 117–123 V), les autres sont compatibles ; la puissance déclarée de l'usine entre dans la vérification de l'offre d'énergie. Tests : `tests/test_library_doe_ports.py` (les 15 modèles stockés dans une copie de la bibliothèque, toutes les combinaisons, et parité Python/JS dans Edge). Les 15 modèles DoE sont ensuite stockés dans la vraie bibliothèque (v1 chacun) : la page les propose dans Phase 0, et PB-300 y est bloqué.

Ordre conseillé : 3 → 1 → 2 → 4 → 6 → 5 → 7. La conversion ne dépend de rien et sert partout ; la propagation est la partie la plus délicate.

## Comparaison de plages (étape 4)

Une seule fonction `relation(A, B)` renvoie la position de la plage A par rapport à la plage B :

| Position | Condition |
|---|---|
| en dessous | A.max < B.min |
| au-dessus | A.min > B.max |
| chevauche par le bas | A.min < B.min ≤ A.max < B.max |
| chevauche par le haut | B.min < A.min ≤ B.max < A.max |
| plus large | A contient B |
| plus étroite | A est dans B |

Le verdict dépend du type de vérification.

**Débit** (A = offre, B = besoin). Seulement des signalements, rien ne bloque (décision du 23 décembre) :
- en dessous → `insufficient` ;
- chevauchement, plus large ou plus étroite → `uncertain` ;
- au-dessus, ou offre min ≥ besoin max → `compatible`, ou `surplus` si l'offre dépasse 2 fois le besoin.

**Propriété partagée** (tension, etc. ; A = offre, B = besoin) :
- B dans A → `compatible` ;
- chevauchement partiel → `uncertain` ;
- aucun recouvrement → **bloquant**.

**Autres cas bloquants** : port manquant, flux ou sens qui ne correspondent pas, unité impossible à convertir.

Tout ce qui est bloquant arrête aussi Run DES et écarte la combinaison dans le DoE, puisque ces deux étapes passent par le même `BLOCKING`.

## Hors périmètre

- Le parser complet du template (`attribute def`, `part def`, attributs typés).
- Les propriétés de flux autres que la tension.
- La propagation d'un manque d'énergie (Power).

## À signaler

- `chillingPowerPerKgLox = 0.31 kW/kg` semble avoir une mauvaise unité : avec cette valeur, la LaunchLandingZone a besoin de jusqu'à environ 15,5 MW. Ce sera visible dès l'étape 3.
- Le format proposé ici (`flows.json`, `item def` typés, `ports_flows.json`) est à envoyer à Elizabeth comme proposition.
