# Example model submissions (fictional stakeholders)

Test data for the model library ingestion pipeline (gatekeeper, iterations 1 and 2).
All stakeholders and systems are fictional. No CAD part is supplied: the
values the pipeline normally derives from CAD are declared by the provider.

| File | Stakeholder | Module type | Vocabulary |
|---|---|---|---|
| `lunar_mobility_lab_rover_exact.csv` | Lunar Mobility Lab | RegolithRover | Library names and units |
| `lunar_mobility_lab_rover_own_terms.csv` | Lunar Mobility Lab | RegolithRover | Provider's own names and units |
| `habitat_systems_co_habitat_exact.yaml` | Habitat Systems Co. | HabitationModule | Library names and units |
| `habitat_systems_co_habitat_own_terms.yaml` | Habitat Systems Co. | HabitationModule | Provider's own names and units |
| `regolith_haulage_inc_rover_exact.csv` | Regolith Haulage Inc. | RegolithRover | Library names and units |

### ECLIPSE baseline models

`eclipse_baseline_<Type>.csv` (ISRUPlant, ISRUExcavation, LOXRover, SolarPowerSystem,
LaunchLandingZone, PropellantDepot) are not stakeholder submissions. They hold the values of
`clean_database/json/ISRU_Mission/assets/<Type>.json` at commit f2c61fe (performances and
dimensions), so that every module type of ISRU_Mission has a library model: the DES takes
module values from the chosen library model only. They are stored as
`eclipse-baseline-isru-mission-<type>-baseline@v1`. Their values carry the open questions of
the source data, for example the unit of `chillingPowerPerKgLox`.

Each attribute carries the four library fields: name, unit, value, description.
CSV files put the provider, module type and model name in `#` comment lines above the header.

### Port values (optional, since Dec 27, 2026)

A submission may give values on the ports of its module type, one row each, named
`<Port>.rate` or `<Port>.<property>` (the properties of the port's flow, in
`clean_database/library/flows.json`: `voltage` for Power). Unit: the flow's (kW for Power, kg/h for
LOX and Regolith, V for a voltage) or one that converts to it. Value: a number or a range.

```
ISRU_PowerPortIn.rate,kW,40..60,Power drawn by the plant.
ISRU_PowerPortIn.voltage,V,110 to 130,Bus voltage accepted.
ISRU_RegolithPortIn.rate,t/h,1.2..1.6,Regolith intake (stored as 1200–1600 kg/h).
```

In JSON or YAML a range can also be a list: `"value": [110, 130]`. A declared rate replaces the
rate the compatibility check computes from the model's attributes (`flow_rates.json`).

## Expected outcomes

- **Iteration 1 (fixed vocabulary):** the `_exact` files pass the gatekeeper and are stored as is.
  The `_own_terms` files are rejected, with a report listing unknown names and missing required fields.
- **Iteration 2 (semantic mapping):** the `_own_terms` files are mapped to library names and
  converted to library units, after user approval. Accepted names are stored as aliases, so a
  second submission of the same file is recognized without asking again.
  - `Speed` [km/h] maps to `hoursPerKm` [h/km] through an inversion (`hoursPerKm = 1 / Speed`),
    not a plain unit conversion.
  - `Crew capacity` and `Pressurized volume` have no library equivalent: they are proposed as
    new attributes and stay pending until a user decides.

## Same values in library units

| Rover attribute | Value | | Habitat attribute | Value |
|---|---|---|---|---|
| maxCapacity | 3500 kg | | constantPowerRate | 4.2 kW |
| batteryCapacity | 120 kWh | | dims (L × W × H) | 12 × 6 × 5 m |
| energyPerKmPerKg | 2.8e-4 kWh/km/kg | | cadVolumeM3 | 300 m³ |
| hoursPerKm | 3.3333 h/km (0.3 km/h) | | cadSurfaceAreaM2 | 330 m² |
| dims (L × W × H) | 4.2 × 2.6 × 2.1 m | | | |

