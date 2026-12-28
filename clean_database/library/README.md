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

**Units.** A value is stored in the unit of its schema. A provider may submit it in another unit
that converts to it (`t` for `kg`, `Wh` for `kWh`, `min/km` for `h/km`, `%` for a fraction): the
gatekeeper converts it, reports `unit_converted`, and the provenance keeps the value and unit as
submitted (`source_value`, `source_unit`, `note: "converted from 3.5 t"`). The convertible units
are in `units.json` (atoms with a factor and a dimension; products, quotients and powers are read,
e.g. `kWh/(kg·km)`, `m²`); code: `S24/library/units.py`, a JS copy in the page. A unit that cannot
be read (`kWh/kg O₂`, `distance (unspecified)`, `—`) only matches itself; a unit of another
dimension is refused (`unit_mismatch`). Temperatures in °C are not converted.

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

## Finding a model (`S24/library/query.py`)

```
python -X utf8 -m S24.library.query RegolithRover "maxCapacity >= 4000" "hoursPerKm <= 2"
python -X utf8 -m S24.library.query RegolithRover "maxCapacity >= 4000" --all
```

Returns the accepted models of a module type that meet every constraint, ranked, with one
reason per constraint (value, needed value, margin). `--all` also lists the models that miss a
constraint, below the others; `--all-versions` considers every version instead of only the
latest. Constraints use library names and units (`>=, <=, >, <, ==, !=`); a missing attribute
or another unit counts as not met. A range value meets a constraint only over its whole range.

Ranking goes through a `Ranker`: the default scores the share of constraints met, ties by model
name. A semantic ranker can replace it: `query(type, constraints, ranker=MyRanker())`.

## Using a model in the generic DES engine

A scenario assigns a model to a module instance or a rover:

```json
"scenario_builder": {
  "model_assignments": {"Rover_1": "regolith-haulage-inc-rhi-mule-m-50@v1"},
  "instances": [{"id": "Habitat_1", "type": "HabitationModule",
                 "model": "habitat-systems-co-hsc-surface-habitat-h-4@v1"}]
}
```

- The model's numeric values replace the type's asset values for that instance only.
  Dimension (`<Type>_dims.*`) and range values are not used by the engine.
- A rover with a model uses its own `maxCapacity`, `hoursPerKm` and `energyPerKmPerKg` instead
  of the shared `rovers` settings; rovers without a model keep the shared settings.
- A module with a model and a `constantPowerRate` uses it as its average power demand, unless
  its power model is a profile or an equation. A generator keeps its model's `powerOutput` and
  `batteryCapacity` over the `power.supply` settings.
- The model must have the instance's type; an unknown model, version or target is a
  validation error. Results name the model of each module and rover (`Model`,
  `Library_Models`).
- `scenario.library_repo_root` points to another repository root (tests use a temporary one).

`python -X utf8 tools/compare_rover_models.py RegolithRover "maxCapacity >= 3000"` runs the same
haul line once per matching rover model and prints trips, delivered mass and energy side by side.

## Flow types (`flows.json`)

A port's type is its flow. `flows.json` lists the flow types (Power, LOX, Regolith), each with the
unit its rates are compared in (`rate_unit`: kW, kg/h) and the properties both ends of a link must
share (`properties`, for now `voltage` in V on Power; checked from step 4 of `docs/PORTS_PLAN.md`).
In the SysML template, each flow is an `item def` and each port item is typed by it
(`in item PowerIn : Power;`); the JSON of a typed port carries `flow`. A port without a type keeps
the flow read from its name (`ISRU_LOXPortOut`). Every rule of `flow_rates.json` is in its flow's
unit (checked by `tests/test_library_flows.py`).

**Port values** (optional): a model may store `<Port>.rate` and `<Port>.<property>` (e.g.
`ISRU_PowerPortIn.rate` = 40–60 kW, `ISRU_PowerPortIn.voltage` = 110–130 V), status `port`, in
`ports_flows.json`, always in the flow's unit (the gatekeeper converts). A rate declared on a
module's ports replaces its rule in the compatibility check: supplies = the out ports of the flow,
needs = its in ports, summed when there are several, and only when every such port has a declared
rate. In/out rover ports keep the carry rule. Submission syntax: `examples/submissions/README.md`.

