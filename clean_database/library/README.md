# ECLIPSE model library

Shared store of the models submitted by stakeholders. A model is stored once and can be
used by any scenario. Code: `S24/library/`. File formats: `schemas/library/`.

## Layout: the four stores

```
clean_database/library/
├── modules/                          store 1: Modules
│   └── <model_id>/                   store 2: one model (e.g. lunar-mobility-lab-lml-hauler-r-35)
│       ├── model.json                  model record: module type, name, provider, versions, submissions
│       ├── versions/
│       │   ├── v1/                     store 3: one file per category ...
│       │   │   ├── performances.json
│       │   │   ├── cad_part.json
│       │   │   ├── ports_flows.json
│       │   │   └── requirements.json   ... each holding store-4 values (only categories with values)
│       │   └── v2/ …                   full copy after the next change; a version is never rewritten
│       └── submissions/                copy of every stored file, as received
├── log.jsonl                         one line per write: model, version, file, values added / changed
├── requirements/                     store 1: Requirements (task 2, Rishita)
└── schema/<ModuleType>.json          content rules per module type (from the attribute workbook)
```

Each model records its module type (`RegolithRover`, `HabitationModule`…) in `model.json`, so
several models of one type can sit side by side (`Rover 1`, `Rover 2`…).

## Store 4: one value

Every value carries the four workbook fields plus status and provenance
(`schemas/library/value.schema.json`):

```json
{
  "name": "maxCapacity",
  "unit": "kg",
  "value": 3500,
  "description": "Cargo mass carried per trip.",
  "status": "to_provide",
  "provenance": {"kind": "declared", "source_file": "lunar_mobility_lab_rover_exact.csv",
                 "source_field": "maxCapacity", "recorded_at": "2026-12-13T21:00:00Z"}
}
```

A value is either a single `value` or a range (`value_min`, `value_max`).
Use `—` as the unit of a value without one.

**Provenance:** `sourced` (taken from a cited document), `declared` (stated by the provider),
`estimated` (engineering estimate), `computed` (derived by the pipeline from CAD or a formula),
`inferred` (filled in by the tool from other values).

## Which values a model stores

| Status (workbook) | Stored in the model? | Category |
|---|---|---|
| To provide | Yes | `performances` |
| Auto (CAD) | Yes: `computed` from the CAD, or `declared` when no CAD file is supplied | `cad_part` |
| Reference (geometry, material) | Yes | `cad_part` |
| Port | Yes | `ports_flows` |
| Requirement | Yes, when the provider states which requirements the model meets | `requirements` |
| Counter | No: runtime state of the simulation | — |
| Computed (formula) | No: evaluated from the SysML | — |
| Placement (scenario) | No: set in each scenario | — |
| Physical constant | No: common to all models | — |

Writes to the library go through `S24/library/` so every file follows the formats above.

## Adding a model (`S24/library/store.py`): additive and versioned

```
python -m S24.library.store examples/submissions/lunar_mobility_lab_rover_exact.csv
python -m S24.library.store --list
```

The file is read, checked by the gatekeeper and, if it passes, stored. The model id comes from
the provider and model name.

- The first file creates `v1`.
- A later file for the same model creates the next version (`v2`, `v3`…): the values it gives
  replace those of the same name, the others are carried over. Each version is a full copy, and
  no version or submitted file is ever rewritten.
- A file that changes nothing creates no version; it is recorded against the current one.
- A file that fails the gatekeeper stores nothing.

A scenario names the version it uses: `<model_id>@<version>`, e.g.
`lunar-mobility-lab-lml-hauler-r-35@v1` (attribute `libraryModel` in the scenario SysML). In code,
`load_model("<model_id>")` reads the latest version and `load_model("<model_id>@v1")` a given one.

## Content rules per module type (`schema/`)

One file per module type lists every attribute with its unit, status, category and whether a
provider must supply it (`required`: the 32 "To provide" values across the 8 types). Some entries
carry an `issue` (open question on the workbook) or a `condition` (e.g. only for watertight CAD).
The files are generated from the attribute workbook by `tools/build_library_schemas.py`;
`tests/test_library_schemas.py` checks them against the workbook summary and the SysML model.
