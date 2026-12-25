# Requirements store

Reserved for the requirements pipeline (task 2). Its format and requirement IDs are to be
agreed with the task-2 team, next to the Modules store (`../modules/`).

## `result_outputs.json` (Dec 25, 2026)

Which DES output answers each result requirement variable of the SysML
(`<module type>.<attribute>`, e.g. `RegolithRover.totalEnergyConsumed`), per DES engine.
Run DES uses it (`S24/sysml/requirements.py`, `check_results`) to write
`requirement_results` into `des_results.json`; the web page shows them under the results.
A requirement on a module type is checked on the fleet total of that type. Edit the file
to add or change a mapping: a variable with no mapping gives the verdict `no_output`.
Two mappings are uncertain and carry a `note` (`ISRUPlant.LOXStored`,
`ISRUPlant.totalEnergyConsumed`).
