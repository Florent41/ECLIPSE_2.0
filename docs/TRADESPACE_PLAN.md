# Plan détaillé : étape g, DoE / tradespace

*Plan écrit le 26 décembre 2026, avant de coder. Étape g du plan de l'artefact « Pipeline gap analysis » (« Tradespace enumeration »). Décisions prises le 28 décembre (dernière section) ; travail sur la branche `florent-tradespace`, créée depuis `florent-ports`. Voir « Avancement » ci-dessous.*

## Avancement

- **Commit 1 (moteur, ligne de commande, schéma, tests) : fait le 29 décembre.** `S24/tradespace/` (`factors.py`, `enumerate.py`, `runner.py`, `study.py`, `__main__.py`), `schemas/tradespace/study.schema.json`, `tests/test_tradespace.py`. `tools/run_des_local.py` utilise maintenant `run_des` du runner (même comportement). `write_model_to_scenario` a une option `log=False` : une étude n'écrit pas dans le journal de la librairie. Les copies du scénario sont dans `outputs/tradespace/.work/` (ignoré par git) : le moteur refuse un dossier d'assets hors du dépôt. Les 15 modèles de test sont dans la librairie depuis le 28 décembre (`florent-ports`), les tests utilisent donc la vraie librairie.
- **Première étude réelle sur ISRU_Mission** (entrées du Run DES sauvegardé, `outputs/scenarios/ISRU_Mission/des_results.json`) : 1 152 combinaisons, 216 après les exigences statiques, **60 bloquées** par la compatibilité (toutes avec PB-300 ; les 12 autres combinaisons avec PB-300 ne sont pas bloquées car l'usine et l'habitat de base ne déclarent pas de tension), 156 lancées en 74 s, dont **54 arrêtées par le moteur** (« POWER FAILURE » : batterie vide), 102 réussies. **Aucune n'est faisable** : toutes ratent LSP1_1_4, LSP1_2_3 et LSP1_8_2 (deux de ces trois correspondances sont déjà des questions pour Rishita). Front de Pareto (LOX livré max, énergie min) : 202 kg de LOX pour 8 438 kWh (usine de base, HL-150, Mule M-50, habitat H-2), et 0 kg pour 2 789 kWh (OF-3200, SR Hauler 6). Avec le critère par défaut du 29 décembre (LOX produit max, énergie min), le front a trois niveaux : 293 kg pour 8 438 kWh (usine de base, HL-150), 144 kg pour 4 330 kWh (OF-3200, HL-150, ML Sprint 5) et 96 kg pour 2 789 kWh (OF-3200, SR Hauler 6). Le modèle de rover LOX ne change pas les résultats sur ce scénario. Résultat : `outputs/tradespace/ISRU_Mission/<étude>/study.json`, cache à côté (`cache.json`).
- **Commit 2 (workflow) : fait le 29 décembre.** `S24/tradespace/request.py` lit la requête `outputs/tradespace/inbox/<request_id>.json`, lance l'étude et écrit toujours une réponse `<request_id>.result.json` (statut, chemin de `study.json`, comptes, messages), même pour une requête invalide ; la requête est supprimée. Par défaut l'étude reprend les entrées du dernier Run DES du scénario (`outputs/scenarios/<scénario>/des_results.json`) ; une requête peut aussi donner ses entrées, les modèles retenus par type, les exclusions, deux critères, `max_runs` (au plus 5 000) et la graine. `.github/workflows/run_tradespace.yml` fait toute l'étude dans un seul job et commite `outputs/tradespace/`. Une étude sans scénario logique (aucun module placé en Urban Planning) tourne mais signale que la compatibilité n'a pas été vérifiée (`warnings`), comme Run DES.
- **Essai en ligne sur `page-test`** (run 52425803253, lancé depuis la console de la page) : scénario `pagetest`, toute la librairie (25 modèles, dont Page Test Rover P-1) : 1 344 combinaisons, 270 après les exigences statiques, 270 lancées en 12,5 s, 30 arrêtées (panne d'énergie), 240 réussies, aucune faisable (228 ratent LSP1_1_4, LSP1_2_3, LSP1_8_2 ; 12 ratent aussi LSP1_1_3). Front de Pareto en tête : 240 kg de LOX pour 8 594 kWh. Aucune combinaison bloquée : `pagetest` n'a pas de scénario logique, d'où l'avertissement ajouté ensuite. Pour lancer `run_tradespace.yml` par l'API, le fork devait d'abord le connaître : il a été enregistré par un run `push` sur une branche jetable (`tradespace-register`, supprimée), comme `library_submit.yml` le 24 décembre.
- **Commit 3 (bloc de la page) : fait le 29 décembre.** Section 5, bloc « Tradespace Study (DoE) » entre Simulation Results et Saved Scenario Comparison (`ScenarioIndex.html`, entre les marqueurs `// ── Tradespace study ──`). Une carte par type actif avec ses modèles de la librairie, cochés par défaut ; ceux que l'étude écarterait (valeur requise manquante, exigence statique cassée) sont barrés, la raison au survol, avec les mêmes règles qu'en Python (vérifié par un test). Compteur en direct (« 2 × 3 × 3 × 3 × 4 = 216 runs · ~1 min », échantillon au-delà de 2 000). Deux critères (X, Y : un des 8 MoEs, max ou min). « Run study » écrit la requête, lance `run_tradespace.yml`, lit la réponse toutes les 6 s, puis affiche l'étude. Résultats : résumé des comptes et avertissements, nuage de points (front de Pareto relié, faisables pleins, autres creux, modèles au survol), tableau classé (front en tête, 25 lignes puis « Show all »), bouton « Apply » qui met les modèles de la ligne dans 4.2 Phase 0, modèles écartés et combinaisons bloquées ou arrêtées en détails. Liste des études du scénario (`outputs/tradespace/<scénario>/`), la dernière chargée à l'ouverture. L'étude se lit avec le type raw de l'API (plus de 1 Mo possible), sinon depuis le fichier à côté de la page. Tests : `tests/test_tradespace_page.py` (le bloc dans Edge sur la vraie librairie et l'étude d'ISRU_Mission : cases, compteur, nuage, tableau, Apply, requête et lancement).
- **Essai dans la vraie page : fait le 29 décembre** (site redéployé depuis `florent-tradespace`, branche `page-test`). « Run study » a lancé l'étude ; 195 combinaisons lancées dont 156 reprises du cache, identiques aux résultats locaux ; « Apply » change bien les modèles de la Phase 0. Le nuage de points a été corrigé ensuite (d850429 : points de même valeur regroupés avec « ×n », front dessiné en escalier, axes avec marge), et le critère X par défaut est passé à LOX produit (041fd41, voir les décisions).
- **Commit 4 (documentation) : fait le 29 décembre.** `docs/TRADESPACE.md` (référence en anglais : ce que fait une étude, la page, la ligne de commande, la requête, les fichiers, `study.json`, l'exemple, les limites), une section « Run a tradespace study » dans `docs/USER_GUIDE.md`, le README (structure et lien), une section « Tradespace study » dans `docs/TARGET_PIPELINE_STATUS.md`, et la ligne de l'étape g dans l'artefact « Pipeline gap analysis ».
- **Reste (hors première version) :** les nombres de rovers comme facteurs, plusieurs modèles d'un même type dans un scénario, le choix final des critères avec l'équipe.

## 0. État actuel : il n'y a pas de DoE dans l'outil

Recherche faite dans le code de florent-next et dans toutes les branches de l'équipe sur origin (main, Requirements_Pipeline, User-Interface, SHADOW_SysML…) : aucune ne génère ni ne lance de combinaisons de modèles. Le seul code lié au DoE est le script qui a généré les 15 modèles fictifs (`tools/make_doe_submissions.py`) et ces 15 fichiers (`examples/submissions/doe/`).

**Ce que fait la section 5 aujourd'hui.** Elle s'appelle « Mission Tradespace Selection (DES) », mais :

- **Run DES** lance une seule simulation, sur un seul jeu de modèles (un par type, choisi en Phase 0 de la 4.2) ;
- **Saved Scenario Comparison** compare des scénarios déjà sauvegardés et déjà simulés, avec un scénario de référence, une vue des indicateurs et une vue radar.

Pour comparer deux combinaisons, il faut donc tout faire à la main : choisir les modèles, lancer Run DES, sauvegarder, puis recommencer. C'est faisable pour 2 ou 3 variantes, pas pour 216.

**Les briques qui existent déjà pour construire le DoE :**

| Brique | Rôle dans le DoE | Où |
|---|---|---|
| Recherche dans la librairie par type | Lister les candidats par module | `S24/library/query.py` |
| Exigences statiques | Écarter les modèles qui cassent une exigence | `S24/sysml/requirements.py` (`check_static`) |
| Compatibilité | Bloquer les combinaisons impossibles, signaler les écarts de débit | `S24/library/compatibility.py` |
| Valeurs du modèle appliquées au scénario | Préparer chaque run | `S24/library/scenario_overrides.py` |
| DES en local | Faire tourner un run en 0,05 à 0,1 s environ (environ 0,5 s mesuré en ligne de commande, démarrage de Python compris) | `tools/run_des_local.py` |
| Vérification des exigences sur les résultats | Noter chaque combinaison | `check_results` |
| Comparaison dans la page | Afficher les résultats | section 5, « Saved Scenario Comparison » |

**Ce qui manque :**

- le générateur de combinaisons, en tenant compte que deux emplacements identiques ne doivent pas compter une même combinaison deux fois ;
- l'élagage automatique avant simulation ;
- le lancement en série, en local ou en un seul job GitHub Actions plutôt qu'un run par combinaison ;
- le stockage des résultats par combinaison (`model_id@vN`, sorties, verdicts) ;
- une vue dans la page qui classe les combinaisons, avec un front de Pareto sur deux critères, par exemple LOX produit et énergie.

## 1. Objectif et périmètre de la première version

La section 5 doit pouvoir répondre à une question : parmi tous les modèles de la librairie, quelles combinaisons (un modèle par type) donnent les meilleurs résultats pour ce scénario, et lesquelles respectent les exigences ?

**Dans la première version :**

- **Facteurs** : un modèle de la librairie par type de module actif. Un type qui n'a qu'un seul modèle reste fixé.
- **Constant pour tout le plan** : le scénario courant, avec son placement, ses routes, ses réglages et ses nombres de rovers.
- **Plan d'expérience** : factoriel complet après élagage. Au-delà d'un seuil, échantillon aléatoire reproductible.

**Pas dans la première version :**

- les nombres de rovers ou d'usines comme facteurs (option prévue, voir les décisions) ;
- un modèle différent par instance (le moteur ISRU ne le permet pas) ;
- l'optimisation ;
- le coût, absent du modèle de données.

**Ordre de grandeur sur ISRU_Mission avec les 15 modèles de test** (stockés sur la branche jetable `page-test`) : 6 × 4 × 4 × 4 × 3 = 1 152 combinaisons, et 4 × 3 × 3 × 3 × 2 = 216 après élagage par les exigences statiques. À environ 0,1 à 0,5 s par run, le plan complet prend de 30 s à 2 min.

Modèles de test qui cassent une exigence statique, exprès (voir `examples/submissions/README.md`) :

| Type | Modèle | Exigences cassées |
|---|---|---|
| RegolithRover | SR Light 3 | LSP1_2_1, LSP1_2_4 |
| RegolithRover | LML Hauler R-35 (modèle de la librairie, pas un modèle de test) | LSP1_2_1 |
| LOXRover | ML Cryo Light 3 | LSP1_3_1, LSP1_3_2 |
| ISRUPlant | IX-1200 Compact | LSP1_1_1 |
| SolarPowerSystem | HL-80 | LSP1_6_1, LSP1_6_2 |
| HabitationModule | RD-8 | LSP1_8_1 |

## 2. Déroulé d'une étude

```
Page, section 5 : la requête d'étude (scénario, réglages, modèles retenus, critères)
   │ dépôt de la requête dans le dépôt + lancement du workflow
   ▼
run_tradespace.yml : un seul job, qui fait tout le plan
   1. Candidats par type      ← library/index.json (query.py)
   2. Élagage par modèle      ← exigences statiques (check_static)
   3. Combinaisons            ← factoriel complet, ou échantillon si trop nombreuses
   4. Élagage par combinaison ← compatibilité bloquante (port manquant…) ; écarts de débit signalés, pas bloquants
   5. Pour chaque combinaison : copie des assets dans un dossier temporaire, modèles écrits dedans,
      apply_library_values, run_scenario, check_results
   6. Critères, faisabilité, front de Pareto
   ▼
outputs/tradespace/<scénario>/<étude>/study.json, commité par le bot
   ▼
Page : lecture du résultat toutes les 6 s, puis nuage de points, tableau et bouton « Appliquer cette combinaison »
```

**Points de conception :**

- **Rien n'est écrit dans le SysML ni dans les fichiers du scénario.** Chaque run travaille sur une copie temporaire des assets (`apply_library_values(..., asset_root=tmp)` le permet déjà).
- **Les runs s'enchaînent un par un, dans un seul processus.** `run_scenario` écrit `lunar_spaceport_results.json` dans le dossier courant, donc des runs en parallèle se marcheraient dessus. Ce fichier est lu puis supprimé après chaque run, comme dans `run_des_local.py`.
- **Cache** : chaque run est identifié par un hash de ses entrées (entrées DES et valeurs des assets). Une combinaison déjà calculée dans une étude précédente du même scénario n'est pas relancée.
- **Requête déposée dans le dépôt**, comme pour `library_submit.yml`. Les entrées d'un `workflow_dispatch` sont limitées en nombre et en taille, alors que la requête contient toutes les entrées de Run DES plus les facteurs et les critères. La page dépose donc la requête dans `outputs/tradespace/inbox/<request_id>.json` et lance le workflow avec l'identifiant seulement.
- **Les écarts de débit ne bloquent pas**, comme à l'étape 3 (décision 4 du 23 décembre : signaler, ne pas bloquer). Seule une compatibilité bloquante (port manquant…) écarte une combinaison avant le run.

## 3. Fichiers

| Fichier | Contenu |
|---|---|
| `S24/tradespace/__init__.py` | API publique |
| `S24/tradespace/factors.py` | Candidats par type (index), élagage par exigence statique avec la raison, nombre de combinaisons |
| `S24/tradespace/enumerate.py` | Interface `Enumerator`, avec `FullFactorial` et `RandomSample(seed, n)` au-delà du seuil. Prévoit les emplacements identiques non ordonnés pour le choix par instance futur. |
| `S24/tradespace/runner.py` | Une combinaison donne un run : copie temporaire des assets, écriture des modèles, `apply_library_values`, `run_scenario`, `check_results`, hash des entrées, cache |
| `S24/tradespace/study.py` | Orchestration, critères, faisabilité, Pareto, écriture de `study.json` |
| `S24/tradespace/__main__.py` | Ligne de commande : `python -m S24.tradespace <scénario> [--types …] [--max-runs N] [--criteria …]` |
| `tools/run_des_local.py` | Petit refactor : la partie « lancer le DES et lire les résultats » devient une fonction partagée avec `runner.py`. Le comportement de l'outil ne change pas. |
| `schemas/tradespace/study.schema.json` | Format du résultat |
| `.github/workflows/run_tradespace.yml` | Lit la requête, lance l'étude, écrit `study.json`, supprime la requête, commite `outputs/tradespace/<scénario>/` |
| `ScenarioIndex.html` | Bloc « Tradespace study » en section 5 (voir le point 5) |
| `tests/test_tradespace.py` | Voir le point 6 |
| `docs/TARGET_PIPELINE_STATUS.md` et artefacts | Mis à jour à la fin |

~~Les 15 modèles de test restent hors de florent-next.~~ Depuis le 28 décembre, les 15 modèles de test sont dans la librairie (`florent-ports`, puis `page-test`).

## 4. Format du résultat (`study.json`)

```json
{
  "schema_version": 1,
  "study_id": "20261226T101500Z-pagetest",
  "scenario": {"name": "pagetest", "slug": "pagetest", "sysml_file": "…", "inputs_hash": "…"},
  "engine": "isru",
  "created_at": "…", "duration_s": 74.2,
  "design": {"kind": "full_factorial", "max_runs": 2000, "seed": null},
  "factors": {
    "RegolithRover": {"candidates": ["…@v1", "…"], "pruned": [
      {"ref": "selene-rovers-sr-light-3@v1", "reasons": ["LSP1_2_1 maxCapacity 2500 kg < 5000 kg", "LSP1_2_4 …"]}]},
    "LOXRover": {"candidates": ["…"], "pruned": []}
  },
  "fixed": {"LaunchLandingZone": "…@v1"},
  "counts": {"all": 1152, "after_static": 216, "blocked": 0, "run": 216, "from_cache": 0, "failed": 0},
  "criteria": [
    {"key": "lox_produced", "label": "LOX produced", "path": "MoEs.Total_LOX_Produced_kg", "unit": "kg", "goal": "max"},
    {"key": "energy", "label": "Total energy demand", "path": "MoEs.Total_System_Demand_kWh", "unit": "kWh", "goal": "min"}
  ],
  "runs": [{
    "id": "c0001",
    "models": {"RegolithRover": "…@v1", "ISRUPlant": "…@v1", "…": "…"},
    "inputs_hash": "…", "status": "success", "seconds": 0.11,
    "moes": {"Total_LOX_Produced_kg": 455.0, "Total_LOX_Delivered_kg": 404.5, "…": 0},
    "criteria": {"lox_produced": 455.0, "energy": 12849.0},
    "requirements": {"met": 5, "not_met": 2, "no_output": 0, "not_met_ids": ["LSP1_2_3", "LSP1_8_2"]},
    "compatibility": {"blocking": 0, "flags": ["Regolith: 551 of 1600 kg/h"]},
    "feasible": false,
    "pareto": true
  }],
  "pareto": ["c0001", "c0042"]
}
```

- **On ne garde que les indicateurs et les verdicts par run**, pas le journal horaire : environ 2 Ko par run, soit environ 0,5 Mo pour 216 runs. Pour voir une combinaison en détail, on l'applique puis on lance Run DES, comme aujourd'hui.
- **Faisable** veut dire : toutes les exigences sur les résultats sont respectées, et aucune compatibilité n'est bloquante.
- **Le front de Pareto** est calculé sur les deux critères. Il est donné pour toutes les combinaisons et pour les faisables seulement.
- Les indicateurs disponibles aujourd'hui (`MoEs` du moteur ISRU) : `Total_LOX_Produced_kg`, `Total_LOX_Delivered_kg`, `Total_LOX_Remaining_at_Plants_kg`, `Total_Regolith_Received_kg`, `Total_ISRU_Energy_Consumed_kWh`, `Total_Regolith_Rover_Energy_kWh`, `Total_LOX_Rover_Energy_kWh`, `Total_System_Demand_kWh`. Les sorties manquantes de l'étape 5 (énergie non servie, nombre de trajets, débit livré par rapport au besoin, taux d'utilisation, masses totales) deviendront des critères possibles quand elles seront ajoutées.

## 5. Intégration dans la section 5

Un bloc **« Tradespace study (DoE) »** sous Run DES. Il ne remplace rien : Run DES et Saved Scenario Comparison restent.

1. **Modèles par type** : un tableau avec une ligne par type actif. Chaque ligne liste les modèles de la librairie avec une case à cocher. Par défaut, tous ceux qui respectent les exigences statiques sont cochés. Les modèles écartés sont grisés, avec la raison au survol.
2. **Compteur en direct**, par exemple « 4 × 3 × 3 × 3 × 2 = 216 runs · ~1 min ». Au-delà du seuil, un avertissement indique que l'étude passera en échantillon.
3. **Critères** : axe X et axe Y, choisis parmi les indicateurs, avec le sens (max ou min). Par défaut : LOX produit (max) et demande d'énergie totale (min). (LOX livré jusqu'au 29 décembre, voir les décisions.)
4. **Bouton « Run study »** : il dépose la requête, lance le workflow et affiche l'avancement. Il réutilise le mécanisme d'attente de Run DES.
5. **Résultats** :
   - un nuage de points avec le front de Pareto relié, les combinaisons faisables en plein et les autres en creux, et le détail au survol ;
   - un tableau triable : rang, modèles, critères, verdicts d'exigences, alertes de compatibilité ;
   - un bouton **« Apply this combination »** qui écrit ce choix dans la Phase 0 (4.2). On peut ensuite lancer un vrai Run DES, sauvegarder, puis comparer avec Saved Scenario Comparison.
6. **Liste des études précédentes** du scénario, lue depuis `outputs/tradespace/<scénario>/`.

## 6. Tests et vérifications

- **Énumération** sur une librairie temporaire contenant les 15 modèles : 1 152 combinaisons, 216 après élagage, et les raisons attendues pour SR Light 3, ML Cryo Light 3, IX-1200, HL-80, RD-8 et LML Hauler R-35.
- **Pareto et faisabilité** sur des points connus.
- **Une petite étude réelle** (2 × 2 runs avec le vrai DES) : `study.json` conforme au schéma, cache utilisé au second passage, scénario et SysML inchangés.
- **Le bloc de la page rendu dans Edge** avec un `study.json` de test : tableau, Pareto, bouton « Apply » qui remplit la Phase 0.
- **En ligne** : une étude complète lancée sur `page-test` depuis la page, avec les 25 modèles.

## 7. Découpage en commits (chacun poussé sur fork et origin)

1. `S24/tradespace` (facteurs, énumération, runner, étude) avec la ligne de commande, le schéma et les tests. Première étude réelle en local sur ISRU_Mission.
2. Le workflow `run_tradespace.yml`, testé sur `page-test`.
3. Le bloc de la page en section 5.
4. La doc et les artefacts : l'étape g passe en « Added ».

## Décisions (prises le 28 décembre : 1 workflow + local, 2 LOX livré / énergie, remplacé le 29 décembre par LOX produit / énergie, 3 gardées et marquées non faisables, 4 pas encore)

1. **Où tourne l'étude :** recommandé, un workflow GitHub Actions lancé depuis la page, plus la ligne de commande en local. L'autre option est le local seulement, sans bouton dans la page.
2. **Critères par défaut :** LOX produit (max) contre énergie totale (min), avec la faisabilité selon les exigences. Décision du 29 décembre : LOX produit remplace LOX livré, car sur ISRU_Mission le LOX livré ne prend que deux valeurs (0 ou 202 kg) et le front n'a que deux points ; le LOX produit en prend huit (62 à 293 kg). LOX livré reste disponible dans la page (`--x Total_LOX_Delivered_kg:max` en ligne de commande). Le choix final des critères reste une question ouverte pour AJ dans l'artefact.
3. **Les combinaisons qui ratent une exigence après le run :** proposition, les garder dans les résultats en les marquant « non faisables », plutôt que de les supprimer. On voit ainsi ce qu'elles coûtent ou rapportent.
4. **Les nombres de rovers comme facteurs :** pas dans la première version (recommandé), ou dès maintenant ? Avec 1 à 3 rovers par type de rover, l'étude passe à 216 × 9 = 1 944 runs.
