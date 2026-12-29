# Tradespace study (DoE)

*Reference for the tradespace study added in step g (Dec 29, 2026, branch `florent-tradespace`). Design notes and history: `docs/TRADESPACE_PLAN.md` (French). Method and equations: `docs/TRADESPACE_METHOD.md` (French).*

A tradespace study runs the DES once for each combination of library models (one model per module type) on one scenario, with the settings of that scenario's last Run DES. It then ranks the combinations on two criteria, finds the Pareto front, and flags which combinations meet the requirements.

## What a study does

1. **Candidates per type.** For each active module type of the scenario, the candidates are the latest versions of the accepted library models of that type. A model is left out, with the reason, when:
   - it lacks a value the DES requires (`required_values` in the library index);
   - it breaks a static requirement of the scenario SysML (for example `processingRate >= 1600`);
   - the user did not tick it, or excluded it.
2. **Combinations.** All combinations of the remaining candidates (full factorial). Above `max_runs` (2,000 by default), a random sample of `max_runs` combinations, reproducible with a seed.
3. **Compatibility.** A combination is **blocked**, and not run, when the port check finds a blocking problem between two linked modules (a missing port, or a value mismatch such as an incompatible voltage). This needs the scenario logic of Urban Planning (placed modules and links). Without it, the study runs every combination and adds a warning that compatibility was not checked.
4. **Runs.** Each remaining combination is simulated with the same engine and settings as Run DES. A run that stops in the engine (for example "POWER FAILURE") is kept as failed, with its error.
5. **Results.** For each successful run: the MoEs, the two criteria, the result requirements, and whether it is **feasible** (no result requirement broken). The Pareto front is computed over all successful runs, and again over the feasible runs only.

Runs are cached per scenario: a combination whose inputs, model assets and requirements have not changed is read from the cache instead of being simulated again.

## Criteria

Two criteria, each an MoE of the ISRU engine with a goal (`max` or `min`). The defaults are:

| Axis | MoE | Goal |
|---|---|---|
| X | `Total_LOX_Produced_kg` (LOX produced) | max |
| Y | `Total_System_Demand_kWh` (total energy demand) | min |

LOX produced replaced LOX delivered as the default X criterion on Dec 29: on the reference mission, LOX delivered takes only two values (0 or 202 kg), so the front showed two options; LOX produced takes seven values (81 to 293 kg).

The other available MoEs are `Total_LOX_Delivered_kg`, `Total_LOX_Remaining_at_Plants_kg`, `Total_Regolith_Received_kg`, `Total_ISRU_Energy_Consumed_kWh`, `Total_Regolith_Rover_Energy_kWh` and `Total_LOX_Rover_Energy_kWh`.

## In the page

Section **5. Mission Tradespace Selection (DES)**, block **Tradespace Study (DoE)**, between the simulation results and Saved Scenario Comparison. Run DES must have been run once on the scenario: the study uses its settings.

1. **Choose the models.** One card per active module type lists its library models, ticked by default. A struck-through model would be left out by the study; hover over it to see why. The counter shows the number of runs and an estimate of the time, for example `2 × 3 × 3 × 3 × 4 = 216 runs · ~1 min`.
2. **Choose the criteria.** X axis and Y axis: an MoE and `max` or `min`.
3. **Click "Run study".** The page needs the GitHub token used for Run DES. It writes the request, starts the `run_tradespace.yml` workflow and shows its progress. The study appears when the workflow ends.
4. **Read the results.**
   - Summary: combinations, left out by static requirements, blocked, run, from the cache, failed; and the warnings.
   - Scatter plot: one point per distinct pair of values (larger, with "×n", when several combinations share it). Feasible runs are filled, others hollow. The Pareto front is the dashed staircase. Hover over a point to see its models.
   - Ranked table: the Pareto front first, then by X, then by Y. 25 rows, then "Show all".
   - Details: models left out, blocked combinations and failed runs, with their reasons.
5. **Apply a combination.** "Apply" on a table row sets its models in **4.2 Phase 0** (the model per type). Then run **Run DES** to simulate it in full, save it, and compare it with Saved Scenario Comparison.

Previous studies of the scenario stay in the list "Studies of this scenario". The latest is loaded when the page opens.

## From the command line

```bash
python -X utf8 -m S24.tradespace outputs/scenarios/ISRU_Mission/des_results.json
```

The argument is the `des_results.json` of a Run DES (its inputs are used) or a DES inputs file. The study is written to `outputs/tradespace/<scenario>/<study_id>/study.json`, and the command prints the counts, warnings and Pareto fronts.