## Do connected modules fit together? (`S24/library/compatibility.py`)

```
python -X utf8 -m S24.library.compatibility ISRU_Mission
python -X utf8 -m S24.library.compatibility ISRU_Mission --assign RegolithRover_1=regolith-haulage-inc-rhi-mule-m-50
python -X utf8 -m S24.library.compatibility ISRU_Mission --candidates RegolithRover_1
```

Reads the mission JSON (`clean_database/json/<scenario>/<scenario>.json`): its parts, their library
models, the SysML interfaces (power) and the operational routes (rover, distance). Two checks per link:

- **Ports:** the source has an out port for the flow, the destination an in port, the rover an
  in/out port. A solar array's `...PortOutTo<Type>` ports must name the destination's type.
- **Rates:** from the rules in `flow_rates.json` (rate of each flow from the model's attributes,
  e.g. a rover carries `maxCapacity / (2 × distance × hoursPerKm)` kg/h). Modules sharing a supply
  (one solar array) are summed; a rover route is checked against the source's production and
  against the destination's need. Rates in different units are converted before they are
  compared or summed (`units.json`); units of different dimensions leave the check `unrated`.

Status of each check, worst first: `missing_port`, `mismatch` (a port named by the link carries
another flow or goes the wrong way, a module has ports of the flow but none in the needed direction,
or the two ends' ranges of a shared property such as voltage do not overlap), `insufficient`,
`unconnected` (a module has an in port of a flow and no link brings that flow to it; the reason
lists the placed modules that could supply it, and the rover type that carries it if any; nothing is
added to the network), `uncertain` (ranges overlap, or some modules have no rate), `unrated` (values missing), `surplus`
(supply ≥ 2× need), `compatible`. `missing_port` and `mismatch` block Run DES (`BLOCKING`); the
command line also fails on `insufficient`.

**Ranges** (ports plan, step 4): `relation(A, B)` places range A against range B: `below`, `above`,
`overlaps_low`, `overlaps_high`, `contains` (A covers B; equal ranges too) or `inside`. Rates (A =
supply, B = need): below → `insufficient`; supply min ≥ need max → `compatible` or `surplus`;
otherwise `uncertain`, with the position in the reason. Shared properties (A = the range the
supplier's port gives, B = the range the consumer's port accepts, both declared as port values;
interface convention, decided on Dec 28, 2026): A within B (`inside`, or equal) → `compatible`,
`below` / `above` → `mismatch`, otherwise `uncertain` (the supply may leave the accepted range). A property is
checked only when both ends declare it, on direct links (not rover routes). `--candidates` checks every
library model of a module's type in place and ranks them by how well they cover the tightest rate.

**Propagation** (ports plan, step 5): a supply rule may carry `limited_by` (in `flow_rates.json`):
the supply is capped by what the module receives of another flow by rover route. The ISRU plant's
LOX supply is capped at `received × conversionEfficiency`, where `received` is the sum of its
regolith routes (each: the lower of what the rover carries and what its source supplies, itself
capped the same way). The cap and the uncapped value appear in the check's notes. A module with no
route of that flow is not capped (the `unconnected` check flags it).

Limits: power shortages do not propagate (direct links are checked as a whole, supply against need);
only types and flows with a rule or a declared port rate are rated (no power rule yet for the ISRU
plant, the excavation or the depot, whose demand depends on the simulation).

The generic DES engine runs the same check when a scenario assigns library models, and reports
`missing_port`, `insufficient` and `uncertain` as validation warnings.

## Content rules per module type (`schema/`)

One file per module type lists every attribute with its unit, status, category and whether a
provider must supply it (`required`: the 32 "To provide" values across the 8 types). Some entries
carry an `issue` (open question on the workbook) or a `condition` (e.g. only for watertight CAD).
The files are generated from the attribute workbook by `tools/build_library_schemas.py`;
`tests/test_library_schemas.py` checks them against the workbook summary and the SysML model.
