# Step 4: library models in ISRU_Mission

Two fictional library models replace the current rover and habitat of `ISRU_Mission`:

| Part | Library model | Main values (before → after) |
|---|---|---|
| `RegolithRover` | `lunar-mobility-lab-lml-hauler-r-35` (LML Hauler R-35) | capacity 5000 → 3500 kg; battery 100 → 120 kWh; energy 0.00034 → 0.00028 kWh/km/kg; 5 → 3.3333 h/km (0.3 km/h); size 5×3×3 → 4.2×2.6×2.1 m |
| `HabitationModule` | `habitat-systems-co-hsc-surface-habitat-h-4` (HSC Surface Habitat H-4) | power 5 → 4.2 kW; size 20×10×8 → 12×6×5 m |

## What was changed

- `clean_database/sysml/ISRU_Mission.sysml`: values written into the two parts, each marked
  `// LIBRARY MODEL: <model_id>`. The parts' `AUTO CAD METADATA` blocks now hold the models'
  declared CAD values; the values computed from the previous CAD files (Viper Rover.STEP,
  habitationmodule.usdc) are removed.
- `clean_database/json/ISRU_Mission/` and `outputs/scenarios/ISRU_Mission/graph.json`: the two
  parts' dimensions, attributes and metadata, rebuilt from the SysML. Placements, routes and the
  other parts are unchanged.
- Code: `S24/library/scenario_writer.py` (write a model into a scenario),
  `S24/library/scenario_overrides.py` (scenario settings that replace library values),
  `tools/run_des_local.py` (run the DES on this computer), `tests/test_library_scenario.py`.

```
python -m S24.library.scenario_writer ISRU_Mission lunar-mobility-lab-lml-hauler-r-35 habitat-systems-co-hsc-surface-habitat-h-4
python tools/run_des_local.py outputs/scenarios/ISRU_Mission/des_results.json out.json \
    --library RegolithRover=lunar-mobility-lab-lml-hauler-r-35 \
    --library HabitationModule=habitat-systems-co-hsc-surface-habitat-h-4 --use-library-values
```

## Main finding: the DES ignores most library values

All runs reuse the inputs of the last saved run (`des_results.json`: 2 regolith rovers, 2 LOX
rovers, 2 plants, 60 h). The local run of the unchanged scenario reproduces the saved results
exactly.

With the library values in the files and the scenario settings unchanged, **every MoE is
identical to before**. The ISRU engine takes these values from the scenario settings, not from the
module files:

| Library value | Replaced by (scenario setting) | Value used |
|---|---|---|
| `maxCapacity` 3500 kg | rover payload (`roverPayloadsKg`, sent as `max_capacity_kg`) | 4000 kg: **the rover is loaded above its rated capacity, without any error** |
| `energyPerKmPerKg` 0.00028 | DES form slider "rover energy", shared by all rover types | 0.00034 |
| `hoursPerKm` 3.3333 (0.3 km/h) | DES form slider "rover speed", shared by all rover types | 0.5 (2 km/h) |
| `constantPowerRate` 4.2 kW | the habitat power profile (`power_models`, average mode) | 5 kW average |

Only `batteryCapacity` (120 kWh) reaches the simulation. This is now listed by
`find_overrides`, as the rule "library value by default, override shown" proposes.

## Results with the library values used

| MoE | Before | Capacity 3500 kg only | Energy 0.00028 only | Speed 0.3 km/h only | Habitat 4.2 kW only | All library values |
|---|---|---|---|---|---|---|
| LOX produced (kg) | 455.02 | 404.46 | 455.02 | 70.78 | 455.02 | 50.56 |
| LOX delivered (kg) | 404.46 | 303.35 | 404.46 | 0 | 404.46 | 0 |
| Regolith received (kg) | 180 000 | 160 000 | 180 000 | 28 000 | 180 000 | 20 000 |
| ISRU energy (kWh) | 12 305.82 | 11 091.41 | 12 305.82 | 2 312.68 | 12 305.82 | 1 518.47 |
| Regolith rover energy (kWh) | 167.04 | 146.16 | 137.56 | 28.08 | 167.04 | 20.24 |
| System demand (kWh) | 12 849.04 | 11 397.24 | 12 849.04 | 2 854.89 | 12 781.84 | 1 993.45 |

- **Speed dominates.** At 0.3 km/h instead of 2 km/h, the rovers bring 84 % less regolith; the
  plants never reach the 100 kg LOX transport threshold, so no LOX is delivered.
- **Capacity** costs 11 % of the regolith and 25 % of the delivered LOX.
- **Energy** lowers the rover energy by 18 % but changes no production MoE (power is not
  limiting in this scenario).
- **Habitat** power lowers the habitat energy from 315 to 247.8 kWh.
- The rover also fails requirement LSP1_2_1 (capacity ≥ 5000 kg): the SysML links it
  (`satisfy`), but nothing checks it yet (task 2).

## Web page: the DES settings now start from the modules

So that modules can be compared, `ScenarioIndex.html` now fills the module-related DES settings
from the active modules' SysML values (graph.json):

| Setting | Module value |
|---|---|
| Rover payload, per flow | rover `maxCapacity` |
| Rover energy coefficient | `energyPerKmPerKg` of the regolith rover (else the LOX rover) |
| Flat-terrain rover speed | 1 / `hoursPerKm` |
| Module power, Average mode | the module's power attribute (habitat: `constantPowerRate`) |

- A value the user changes is kept as an override (`scenario_logic.moduleValueOverrides`, saved
  with the scenario). It is flagged in orange next to the control with the module value and a
  "Use module value" button.
- A payload above the module capacity blocks the run (validation error). The regolith rover
  capacity is now sent to the DES as `max_capacity_kg` and the payload as `rover_load_kg`.
- Scenarios saved before this change take the module values (their stored slider values are not
  treated as overrides).
- Energy and speed are still shared by every rover type; the page says which rover module's
  value is not used.
- Profile and Equation power modes are unchanged (they are scenario choices).

Checked in headless Edge on ISRU_Mission: payload 3500 kg, energy 0.00028, speed 0.30 km/h,
habitat 4.2 kW; edits saved, reloaded and reset; values follow when the module values change.
In ISRU_Mission the LOX rover payload becomes 5000 kg (its module capacity) instead of 4000 kg.

## Open points

1. **Shared rover settings**: energy and speed apply to every rover type; a library LOX rover
   cannot keep its own values. Per-type settings are needed (page and DES engine).
2. **CAD**: the rover and habitat still point to the previous geometry files (placeholders). An
   online Run DES recomputes the CAD block from those files and would replace the declared CAD
   values; a CAD file from the stakeholder (or a "no CAD" flag) is needed.
3. **The online tool reads `abrunier3/ECLIPSE_2.0` main**, so these changes are visible only
   locally until merged.