| Option | Meaning |
|---|---|
| `--select TYPE=MODEL[,MODEL...]` | Keep only these models for a type (`model_id` or `model_id@vN`). Repeatable. |
| `--exclude MODEL` | Leave a model out. Repeatable. |
| `--x MOE:max\|min`, `--y MOE:max\|min` | The two criteria (defaults above). |
| `--max-runs N` | Above N combinations, a random sample of N (default 2000). |
| `--seed N` | Seed of the sample. |
| `--no-cache` | Simulate every combination again. |
| `--out PATH` | Write the study elsewhere. |

## Workflow and request

The page writes a request to `outputs/tradespace/inbox/<request_id>.json` and starts `.github/workflows/run_tradespace.yml` with the request id. The workflow runs `python -m S24.tradespace.request <request_id>`, then commits `outputs/tradespace/`.

```json
{
  "request_id": "ISRU_Mission-1798500000000-ab12",
  "scenario": "ISRU_Mission",
  "selected": {"SolarPowerSystem": ["helio-lunar-hl-150"]},
  "exclude": ["photon-basin-pb-300"],
  "criteria": [{"moe": "Total_LOX_Produced_kg", "goal": "max"},
               {"moe": "Total_System_Demand_kWh", "goal": "min"}],
  "max_runs": 2000,
  "seed": 0
}
```

Only `request_id` and `scenario` are required. `inputs` (the DES inputs) can be given too; by default the study uses those of `outputs/scenarios/<scenario>/des_results.json`. `max_runs` is capped at 5,000 (about 40 minutes, within the workflow's 60-minute limit).

The answer is always written, even for an invalid request, to `outputs/tradespace/inbox/<request_id>.result.json`: `request_id`, `status` (`success` or `error`), `study` (path of `study.json`), `counts` and `messages`. The request file is removed.

A workflow that exists only on a non-default branch cannot be started through the API until GitHub has seen it run once. On a fork, push the branch once with a `push` trigger (this was done with a throwaway branch on Dec 29).

## Files

```text
S24/tradespace/
  factors.py       candidates per type, models left out and why
  enumerate.py     full factorial or random sample
  runner.py        one DES run per combination, with the cache
  study.py         criteria, Pareto front, study.json
  request.py       a study requested from the page
  __main__.py      command line
schemas/tradespace/study.schema.json
.github/workflows/run_tradespace.yml
outputs/tradespace/
  inbox/                         requests and answers
  <scenario>/cache.json          run cache of the scenario
  <scenario>/<study_id>/study.json
  .work/                         temporary scenario copies (not committed)
tests/test_tradespace.py          engine, enumeration, Pareto, small study, request
tests/test_tradespace_page.py     the page block in Edge
```

## study.json

The format is checked by `schemas/tradespace/study.schema.json`. Main keys:

- `study_id`, `scenario`, `engine`, `created_at`, `duration_s`;
- `design`: full factorial or sample, `max_runs`, seed;
- `factors`: the types with several models, with candidates and models left out (and why); `fixed`: the types with a single candidate;
- `counts`: `all`, `after_static`, `blocked`, `run`, `from_cache`, `failed`;
- `criteria`: key, label, MoE, unit, goal;
- `runs`: one entry per combination: `id`, `models`, `status` (`success`, `error` or `blocked`), `compatibility`, `moes`, `requirements`, `criteria`, `feasible`, `pareto`, `pareto_feasible`, `errors`;
- `pareto`, `pareto_feasible`: run ids on each front;
- `errors`, `warnings`.

## Example: the reference mission (Dec 29)

On `ISRU_Mission`, with the settings of a Run DES of Nov 5 and the library of Dec 28 (which includes 15 fictitious test models):

- 1,152 combinations, 216 after the static requirements, 60 blocked (incompatible voltage), 156 run, 54 stopped by a power failure, 102 successful.
- None is feasible: all of them break LSP1_1_4, LSP1_2_3 and LSP1_8_2.
- Pareto front (LOX produced, energy): 293 kg for 8,438 kWh, 144 kg for 4,330 kWh, 96 kg for 2,789 kWh.

Study: `outputs/tradespace/ISRU_Mission/20261229T021410Z-ISRU_Mission/study.json`. The same study run from the page on Dec 29 matched the local results.

## Limits

- One model per module type: the ISRU engine loads one model per type.
- Rover counts are not factors yet: the study keeps the counts of the scenario.
- The study uses the settings of the last Run DES: run one first.
- Compatibility is checked only when the scenario has its Urban Planning logic.
- No combination is feasible on the reference mission today, so the feasible front is empty.
- The choice of default criteria is still open for the team.
