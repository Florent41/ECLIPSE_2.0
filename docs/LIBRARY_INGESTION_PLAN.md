# Model library and file submission: work plan

*Task 3 of the Dec 14 plan (file submission & data storage). Dec 13, 2026. Target: January 12, 2027.*
*Branch: `library-ingestion`.*

## Goal

Let a stakeholder submit a data file for a module (CSV, Excel, JSON, YAML), check it
against a minimum set of attributes (gatekeeper), and store it in a shared model
library. Then use library models in an existing scenario without rebuilding it.

- **Iteration 1:** providers use the library's exact attribute names and units.
- **Iteration 2:** providers use their own names and units; the tool proposes a mapping
  to library names, converts units, and stores the accepted names as aliases.
  Every mapping is approved by a user.

Test case: two fictional stakeholders, a regolith rover (Lunar Mobility Lab) and a
habitat (Habitat Systems Co.), swapped into the `ISRU_Mission` scenario in place of the
current rover and habitat. No CAD part: CAD-derived values are declared in the data file.

## What exists

| Area | Current state |
|---|---|
| Model data | Values are written by hand in the scenario's SysML file. "Run Graph" turns it into one JSON file per module (`clean_database/json/<scenario>/assets/`). |
| Submission | Step 3 of the tool accepts **CAD files only** (USD, STEP, STL, OBJ). No data-file upload. |
| CAD-derived values | Computed and written into the SysML by `S24/sysml/cad_metadata_updater.py`. |
| Formulas | Evaluated from the SysML (e.g. `HabitationModule_volume`). |
| Links between modules | Declared by hand in the SysML (`interface … connect … to …`). Only port existence and direction are checked. |
| Simulation | Two DES engines (ISRU and generic) read the per-module JSON files. |
| Attribute list | The workbook `ECLIPSE_SysML_attributes_per_module` (339 attributes, 8 modules) matches the SysML exactly. |

## What is missing

- **No shared model library.** Each scenario holds its own copy of the SysML, module data and CAD, so the same 8 modules exist in 7 copies.
- **One model per module type.** "Rover 1 (GT)" and "Rover 2 (Purdue)" cannot coexist; files are named by type.
- **No gatekeeper.** Nothing checks that a submission contains the minimum set of attributes.
- **No units or descriptions** on values, only name and value. Some units are implied by suffix rules in the code.
- **No provenance.** Nothing says whether a value was supplied, declared, computed or estimated.
- **No value ranges or flow matching** on ports, and no requirement verification after the simulation.

## What we will add or modify

| Step | Work | Added / modified |
|---|---|---|
| 0 · Library structure | The 4-store layout (module → model → category → value) and the format of one value: name, unit, value or range, description, status, provenance. | **Add** `clean_database/library/`, a published JSON Schema for one value |
| 1 · Schemas per module type | The workbook turned into one schema per module type: each attribute's unit, status (To provide, Auto (CAD), Counter…) and category (Performances, CAD / Part, Ports, Requirements). A test checks it against the SysML. | **Add** `clean_database/library/schema/*.json`, `S24/library/schema.py`, tests |
| 2 · Readers and gatekeeper | Read CSV, Excel, JSON and YAML. Accept or reject a submission with a report: missing required values, unknown names, wrong units, CAD-derived or counter values supplied by hand. | **Add** `S24/library/readers.py`, `S24/library/gatekeeper.py`, tests on the four example files |
| 3 · Store | An accepted submission becomes one library entry per model, with every value tagged with its provenance. Every write is logged. | **Add** `S24/library/store.py`, library entries for the two fictional models |
| 4 · Into the scenario | Library values written into the `ISRU_Mission` SysML and module files, replacing the current rover and habitat. Then run the DES. | **Modify** `clean_database/sysml/ISRU_Mission.sysml` and its module JSON; **add** a SysML writer |
| 5 · Iteration 2 | Unit conversion; matching of provider names to library names (exact, close, new), with a rule-based matcher that works without AI and an optional AI matcher; user approval; aliases stored for next time. | **Add** `S24/library/units.py`, `S24/library/vocabulary.py`, `clean_database/library/vocabulary.json`, tests |

Other changes:
- **Dependencies:** add `pyyaml` (YAML), `openpyxl` (Excel) and `pint` (units) to `pyproject.toml`.
- **Already done:** the four example submission files (`examples/submissions/`).
- **Web interface:** a "Library" page for submissions and approvals is not in the steps above; it will be scoped once the Python side works.

## Known impacts on ISRU_Mission (step 4)

Swapping in the fictional models already shows three problems the tool must handle:

1. **The run would stop.** The scenario's rover payload (4000 kg) is above the new rover's capacity (3500 kg).
2. **The rover's energy value would be ignored.** The DES form value overwrites `energyPerKmPerKg` for every rover.
3. **The habitat's power value would be ignored.** The scenario's habitat power profile (5 kW) replaces `constantPowerRate`.

Proposed rule: the library value is the default; a scenario setting may override it, but the override is shown to the user.

## Dependencies on other tasks

| From | Needed |
|---|---|
| Elizabeth (SysML template) | Template format for empty values; decisions on the workbook issues (below) |
| Arthur, Leonidas (library search) | Agreement on the library index format they will query |
| Rishita (requirements) | Format and IDs of the Requirements store, next to the Modules store |
| AJ (tradespace) | Several models of one type in one scenario ("0–3 Rover 1, 0–3 Rover 2") needs a model identifier per instance: planned after this work |

Workbook issues proposed to Elizabeth: the `_dims` sizes are labelled Auto (CAD) but
are inputs that size the CAD; starting values (`batteryCharge`, `loxStored`) are labelled
Counter; some ISRUPlant units are undefined; PropellantDepot has nothing to provide;
`excavationEnergyCoeff` is in two modules; physical constants sit inside ISRUPlant; two
template styles; the power system has one port per destination; the Communication
Module is missing.

## Out of scope for January 12

Iteration 3 (extra fields, inference of missing values), value-range matching on ports,
requirement verification, and several models of one type side by side in a scenario.
