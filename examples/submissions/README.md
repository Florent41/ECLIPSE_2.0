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
