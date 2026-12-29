# Target pipeline: status and next steps

*Handoff for an agent picking up the work. State on Dec 24, 2026. Branch `florent-next`, created from `florent-pipeline` (itself created from arthur12-ux `main`, with `library-ingestion` merged in).*
*Deadline for the team: January 12, 2027.*

## How to work on this repository

- **Since Dec 29:** work on branch `florent-tradespace`, under review in pull request #3 (`arthur12-ux:florent-tradespace` → `main`), which contains `florent-pipeline`, `florent-next` and `florent-ports`. Pull request #2 (`florent-pipeline`) was closed in favour of #3. Answer review comments with new commits on `florent-tradespace`. Never commit to `main`. Earlier (kept for history): Work on branch `florent-next`. `florent-pipeline` is under review in pull request #2: commit to it only to answer a review comment, then merge `florent-pipeline` into `florent-next`. Once #2 is merged, merge `origin/main` into `florent-next` and open the next pull request from it. Never commit to `main`. `library-ingestion` is kept as an archive.
- Push after every change to both remotes: `fork` (https://github.com/Florent41/ECLIPSE_2.0.git) and, since Dec 24, `origin` (arthur12-ux/ECLIPSE_2.0, the team repository; Florent41 is now a collaborator). On `origin` the work branch is `florent-next`, created from `main` (it holds all of `main`); never push to `main`. Pull request #2 (`Florent41:florent-pipeline` → `main`) is older and is contained in `florent-next`. Keep the team's `ISRU_Mission` scenario files as they are on `main`: do not commit a Run Graph or Run DES output for it.
- GitHub Actions on the fork may also commit to this branch (bot "chore: update SysML JSON + graph"). Run `git pull --ff-only fork florent-next` and `git pull --ff-only origin florent-next` before each push.
- When Arthur updates `main`: `git fetch origin`, then `git merge origin/main`, resolve conflicts, run the tests and push.
- Tests: `python -X utf8 -m pytest tests -q`. Without `-X utf8`, tests that read `ScenarioIndex.html` fail on Windows. Six failures are known on Arthur's `main` too: 4 in `test_isru_runtime` (Windows temp directories), `test_step_three_remembers_catalog_choices_and_can_publish_one_cad` and `test_comparison_keeps_selection_baseline_and_the_two_views` (page text changed in main).
- The page reads scenarios, graphs and results, and runs workflows, through the GitHub API of its target. It reads local files only if that call fails. The default target is arthur12-ux/ECLIPSE_2.0 @ main. Change it from the address: `?branch=<name>` (or `?ref=`), and `?owner=<user>&repo=<name>` for a fork. A badge at the bottom right shows the target.
- GitHub Pages on the fork builds from `library-ingestion`. To see `florent-pipeline` there, switch the Pages source to this branch in the fork's settings, then open https://florent41.github.io/ECLIPSE_2.0/ScenarioIndex.html?owner=Florent41&branch=florent-pipeline. The workflows must also be enabled for the fork.
- **Reference documents.** Update both after each step of the work.
  - "Target pipeline vs. today's code" (artifact "Pipeline gap analysis"): https://claude.ai/artifact/2FogqudDRQsCZxuF1qq861. Edit it in place; never make a copy. Each row is `[step, before, notes, after]`. Never change the Before value. Fill After with `[Fixed|Adapted|Added, what changed, commit sha]`.
  - The one-page schematic "ECLIPSE target pipeline": https://claude.ai/artifact/BD6CCVEgaqv4YFtmvwqmCj. Update the badge of each step.
- **Rule from the user:** base every claim on the current code, not on assumptions, and say what was not checked.

## Target pipeline (defined by the user on Dec 22)

1. The user submits their model to the library.
2. They create a scenario by choosing which module types are present.
3. For each module type, they choose a specific model from the library.
4. They run the DES simulation.
5. They read the scenario outputs.

**What the SysML holds.** Only the requirements of the lunar base and of the scenario, plus the module type definitions those requirements need as subjects. Type definitions are `part def` with attribute names, units and ports, and `interface def`. The SysML holds no values, no activation, no counts and no model choice. All of those live in the scenario JSON.

## Where the code is today

| Step | State | Where / gap |
|---|---|---|
| 1 Submit a model | Built, run on GitHub Actions (31f1a82, 341dc6b) | Page section "Submit a system to the library" (in the MBSE block, before the scenario) takes the attribute file (Excel/CSV/JSON) and an optional CAD (STEP/STL/OBJ/USD), uploads them to `clean_database/library/inbox/<request>/` and dispatches `library_submit.yml`, which runs `S24/library/submit.py` (`submit_system`): gatekeeper, CAD conversion to USD, CAD values measured once per model, versioned store (`model_id@vN`), `index.json`. See "Step 1: submission with CAD" below. Page section "3. Model Submission" (CAD per scenario module) is kept as a fallback for modules whose model has no CAD. |
| 2 Create a scenario | Partial | Run Graph (`run_graph.yml`) parses the scenario SysML into `clean_database/json/<scenario>/` and `graph.json`. The page then lists the parts it finds as cards in "2. Mission Network Activation", with on/off per card. Counts come from `instance_counts` and `roverCounts`. Placement and routes are set in "4. Urban Planning", and the DES needs them. |
| 3 Choose a model per type | Library only (d985ed1) | Section 2 has a picker per type (`renderLibraryModelPicker` in `ScenarioIndex.html`), saved as `libraryModelSelections`. No "SysML values" choice: a type with one model uses it, a type with several needs a choice. Run DES is refused for an active module without a model, or with a model that lacks a required value (`required_values` in `index.json`). DES controls fed by a model value are locked to it (`LIBRARY_LOCKED_CONTROLS`). Under each picker the page shows the compatibility of the module's links and its static requirements (59af458, see "Step 3 checks" below): a missing port blocks Run DES, rate gaps and broken static requirements are flagged. The page does not use `S24/library/query.py` (ranking). Choices are per type, not per instance. |
| 4 Run DES | Exists | `run_des.yml` runs `S24/DES_pipeline_version/scenario_runner.py`. Module values come from the chosen library models only (61492a7): `check_library_models` stops the run if an active part has no model, a model of another type, or a model without a required value; each model is written into the scenario JSON files (scenario JSON, asset, `graph.json`) through `write_model_to_scenario`, not into the SysML (ab100aa); `apply_library_values` puts its values in the scenario config, which the ISRU engine reads first (rovers per flow, payload = capacity, ISRU plant, solar supply, habitat, landing zone) and points the engine at the scenario assets. `des_results.json` lists the page values the models replaced (`library_values_replaced`). Checked locally with the workflow script (see "Library-only run" below) and on GitHub Actions on Dec 23 (run 51336763391 on the fork's throwaway branch `des-test`, see "Run on GitHub Actions" below). |
| 5 Outputs | Partial (requirement verdicts since 2b08fa7) | `outputs/scenarios/<slug>/des_results.json` is shown in the page as metric cards, time series and a saved-scenario comparison. Since Dec 25 (2b08fa7) Run DES writes `requirement_results` (result requirements on the DES outputs, fleet total per type) and the page shows them with the static checks in a "Requirements" block under the results; see "Result requirements" below. Missing: the outputs of design point 3 (unserved energy, trips, delivery rate, utilization). |

Library content: 9 models; four of them also have a v2 with the values added on Dec 23 (option A). Two `RegolithRover` models (`lunar-mobility-lab-lml-hauler-r-35`, `regolith-haulage-inc-rhi-mule-m-50`), one `HabitationModule` model (`habitat-systems-co-hsc-surface-habitat-h-4`), and one baseline model for each other type of ISRU_Mission (`eclipse-baseline-isru-mission-<type>-baseline`, 4ea0fb2), holding the ISRU_Mission asset values at f2c61fe.

## Conflicts between the code and the target

1. **The tool writes values into the SysML.** Since ab100aa (Dec 23), Run DES writes the chosen models into the scenario JSON files only: `write_model_to_scenario` lays the model over the part's SysML text in memory, parses it (so SysML formulas such as `<Type>_volume` still apply) and writes the asset, the scenario JSON and `graph.json`; `write_sysml=True` / `--sysml` keeps the old behaviour. Since a8315c3 (Dec 24) nothing in the run writes into the SysML: the scenario CAD step (`S24/sysml/cad_metadata_updater.py`) writes the asset and the scenario JSON part; `--write-sysml` keeps the old AUTO CAD block. The team's SysML files still hold AUTO CAD blocks written before; the JSON's CAD values win over them (see "Scenario JSON state" below). Each scenario has its own SysML file, `clean_database/sysml/<scenario>.sysml`, copied from `ECLIPSE_Project.sysml` (or the preset's `template_sysml`) when the page creates the scenario (`initializeScenarioRepositoryFiles`); the project SysML itself was never written by Run DES. Since a8315c3, Run Graph lays the chosen models over the SysML in memory too, so the model values stay in the JSON. Urban Planning (`update_sysml_with_urban_planning` in `run_des.yml`) already writes only to the JSON.
2. **The module list comes from SysML parts that carry values.** It should come from the `part def`s plus the counts in the scenario JSON.
3. ~~**Run Graph overwrites the scenario JSON.**~~ Fixed on Dec 24 (a8315c3), see "Scenario JSON state" below. Left: the ISRU connections Run DES renames before giving them a path (`CONN_RENAME` in `run_des.yml`) lose that path until the next Run DES. `tests/test_library_compatibility.py` still uses the fixture `tests/fixtures/ISRU_Mission_with_routes.json`.
4. **Requirements are ignored by the model parser.** `S24/sysml/parser.py` line 28 skips every package whose name contains "Requirement". Since 59af458, `S24/sysml/requirements.py` reads them separately (static ones checked at step 3); result requirements are checked on the DES outputs since 2b08fa7.
5. **The ISRU engine supports one model per type.** It loads assets by type name. The generic engine already takes a model per instance (`model_assignments`, commit 487dbf2).
6. ~~**The picker's "SysML values" option.**~~ Removed on Dec 23 (d985ed1): module values come from library models only.

## The three design points

### 1. Requirements in the SysML

What `ISRU_Mission.sysml` contains:
- Requirement packages `MissionRequirements` and `SubsystemRequirements`. Each requirement names its subject by part type, for example `subject isruPlant :> LSP1.ISRUPlant`.
- Two kinds of requirement:
  - static constraints on model values: `processingRate >= 1600`, `maxCapacity >= 5000`, `batteryCapacity >= 100`;
  - constraints on simulation results: `LOXStored >= 10`, `totalDistanceTraveled >= 2`, `totalEnergyConsumed <= 5`.
- Loose ends: `LSP1_1_2` has no attribute, `LSP1_9` (Communications) has no part, and `M_LSP1_003` has no subject mapping.

What the tool needs:
- Read type definitions for the step 2 list, the gatekeeper and the ports.
- Check static requirements at step 3, against the chosen model's values.
- Check result requirements at step 5, against the DES outputs.
- A mapping from each requirement variable to a DES output name (`LOXStored`, `totalDistanceTraveled`, `totalEnergyConsumed`, `loxDeliveredActual`…). It also needs a rule for types with several instances: per instance or fleet total.

### 2. Compatibility at step 3

**Block** when the connection cannot physically exist:
- a port is missing (`missing_port` exists today);
- flow type or direction does not match;
- units cannot be converted;
- the ranges of a property both sides must share (voltage, pressure, temperature, connector) do not overlap.

**Flag only** when the gap is one of performance, which the DES measures:
- supply below need (`insufficient`);
- ranges overlap only in part (`uncertain`);
- supply at least twice the need (`surplus`);
- no known rate (`unrated`);
- (recommended) a model value that breaks a static requirement.

Run the check on each model choice, then check the blocking cases again before Run DES.

Prerequisite: ports with flow, direction, unit and range, in the template and in the library schema. Today library ports are names only and no model has port values. Rates come from rules in `clean_database/library/flow_rates.json`.

### 3. Outputs

**Already in `des_results.json` (ISRU engine):**
- LOX produced, delivered and left at the plants;
- energy per module and `Total_System_Demand_kWh`;
- rover distance, battery and load;
- regolith received and route length per plant;
- solar generation and battery;
- hourly log;
- `library_models`.

**Missing:**
- requirement verdicts (met / not met, with margin);
- the compatibility report of the run;
- unserved energy and trip counts (they exist only in the generic engine);
- delivery rate against need;
- utilization and bottleneck per module;
- mass and volume totals;
- cost. It is not in the data model; do not invent it.

## Decisions waiting for the user

Ask before building anything that depends on them.

1. Is Urban Planning (placement and routes) part of step 2?
2. ~~Is a Mission X SysML with values still generated, or does the SysML stay free of values?~~ **Answered Dec 23:** the SysML holds no values of specific systems or scenarios, only variable attributes that take the values of the systems chosen in the library, when the scenario builder reads the SysML and the library. So the run must stop writing model values into the SysML (next step 3). Still open: whether MSOSA needs a filled copy. The user does not know what MSOSA does with the SysML; ask Elizabeth (page section "1. Build Requirements" only links to MSOSA).
3. ~~With no values in the SysML: a default library model per type, or a required choice before Run DES?~~ **Decided Dec 23:** module values come from the chosen library model only. Every type has a model (baseline models were added); a type with one model uses it, otherwise the user chooses; Run DES is refused without a complete model; page controls fed by model values are locked.
4. A model value that breaks a static requirement: flag (recommended) or block? **Decided Dec 23: flag** (built in 59af458). Changing it to block is one line in the page (`getLibraryCheckMessages`) and one in `check_before_run`.
5. ~~A requirement on a type with several instances: per instance or fleet total?~~ **Decided Dec 25: fleet total** (built in 2b08fa7).
6. For Elizabeth: how will the template write ports (flow, direction, unit, range) and interface properties?

## Step 1 direction from the user (Dec 23)

Submitting a system to the library should take, in one go, its SysML attribute values (Excel, CSV…) and, when it exists, its CAD. This happens before the scenario is built, at or just before the SysML step: the user puts their system in the library first, then generates the scenario. Built on Dec 23 (31f1a82), see the next section.

## Step 1: submission with CAD (Dec 23, 31f1a82)

- **One submission = attributes + optional CAD.** `submit_system(attribute_file, cad_file=None, up_axis, front_axis, mesh_unit)` in `S24/library/submit.py`, also a command line (`python -m S24.library.submit file.xlsx --cad box.stl`). Steps: read, gatekeeper (with a CAD, values the schema marks `auto_cad` are refused: they come from the CAD), copy of the CAD to `modules/<model_id>/cad/<stamp>/`, conversion to USD (USD as is, STEP with pythonocc, STL/OBJ with trimesh), measure, store. Any failure removes the CAD folder; nothing is half-stored.
- **CAD values once per model.** Dimensions, surface, volume, centre of mass… are measured on the USD at scale 1 (`_cad_normalization` with no target size, `_build_sysml_attributes`) and stored as values of the model version with provenance `computed`, plus `geometry` = the USD path in the library.
- **Use in a scenario through the JSON.** `write_model_to_scenario` writes `geometry` and the metadata `libraryCad`, `cadUsdPath`, `geometryRef`, `sourceCadPath` into the asset JSON. The USD manifest (`model_submission.build_submission_manifest`) then uses the library USD before any scenario CAD, and `cad_metadata_updater` skips that asset (no SysML AUTO CAD block for it).
- **Page and workflow.** Section in `ScenarioIndex.html` (`submitSystemToLibrary`): upload with the page's GitHub token, dispatch, read `inbox/<request>/result.json` every 6 s (15 min max), reload the library index. `library_submit.yml` installs pythonocc, trimesh and usd-core, always writes `result.json` (stored / unchanged / rejected / error with the gatekeeper messages), deletes the uploaded inputs and commits `clean_database/library/`.
- **Fix in `S24/cad/mesh_to_usd.py`:** an STL loaded without processing was never watertight, so its volume was missing; volume and watertight test now use a copy with merged vertices.
- **Checked:** `tests/test_library_submit.py` (9 tests; the 3 CAD tests need usd-core and trimesh and were run in a separate venv): a 4 × 2 × 1.5 m STL box is stored with those dimensions, surface 34 m², volume 12 m³, centre of mass z 0.75; a resubmission is `unchanged`; `auto_cad` values with a CAD are refused before conversion; writing the model into a scenario leaves the SysML unchanged and puts the library USD in the manifest. Full suite: only the 6 known failures. Page scripts parse in Edge.
- **Run on GitHub Actions (Dec 24).** Two runs of `library_submit.yml` on the fork's throwaway branch `lib-test` (deleted afterwards), with a test CSV and `clean_database/cad_models/RegolithRover/Viper Rover.STEP`. `workflow_dispatch` answers 404 while the workflow is not on the fork's default branch, so on that branch only the workflow got a `push` trigger and default inputs. Run 51555264163 (up axis Z): `stored`, `test-labs-viper-step-test-v-1@v1`, STEP converted to USD by pythonocc, 31 values, inputs removed from the inbox, `result.json` written, library committed by the bot. Run 51555518275 (up axis Y, the right one for this file): `stored` as `@v2` (6 CAD values changed), height 2.45 m, footprint 1.53 × 1.53 m.
- **Bug found by that run, fixed in 341dc6b:** with a Y- or X-up CAD the centre of mass stayed in the source frame (z 0.25 m for a 2.45 m rover) because the converters measure before baking the up-axis rotation into the USD. `_build_sysml_attributes` now turns it first; the per-scenario CAD step had the same bug. Test `test_a_y_up_cad_is_measured_upright_with_its_centre_of_mass`.
- **Not checked:** the page section in a browser (upload, dispatch from the page, reading `result.json`); the corrected centre of mass on GitHub Actions (checked locally with a Y-up STL).

## Tradespace study (Dec 29, branch `florent-tradespace`)

Step g of the gap analysis ("Tradespace enumeration"), built in four parts on `florent-tradespace` (created from `florent-ports`). Reference: `docs/TRADESPACE.md`; plan and history (French): `docs/TRADESPACE_PLAN.md`.

- **Engine** (aa2d68b): `S24/tradespace/` lists the library models per active type, leaves out those missing a required value or breaking a static requirement, enumerates the combinations (full factorial, or a seeded sample above 2,000), blocks those the port check marks `BLOCKING`, runs the DES on each with the settings of the scenario's last Run DES, and writes `outputs/tradespace/<scenario>/<study_id>/study.json` (schema `schemas/tradespace/study.schema.json`) with criteria, result requirements, feasibility and the Pareto fronts. Runs are cached per scenario. Command line: `python -X utf8 -m S24.tradespace <des_results.json>`.
- **Workflow** (54da615, 754d7c0): `run_tradespace.yml` runs a request written by the page (`outputs/tradespace/inbox/`) and always answers with `<request_id>.result.json`. A scenario without Urban Planning logic is run without the compatibility check, with a warning.
- **Page** (36c8af9, d850429): block "Tradespace Study (DoE)" in section 5: models per type with the left-out ones struck through, run counter, two criteria, Run study, scatter plot with the Pareto front, ranked table, and "Apply", which sets a row's models in 4.2 Phase 0.
- **Default criteria** (041fd41): LOX produced (max) and total energy demand (min). LOX delivered was the first default; on ISRU_Mission it takes only two values (0 or 202 kg).
- **Checked:** 22 tests (`tests/test_tradespace.py`, `tests/test_tradespace_page.py` in Edge). Locally on ISRU_Mission: 1,152 combinations, 216 after static requirements, 60 blocked, 156 run, 54 power failures, none feasible (all break LSP1_1_4, LSP1_2_3, LSP1_8_2). On GitHub Actions from the fork's `page-test` branch: run 52425803253 (dispatched from the console), then a study started from the real page on Dec 29 by the user, whose 156 cached runs matched the local ones; "Apply" changed the models in Phase 0.
- **Pull request:** #3 (`arthur12-ux:florent-tradespace` → `main`, Dec 29) brings everything up to step g, including all of #2 (closed the same day).
- **Left:** rover counts as factors; several models of one type in one scenario (the ISRU engine loads one model per type); the team's choice of criteria; feasible combinations on the reference mission (none today).

## Model choice moved to 4.2, Phase 0 (Dec 26)

User decision (Dec 26): the library model of each module type is chosen in **4. Urban Planning → Step 4.2 Mission Scenario Builder**, in a new first tab **Phase 0 — Model Selection**, not in 2. Network Activation. Reasons: step 3 of the target pipeline comes after the scenario is built, the rate checks depend on counts and routes set in 4.2, and per-instance choice will need the instances that only exist there.

- **Phase 0:** one card per active module (`renderLibraryModelSelectionPanel`) with the same picker, model values, compatibility and static requirements as before (`renderLibraryModelPicker`), and a count of modules with a model. Phase 0 is the tab that opens first (also after a site change). It hides the map workspace (`#up42Workspace.is-parked`: `visibility: hidden`, still laid out), so the map canvas keeps its size and placement and scenario loading keep working.
- **Section 2 cards:** a read-only line `Model: <name> · <provider> · <version> · choose in 4.2` (`renderLibraryModelSummary`), whose link opens Phase 0.
- **Unchanged:** the choice is stored in `up42Scenario.libraryModelSelections` and saved with the scenario. Run DES is still refused without a complete model, the controls fed by model values are still locked, and the chosen models are still sent to the workflow. The Run DES message now says where to choose.
- **Checked:** `tests/test_library_page.py`. The real page was rendered in headless Edge with the ISRU_Mission graph: 8 cards, "8 / 8 modules with a model", section 2 lines correct. **Not checked:** the live page.

## Library browser (Dec 25)

A **Library** button in the top bar (after "6 Simulator") opens a read-only side panel. It shows the library as a tree that follows the "Model library" slide: Modules → module type → model (name, provider, version) → Performances / CAD / Part / Ports / Flows / Requirements → attribute.

- **Data:** the tree comes from `clean_database/library/index.json`, the index the page already loads for model choice, so a new submission shows up at the next load. The panel's Reload button reloads the index. Description, status and provenance are not in the index. When a category is opened, the panel reads them from `modules/<model_id>/versions/<v>/<category>.json`, first through the GitHub API with the page's token on the target branch, then from the file next to the page. Nothing is hard-coded and nothing in the library is written.
- **Shown:** a model with several versions has a version selector (latest by default). Clicking an attribute shows its name, unit, value (or min–max range), description, status (To provide, Auto (CAD), Computed…), source (provenance), model reference, provider, version and flags.
- **Today:** no stored model has `ports_flows.json` or `requirements.json`, so those two branches say "No values stored for this model yet". Attribute names are the stored ones (`RegolithRover_dims.length`), not the slide's `CAD_dims_length`.
- **Code:** the block "Library browser" at the end of `ScenarioIndex.html` (`openLibraryBrowser`, `renderLibraryBrowser`, `loadLibraryBrowserFile`). `refreshAfterLibraryModelChange` redraws the panel when the index arrives.
- **Checked:** `tests/test_library_browser.py` (7 tests, 5 run the panel in Edge on a test library: tree, provider and version, attribute metadata read from the category file, empty categories, older version, closing, no editing control). The real page was rendered in headless Edge with the local library of `florent-next` (9 models). **Not checked:** the panel in the live page on GitHub Pages (GitHub API path with a token).

## Full pipeline tested in the real page (Dec 25)

Florent ran the five steps in the live page (GitHub Pages of the fork, served from `florent-next`), with the data on the fork's throwaway branch `page-test` (`?owner=Florent41&branch=page-test`, created from `florent-next` at 528749e; kept for now, to delete later with `Documents\ECLIPSE_page_test`).

1. **Submit:** CSV + Viper STEP (up axis Y) → `test-labs-page-test-rover-p-1@v1`, CAD 1.53 × 1.53 × 2.45 m, centre of mass z 1.475 m (fix 341dc6b confirmed on GitHub Actions). `workflow_dispatch` of `library_submit.yml` worked although the file is not on the fork's `main`.
2. **Scenario:** new scenario `pagetest`, Run Graph.
3. **Models:** `Page Test Rover P-1` chosen for RegolithRover; static requirements 2/2 met. After Urban Planning: LOX transport surplus, power uncertain (need up to 15.5 MW from `chillingPowerPerKgLox`, see "Not checked"), regolith delivery insufficient (551 of 1,600 kg/h).
4. **Run DES:** success with the 8 library models. The run changed the scenario JSON, assets, `graph.json`, results and USD scene, not `pagetest.sysml`. `scene.usda` references the library USD of the rover.
5. **Outputs:** LOX 80.9 kg; result requirements 4 met, 3 not met (LSP1_1_4 plant energy 2,569 kWh, uncertain mapping; LSP1_2_3 regolith rover energy 14.4 kWh; LSP1_8_2 habitat 247.8 kWh, a 4.2 kW model cannot meet 50 kWh over 60 h); static 11/11 met.

Fixed during the test: module cards crushed by the library model block (ac91b5b, own full-width row). Seen, not investigated: the "First LOX delivery: 5 hr, Delivery occurred" card while the summary says 0.0 kg delivered to the landing zone; the bot commit message of Run DES still says "SysML".

**Section 3 (Model Submission)** is collapsed by default since 5ef1b80 (opened by its title or the menu): a system's CAD now comes with its model in step 1. Florent finds the section redundant. Not done yet (to decide): give the baseline models their reference CAD in the library, then remove the section and the per-scenario CAD seeding.

## Result requirements (Dec 25, 2b08fa7)

- **Rule:** a requirement on a module type is checked on the fleet total of that type (user decision, Dec 25).
- **Mapping:** `clean_database/library/requirements/result_outputs.json`, requirement variable (`<type>.<attribute>`) → path in `des_results.json` `results`, per engine. ISRU engine: the 7 result requirements of ISRU_Mission, all mapped to `Fleet_Totals` or module totals. No mapping yet for the generic engine (verdict `no_output`).
- **Two uncertain mappings, to confirm with the requirements team (Rishita):** `ISRUPlant.LOXStored` → `LOX_Stored_kg` (LOX left in the plants), while LSP1_1_3 says "produce at least 10 kg" (`Total_LOX_Production_kg`); `ISRUPlant.totalEnergyConsumed` → energy over the run, while LSP1_1_4 says "during a single regolith processing cycle" (no per-cycle output). Both carry a `note` shown in the page.
- **Code:** `check_results` in `S24/sysml/requirements.py` (met / not_met / no_output / unit_mismatch); `run_des.yml` writes `requirement_results` after a successful run; page block "Requirements" (`renderDesRequirements`) under the results, with the static checks of the chosen models.
- **On the GitHub Actions run 51336763391 outputs:** 5 met, 2 not met: LSP1_2_3 regolith rover energy 10.18 kWh > 5 kWh, LSP1_8_2 habitat energy 267.8 kWh > 50 kWh.
- **Checked:** `tests/test_requirement_results.py` (8 tests, including the page block run in Edge). **Not checked:** a Run DES on GitHub Actions with this step, the block in the real page.

## Scenario JSON state (Dec 24, a8315c3)

The scenario JSON files (`clean_database/json/<scenario>/`: scenario JSON, assets) hold what the SysML does not. `S24/pipeline/scenario_state.py` lists it and carries it over:

- top-level sections `urban_planning` and `scenario_logic` (and any other key the parser does not write);
- connections of type `OperationalRoute` (rover routes added by Run DES) and the `path` of a connection that keeps its name;
- per part: `transform` (placement), metadata missing from the parse (CAD upload metadata, `libraryModel`, `libraryCad`…), `cad*` attributes.

Who uses it:

- **Run Graph** (`run_sysml_to_json_pipeline`) reads the previous scenario JSON and assets, lays each chosen model (`metadata.libraryModel`) over the SysML text in memory, parses, then keeps the rest. For CAD values the JSON wins over the SysML's old AUTO CAD blocks, unless the model has its own CAD. A model missing from the library is a warning; its reference stays in the JSON. The result has `kept` (sections, connections, models, parts, warnings); `graph.json` is built from the same data.
- **`write_model_to_scenario`** keeps the scenario CAD values and drops the previous model's reference and CAD.
- **The scenario CAD step** writes the asset and the scenario JSON part.

Checked: `tests/test_scenario_json_state.py` (6 tests). On a copy of ISRU_Mission, Run Graph now keeps `urban_planning`, `scenario_logic` and the 4 operational routes; part values differ from the committed JSON only by the rounding of CAD values (the SysML blocks have 12 digits, the assets full precision) and by CAD upload metadata of `LOXRover` that was in its asset only. The SysML file is unchanged. Not checked: Run Graph and Run DES on GitHub Actions with these changes.

## Step 3 checks (Dec 23, 59af458)

- `S24/sysml/requirements.py` reads the `*Requirements` packages and sorts each requirement: **static** (`<type>.<attribute> <op> <number>` on a value a library model gives, schema status `to_provide` or `auto_cad`), **result** (same form on a DES counter, status `counter` or `computed`), or **unchecked** with the reason (text only, the whole architecture as subject, no subject, another form). Subjects are inherited from the parent requirement. ISRU_Mission: 29 requirements, 11 static, 7 result, 11 unchecked.
- Run Graph writes `clean_database/json/<scenario>/requirements.json` (`run_sysml_to_json_pipeline`). Written by hand for ISRU_Mission only; other scenarios get it at their next Run Graph.
- `compatibility.py`: `network_from_scenario_logic` builds the network from the page's scenario logic (placed instances, SysML interfaces, drawn rover routes) with each type's chosen model; ports from the scenario part, else the schema. `BLOCKING = {"missing_port"}` (design point 2), and since Dec 27 also `mismatch` (wrong flow or direction on a port, disjoint voltage ranges; `docs/PORTS_PLAN.md` step 4; since Dec 28 the DoE test models give port values, and the PB-300 array is blocked on purpose, see `tests/test_library_doe_ports.py`); the command line still fails on `insufficient` too. The library index now carries the rate rules and ports per type (`compatibility`).
- Page: a JS copy of the engine ("Compatibility engine (pure functions)" in `ScenarioIndex.html`). Under each picker: a compatibility badge (worst status of the module's links) with the non-passing checks, and "Static requirements: n / m met" with the ones not met. In the scenario validation: missing port = error (Run DES refused); insufficient, uncertain, unrated and broken static requirements = warnings; surplus = info. Checked only on placed modules and drawn routes, as the DES runs them.
- `tests/test_library_page_checks.py` runs the JS engine in headless Edge on ISRU_Mission and compares it with the Python: same checks, statuses, rates and texts, same requirement results. Skipped when no Edge or Chromium is found.
- `run_des.yml` checks the same again (`check_before_run` in `scenario_overrides.py`) from the scenario JSON's `scenario_logic` and the scenario SysML, stops on a blocking link, and writes `compatibility` and `static_requirements` into `des_results.json`. Local run of the workflow script on ISRU_Mission with the 8 models: success; 2 insufficient regolith deliveries (12 % and 14 % of the 1600 kg/h need), solar supply uncertain, LOX transport oversized; static requirements 10 met, LSP1_2_1 not met (`lml-hauler-r-35` maxCapacity 3500 kg < 5000 kg). With an added LOX link from the solar array to the habitat: `status: error`, "Compatibility (missing_port)".

## Library-only run (Dec 23, local)

The Python of the "Run DES simulation" step was run as is on ISRU_Mission, in a separate worktree, with a page-like `scenario_config` whose values differ from the models (asset root of ECLIPSE_Project, processing rate 999, solar output 77, rover payload 4000).

- No model: `status: error`, one error per active part ("no library model chosen").
- A habitat model given for `ISRUPlant`: refused ("is a HabitationModule").
- All 8 parts with a model (baselines, `hsc-surface-habitat-h-4`, `lml-hauler-r-35`): `status: success`. The config carries the model values (asset root of ISRU_Mission, processing rate 1600, solar output 100, regolith rover 3500 kg payload and capacity, 0.00028 kWh/km/kg, 0.3 km/h; LOX rover 5000 kg, 0.00034, 0.2 km/h), and `library_values_replaced` lists the 7 page values replaced.
- `Total_Regolith_Received_kg` counts regolith processed in plant batches (`plant_batch_kg`, 4000 kg by default), not rover deliveries: with a 3500 kg payload a batch needs two trips. Engine behavior from before; not changed.

What is not covered: the generic engine (`engine.mode = generic`); the page power models (`power.module_models`) of the habitat and the landing zone are removed by the workflow but can still be edited in the page; `isru.lox_storage_energy_kwh_per_kg_hr` (0.31) is a scenario setting, not a model value. Every other scenario (ECLIPSE_Project, ISRU_Mission variants) now needs a library model for each active part, or Run DES refuses it.

## DES page settings under the library-only rule (Dec 23, option A, 7fc5983)

Each setting of "5. Mission Tradespace Selection (DES)" from "1. Transport" to "ISRU advanced assumptions":

- **Locked to the chosen model:** rover energy coefficient, flat-terrain speed, slope speed reduction, payload; ISRU processing rate, conversion efficiency, processing batch, input storage, LOX storage energy coefficient; solar generation power, battery capacity, initial charge. Section 4 (module power consumption) shows a read-only card for a module with a model, and its power profile is not sent; the workflow also drops it.
- **Scenario settings, still editable:** simulation duration, the check and accounting intervals (LOX inventory, regolith dispatch, power management, LOX storage), and the LOX pickup threshold.
- **New required values** (user decision, option A): `slopeSpeedPenaltyPerDeg` on both rover types; `processingBatch`, `inputStorageCapacity`, `loxStorageEnergyCoeff` on the ISRU plant. They are not in the attribute workbook (PDF) nor in the SysML template: to add there (Elizabeth). `tests/test_library_schemas.py` lists them in `ADDED_AFTER_WORKBOOK`.
- New model versions carry them, with the former page defaults (0.05 1/°, 4000 kg, 20000 kg, 0.31 kWh/kg/h): `lunar-mobility-lab-lml-hauler-r-35@v2`, `regolith-haulage-inc-rhi-mule-m-50@v2`, baseline LOX rover and ISRU plant `@v2`. The v1 of these models now lack a required value, so Run DES refuses them; ISRU_Mission still names `lml-hauler-r-35@v1` in its SysML, so the page picker must point to v2.
- Run DES writes the new values into the scenario SysML parts too (`write_model_to_scenario`), like the other model values (conflict 1).
- Not covered: the Step 4.2 module equations (`scenario_builder.module_equations`) still change module behavior and are not tied to the library.

## Suggested next steps, in order

None of these has started. On Dec 22 the user asked to stop code changes until the pipeline was clear, so confirm with them before starting.

1. **Run DES end to end with a library model.** Done locally on Dec 23, then on GitHub Actions the same day (see below).

### Step 1 result (Dec 23, local run)

Method: the Python of the "Run DES simulation" step of `run_des.yml` was extracted and run as is, in a separate worktree of commit f2c61fe, on `ISRU_Mission` with `active_nodes = []` (taken from `graph.json`) and no Urban Planning payload. The USD and commit steps were not run.

- `library_models` reaches `des_results.json`, as `{part: "model_id@vN"}`, also when the run fails.
- With `scenario.json_asset_root` set to the scenario assets (the page sends it), the model values change the results. With `HabitationModule = habitat-systems-co-hsc-surface-habitat-h-4@v1` and `RegolithRover = lunar-mobility-lab-lml-hauler-r-35@v1`, against the same run without models: habitat energy 315 → 267.8 kWh (5 → 4.2 kW), rover battery capacity 100 → 120 kWh, `Total_System_Demand_kWh` 885.82 → 838.62.
- Without `json_asset_root` (empty `scenario_config`, for example a manual dispatch), the ISRU engine reads the assets of `ECLIPSE_Project` (`ImportUtility.data_from_json`). The model is written into the scenario, but the results do not change.
- Rover capacity, energy per km and speed come from `scenario_config.rovers`, not from the asset. The page fills them from the chosen model (`getSysmlPartData` overlays the library values), so the model counts only through the page.
- **Rover payload and `lml-hauler-r-35` (capacity 3500 kg).** In the local run the payload was set by hand to 4000 kg, and the run ended with `status: error`, "Regolith rover load (4000.0 kg) exceeds rover capacity (3500.0 kg)". The page does not send that: reading the code (not tried in a browser), the payload follows the rover capacity. `renderRoverPayloadControls` sets it to the module `maxCapacity` (with the library model overlaid by `getSysmlPartData`) unless the user changed it. Choosing a model clears that type's overrides (`setLibraryModelSelection`) and redraws the controls. A payload above the capacity is an error in `getScenarioValidationMessages`, and Run DES refuses to start. 4000 kg is only the fallback when the rover has no `maxCapacity` (`up42Scenario` defaults, and `rover_load_kg` / `max_capacity_kg` in `S24/DES_pipeline_version/scenario_config.py`).
- The run rewrites `ISRU_Mission.sysml`, its JSON, the asset, `graph.json` and `library/log.jsonl`, and the workflow commits them. `urban_planning`, `scenario_logic` and the connections of the JSON are kept. A run on the fork must therefore use a throwaway branch or a copy of the scenario, so the team's `ISRU_Mission` stays as on `main`.
### Run on GitHub Actions (Dec 23, library-only, 328f8dc)

Run 51336763391 of `run_des.yml` on the fork (https://github.com/Florent41/ECLIPSE_2.0/actions/runs/51336763391), dispatched by API on the throwaway branch `des-test` (= `florent-next` at 328f8dc), so `florent-next`, `florent-pipeline` and the team's `ISRU_Mission` were not touched.

- Inputs: scenario `ISRU_Mission`, `active_nodes = []`, `scenario_config` = engine isru, `json_asset_root` = the ISRU_Mission assets, 60 days, one rover per flow; `urban_planning = {}`; `library_models` = the latest version of the 8 models (habitat v1, excavation v1, isru-plant v2, lox-rover v2, landing zone v1, depot v1, lml-hauler-r-35 v2, solar v1).
- Result: `status: success`, no errors. `library_values_replaced` lists only the regolith rover energy per km per kg (0.00034 → 0.00028) and hours per km (5.0 → 3.3333), because the dispatch sent no other page values. MoEs are the same as in the local run: `Total_LOX_Produced_kg` 10.11, `Total_LOX_Delivered_kg` 0.0, `Total_Regolith_Received_kg` 4000, ISRU energy 262.32 kWh, regolith rover energy 10.18 kWh, `Total_System_Demand_kWh` 757.12.
- The bot commit 6ff527d on `des-test` changes 16 files: the ISRU_Mission SysML, JSON and assets, `graph.json`, `library/log.jsonl`, `des_results`, and the Omniverse manifest and `scene.usda`. The USD scene step therefore ran too. The scenario JSON keeps its 12 connections, 4 routes and 7 placed modules.
- Not checked: the same run started from the page (dispatch by API only), and the content of the USD scene.

2. ~~**Show compatibility in the page at step 3.**~~ Done on Dec 23 (59af458), with the static requirements. Still to come: range checks (block), which need port ranges (plan `docs/PORTS_PLAN.md`, branch `florent-ports`). Units convert since Dec 27 (`units.json`, `S24/library/units.py`): at submission, in rate checks (Python and page) and in result requirements.
3. ~~**Move model choices out of the SysML.**~~ Done on Dec 23 (ab100aa), finished on Dec 24 (a8315c3: CAD step to the JSON, Run Graph keeps the JSON state): Run DES writes the models into the scenario JSON files only. Local run of the workflow script on ISRU_Mission with the 8 models: the SysML file is unchanged, the JSON and assets carry the model values, and the MoEs equal those of GitHub Actions run 51336763391. The CAD block left on Dec 23 was moved to the JSON on Dec 24.
4. ~~**Check the result requirements at step 5.**~~ Done on Dec 25 (2b08fa7), see "Result requirements" below. Left: confirm the two uncertain mappings with the requirements team, and a mapping for the generic engine.
5. **Add the missing outputs** to the ISRU engine (unserved energy, trips, delivery rate, utilization), or move ISRU_Mission onto the generic engine.
6. ~~**Library submission from the page** (step 1).~~ Built on Dec 23 (31f1a82), run on GitHub Actions on Dec 24 (STEP, two versions). Left: a submission from the page in a browser. The scenario CAD step writes the JSON since a8315c3.
7. **Template-aware parser** (`attribute def`, `part def`, typed attributes) once Elizabeth's format is fixed. The module list then comes from types (step 2).
8. ~~**Tradespace study (step g).**~~ Done on Dec 29 on `florent-tradespace`, see "Tradespace study" above.

## Not checked

- Elizabeth's template format for ports and interfaces.
- Step 1 (31f1a82): checked in the real page on Dec 25.
- Scenario JSON state (a8315c3): Run Graph and Run DES on GitHub Actions with the change.
- Result requirements (2b08fa7): checked in the real page on Dec 25 (see "Full pipeline tested in the real page"). The workflow and the STEP conversion ran on GitHub Actions on Dec 24 (see "Step 1: submission with CAD").
- Whether MSOSA needs a Mission X SysML filled with values.
- A Run DES started from the page on GitHub Actions (the Dec 23 run was dispatched by API), and the content of the USD scene it wrote.
- The step 3 badges in a browser: the JS engine was run in Edge on test data and its scripts parse, but the page itself was not used.
- The library-only page in a browser: picker, locked controls and Run DES refusal were checked by reading the code, by tests on the page text, and by parsing its scripts in Edge; not by using the page.
- Whether the ISRU simulation part of the 4 failing `test_isru_runtime` tests passes with the per-flow rover settings: they fail on Windows temp-folder cleanup before and after the change.
- `chillingPowerPerKgLox = 0.31 kW/kg` seems to have a wrong unit: it gives about 15.5 MW at peak. It was reported to the user, not fixed.