Against the ISRU_Mission requirements, the rover fails LSP1_2_1 (cargo capacity ≥ 5000 kg)
and passes LSP1_2_4 (battery ≥ 100 kWh); the habitat passes LSP1_8_1 (continuous power ≤ 5 kW).

## Second rover (step d: query and model choice)

`regolith_haulage_inc_rover_exact.csv` (fictional stakeholder C, RHI Mule M-50) gives the library a
second RegolithRover to choose from: 5000 kg, 150 kWh, 3.5e-4 kWh/km/kg, 1 h/km (1 km/h),
dims 5.1 × 3.0 × 2.4 m. It passes LSP1_2_1 (cargo ≥ 5000 kg) where the LML Hauler R-35 fails,
and is faster but uses more energy per tonne-km.

## DoE / tradespace test models (`doe/`, Dec 25, 2026)

Fictional models written by `tools/make_doe_submissions.py` (run it again to rewrite them),
for testing a design of experiments on ISRU_Mission. Each file starts from a library
submission of the same type above and changes the values that drive the DES, so that
the models trade one thing against another. Some models break a static requirement of
ISRU_Mission on purpose, to test pruning before a DoE. All 15 are stored in the
library since Dec 28, 2026 (v1 each).

| Module type | Models (file stem) | Breaks a static requirement |
|---|---|---|
| RegolithRover | `selene_rovers_sr_light_3`, `selene_rovers_sr_hauler_6`, `mare_logistics_ml_titan_9`, `mare_logistics_ml_sprint_5` | SR Light 3: LSP1_2_1, LSP1_2_4 |
| LOXRover | `cryo_mobility_cm_tanker_5`, `cryo_mobility_cm_tanker_8`, `mare_logistics_ml_cryo_light_3` | ML Cryo Light 3: LSP1_3_1, LSP1_3_2 |
| ISRUPlant | `ilmenox_ix_1200_compact`, `ilmenox_ix_2400`, `oxyflow_of_3200_high_yield` | IX-1200 Compact: LSP1_1_1 |
| SolarPowerSystem | `helio_lunar_hl_80`, `helio_lunar_hl_150`, `photon_basin_pb_300` | HL-80: LSP1_6_1, LSP1_6_2 |
| HabitationModule | `habitat_systems_co_h_2_compact`, `regolith_dwellings_rd_8` | RD-8: LSP1_8_1 |

All 15 pass the gatekeeper (iteration 1). With the models already in the library, the five
types give 6 × 4 × 4 × 4 × 3 = 1,152 combinations, and 4 × 3 × 3 × 3 × 2 = 216 after removing
the models that break a static requirement (the library's `LML Hauler R-35` breaks LSP1_2_1 too).
Stored with `python -X utf8 -m S24.library.store examples/submissions/doe/<file>.csv` (to store a changed file again as a new version, same command).

### Port values (Dec 28, 2026, ports plan step 7)

The solar arrays, plants and habitats also give port values (`<Port>.voltage`, and the
power the plants draw, `ISRU_PowerPortIn.rate`). A solar array gives the voltage range its
bus can take; a consumer gives the range it accepts. A link is compatible when the
supplier's range lies within the consumer's, uncertain when it can go outside it, and
blocked (`mismatch`) when the ranges do not meet.

| Model | Port values |
|---|---|
| HL-80 | bus 118–122 V |
| HL-150 | bus 115–125 V |
| PB-300 | bus 270–290 V: **incompatible on purpose** with every plant and habitat |
| IX-1200 Compact | accepts 110–130 V, draws 30–45 kW |
| IX-2400 | accepts 112–128 V, draws 60–80 kW |
| OF-3200 High Yield | accepts 117–123 V (HL-150 is then uncertain), draws 90–120 kW |
| H-2 Compact | accepts 110–130 V |
| RD-8 | accepts 100–140 V |

Of the 3 × 3 × 2 = 18 solar × plant × habitat combinations, the 6 with PB-300 block Run DES,
and HL-150 with OF-3200 is uncertain. `tests/test_library_doe_ports.py` stores the 15 models in
a copy of the library and checks every combination on ISRU_Mission, in Python and in the page's JS.
