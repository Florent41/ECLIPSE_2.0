"""Module values of a DES run come from the chosen library models only (step 4).

Rule (user decision, Dec 23, 2026): every module of a DES run takes its values
from the library model chosen for its type. A scenario setting cannot replace
them, a module without a chosen model stops the run, and so does a model that
lacks a value its type requires. This module

- checks the chosen models before the run (``check_library_models``);
- lists the settings of a DES run that differ from the models' values
  (``find_overrides``), to report what the page sent;
- builds the DES inputs that carry the models' values (``apply_library_values``).

The ISRU engine (``ISRU_DES_Model_V5_2_PV``) reads these values from the
scenario config, not from the module file, so they are set there:

- rover capacity, payload, energy, speed and slope penalty: ``rovers.<flow>.max_capacity_kg``,
  ``regolith.rover_load_kg`` (the payload is the model capacity),
  ``rovers.<flow>.energy_kwh_per_km_per_kg``, ``rovers.<flow>.flat_speed_kph`` and
  ``rovers.<flow>.slope_speed_penalty_per_deg``;
- ISRU plant: ``isru.processing_rate_kg_hr``, ``isru.conversion_efficiency``,
  ``isru.lox_storage_energy_kwh_per_kg_hr``, ``regolith.plant_batch_kg`` and
  ``regolith.plant_input_capacity_kg``;
- solar power system: ``power.supply.*``;
- habitat: ``power.continuous_load_kw.habitation`` (its power profile is removed);
- launch and landing zone: ``power.continuous_load_kw.landing_zone_utilities``
  and ``power.landing_zone_chilling_kw_per_kg``.

The page power profile (``power.module_models``) of every module with a model is
removed: its power comes from the model values only.

The other values are read from the module file, which ``write_model_to_scenario``
fills from the model (scenario JSON files only, not the SysML), under
``scenario.json_asset_root``.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from S24.library.schema import load_module_schema
from S24.library.store import LibraryModel, load_model

ROVER_FLOWS = {"RegolithRover": "regolith", "LOXRover": "lox"}
ISRU_REGOLITH = {
    "processingBatch": "plant_batch_kg",
    "inputStorageCapacity": "plant_input_capacity_kg",
}
SOLAR_SUPPLY = {
    "powerOutput": "power_output_kw",
    "batteryCapacity": "battery_capacity_kwh",
    "batteryCharge": "initial_battery_charge_kwh",
}
_TOLERANCE = 1e-9


@dataclass
class Override:
    part: str
    attribute: str
    unit: str
    library_value: Any
    scenario_value: Any
    setting: str
    note: str = ""
    severity: str = "override"  # "override": replaced; "conflict": the scenario asks more than the model allows

    def to_dict(self):
        return dict(self.__dict__)


def check_library_models(parts, library_models: Dict[str, str], root=None):
    """Load the model chosen for each part and return ``(models, errors)``.

    ``parts`` are the active parts of the scenario, named by module type.
    ``library_models`` maps a part to ``model_id`` or ``model_id@vN``. An error is
    returned for a part with no chosen model, a part whose type has no library
    schema, a model that cannot be loaded or is of another type, and a model
    that lacks a value its type requires.
    """
    models: Dict[str, LibraryModel] = {}
    errors: List[str] = []
    for part in parts:
        part = str(part)
        try:
            schema = load_module_schema(part, root)
        except Exception:
            errors.append(f"{part}: no library module type of this name, so no library model can give its values.")
            continue
        model_ref = (library_models or {}).get(part)
        if not model_ref:
            errors.append(f"{part}: no library model chosen.")
            continue
        try:
            model = load_model(str(model_ref), root)
        except Exception as exc:
            errors.append(f"{part}: library model {model_ref} cannot be loaded: {exc}")
            continue
        if model.record.module_type != part:
            errors.append(f"{part}: library model {model.ref} is a {model.record.module_type}.")
            continue
        missing = [spec for spec in schema.required() if model.value(spec.name) is None]
        if missing:
            names = ", ".join(f"{spec.name} ({spec.unit})" for spec in missing)
            errors.append(f"{part}: library model {model.ref} has no value for {names}, required by the {part} type.")
            continue
        models[part] = model
    return models, errors


def scenario_config_of(des_inputs: Dict[str, Any]) -> Dict[str, Any]:
    raw = des_inputs.get("scenario_config") or {}
    return json.loads(raw) if isinstance(raw, str) else copy.deepcopy(raw)


def find_overrides(des_inputs: Dict[str, Any], models: Dict[str, LibraryModel]) -> List[Override]:
    """Settings in ``des_inputs`` that replace values of the library models placed in ``models`` (part -> model)."""
    config = scenario_config_of(des_inputs)
    rovers = config.get("rovers", {})
    found: List[Override] = []

    def compare(part, model, attribute, scenario_value, setting, note=""):
        value = model.value(attribute)
        if value is None or scenario_value is None:
            return
        if _same(value.value, scenario_value):
            return
        found.append(Override(part, attribute, value.unit, value.value, scenario_value, setting, note))

    for part, model in models.items():
        module_type = model.record.module_type
        if module_type in ROVER_FLOWS:
            flow = ROVER_FLOWS[module_type]
            capacity = (rovers.get(flow) or {}).get("max_capacity_kg", rovers.get("max_capacity_kg"))
            compare(part, model, "maxCapacity", capacity, f"rovers.{flow}.max_capacity_kg",
                    "the scenario payload is used as the rover capacity")
            library_capacity = model.value("maxCapacity")
            load = (config.get("regolith") or {}).get("rover_load_kg") if flow == "regolith" else capacity
            if library_capacity is not None and load is not None and float(load) > float(library_capacity.value):
                found.append(Override(
                    part, "maxCapacity", library_capacity.unit, library_capacity.value, load,
                    f"{flow} payload", f"the scenario loads {load} kg on a rover rated for {library_capacity.value} kg",
                    severity="conflict"))
            flow_rovers = rovers.get(flow) or {}
            energy = flow_rovers.get("energy_kwh_per_km_per_kg",
                                     des_inputs.get("Rover_Energy_Consumption", rovers.get("energy_kwh_per_km_per_kg")))
            compare(part, model, "energyPerKmPerKg", _number(energy), f"rovers.{flow}.energy_kwh_per_km_per_kg",
                    "DES form value")
            compare(part, model, "hoursPerKm", _hours_per_km(des_inputs, rovers, flow_rovers),
                    f"rovers.{flow}.flat_speed_kph", "DES form speed")
            compare(part, model, "slopeSpeedPenaltyPerDeg",
                    _number(flow_rovers.get("slope_speed_penalty_per_deg", rovers.get("slope_speed_penalty_per_deg"))),
                    f"rovers.{flow}.slope_speed_penalty_per_deg")
        elif module_type == "ISRUPlant":
            isru = config.get("isru") or {}
            compare(part, model, "processingRate",
                    _number(isru.get("processing_rate_kg_hr", des_inputs.get("ISRU_Plant_Processing_Rate"))),
                    "isru.processing_rate_kg_hr")
            compare(part, model, "conversionEfficiency", _number(isru.get("conversion_efficiency")),
                    "isru.conversion_efficiency")
            compare(part, model, "loxStorageEnergyCoeff", _number(isru.get("lox_storage_energy_kwh_per_kg_hr")),
                    "isru.lox_storage_energy_kwh_per_kg_hr")
            regolith = config.get("regolith") or {}
            for attribute, setting in ISRU_REGOLITH.items():
                compare(part, model, attribute, _number(regolith.get(setting)), f"regolith.{setting}")
        elif module_type == "SolarPowerSystem":
            supply = (config.get("power") or {}).get("supply") or {}
            for attribute, setting in SOLAR_SUPPLY.items():
                compare(part, model, attribute, _number(supply.get(setting)), f"power.supply.{setting}")
        elif module_type == "LaunchLandingZone":
            power = config.get("power") or {}
            compare(part, model, "utilitiesPowerRate",
                    _number((power.get("continuous_load_kw") or {}).get("landing_zone_utilities")),
                    "power.continuous_load_kw.landing_zone_utilities")
            compare(part, model, "chillingPowerPerKgLox", _number(power.get("landing_zone_chilling_kw_per_kg")),
                    "power.landing_zone_chilling_kw_per_kg")
        elif module_type == "HabitationModule":
            profile = ((config.get("power") or {}).get("module_models") or {}).get(part) \
                or ((config.get("power") or {}).get("module_models") or {}).get(module_type)
            constant = ((config.get("power") or {}).get("continuous_load_kw") or {}).get("habitation")
            if profile:
                mode = profile.get("mode", "profile")
                shown = profile.get("average_kw") if mode == "average" else f"{mode} profile"
                compare(part, model, "constantPowerRate", shown, f"power.module_models.{module_type}",
                        f"the scenario power profile ({mode}) replaces the constant draw")
            elif constant is not None:
                compare(part, model, "constantPowerRate", _number(constant), "power.continuous_load_kw.habitation")
    return found


def apply_library_values(des_inputs: Dict[str, Any], models: Dict[str, LibraryModel],
                         asset_root: Optional[str] = None) -> Dict[str, Any]:
    """Copy of ``des_inputs`` where the library values replace the scenario settings.

    ``asset_root``, when given, is where the engine reads the module files
    (``scenario.json_asset_root``): the scenario assets the models were written to.
    """
    inputs = copy.deepcopy(des_inputs)
    config = scenario_config_of(inputs)
    rovers = config.setdefault("rovers", {})
    if asset_root:
        config.setdefault("scenario", {})["json_asset_root"] = str(asset_root)

    for part, model in models.items():
        module_type = model.record.module_type
        if module_type in ROVER_FLOWS:
            flow = ROVER_FLOWS[module_type]
            capacity = _value(model, "maxCapacity")
            if capacity is not None:
                rovers.setdefault(flow, {})["max_capacity_kg"] = capacity
                rovers.setdefault("capacity_by_flow_kg", {})[flow] = capacity
                rovers["max_capacity_kg"] = max(
                    [capacity] + [float((rovers.get(f) or {}).get("max_capacity_kg", 0)) for f in ROVER_FLOWS.values()])
                if flow == "regolith":
                    # The payload per trip is the model capacity: no scenario setting replaces it.
                    config.setdefault("regolith", {})["rover_load_kg"] = capacity
            # Per rover type; the shared keys (old readers) follow the regolith rover.
            shared = flow == "regolith" or "RegolithRover" not in {m.record.module_type for m in models.values()}
            energy = _value(model, "energyPerKmPerKg")
            if energy is not None:
                rovers.setdefault(flow, {})["energy_kwh_per_km_per_kg"] = energy
                if shared:
                    rovers["energy_kwh_per_km_per_kg"] = energy
                    inputs["Rover_Energy_Consumption"] = energy
            hours = _value(model, "hoursPerKm")
            if hours:
                rovers.setdefault(flow, {})["flat_speed_kph"] = 1.0 / hours
                rovers[flow]["travel_time_hr_per_km"] = hours
                if shared:
                    rovers["travel_time_hr_per_km"] = hours
                    rovers["flat_speed_kph"] = 1.0 / hours
                    inputs["Rover_Travel_Time"] = hours
            slope = _value(model, "slopeSpeedPenaltyPerDeg")
            if slope is not None:
                rovers.setdefault(flow, {})["slope_speed_penalty_per_deg"] = slope
                if shared:
                    rovers["slope_speed_penalty_per_deg"] = slope
        elif module_type == "HabitationModule":
            power = config.setdefault("power", {})
            (power.get("module_models") or {}).pop(module_type, None)
            (power.get("module_models") or {}).pop(part, None)
            rate = _value(model, "constantPowerRate")
            if rate is not None:
                power.setdefault("continuous_load_kw", {})["habitation"] = rate
        elif module_type == "ISRUPlant":
            isru = config.setdefault("isru", {})
            rate = _value(model, "processingRate")
            if rate is not None:
                isru["processing_rate_kg_hr"] = rate
                inputs["ISRU_Plant_Processing_Rate"] = rate
            efficiency = _value(model, "conversionEfficiency")
            if efficiency is not None:
                isru["conversion_efficiency"] = efficiency
            storage = _value(model, "loxStorageEnergyCoeff")
            if storage is not None:
                isru["lox_storage_energy_kwh_per_kg_hr"] = storage
            for attribute, setting in ISRU_REGOLITH.items():
                value = _value(model, attribute)
                if value is not None:
                    config.setdefault("regolith", {})[setting] = value
        elif module_type == "SolarPowerSystem":
            supply = config.setdefault("power", {}).setdefault("supply", {})
            for attribute, setting in SOLAR_SUPPLY.items():
                value = _value(model, attribute)
                if value is not None:
                    supply[setting] = value
        elif module_type == "LaunchLandingZone":
            power = config.setdefault("power", {})
            (power.get("module_models") or {}).pop(module_type, None)
            (power.get("module_models") or {}).pop(part, None)
            utilities = _value(model, "utilitiesPowerRate")
            if utilities is not None:
                power.setdefault("continuous_load_kw", {})["landing_zone_utilities"] = utilities
            chilling = _value(model, "chillingPowerPerKgLox")
            if chilling is not None:
                power["landing_zone_chilling_kw_per_kg"] = chilling

    # A module with a library model takes its power from the model values only.
    module_models = (config.get("power") or {}).get("module_models") or {}
    for part, model in models.items():
        for key in [key for key in module_models
                    if key in (part, model.record.module_type) or key.startswith(f"{part}_")]:
            module_models.pop(key)

    inputs["scenario_config"] = json.dumps(config)
    return inputs


def format_overrides(overrides: List[Override]) -> str:
    if not overrides:
        return "No scenario setting replaces a library value."
    lines = []
    for item in overrides:
        tag = "CONFLICT" if item.severity == "conflict" else "OVERRIDE"
        lines.append(f"{tag:8} {item.part}.{item.attribute}: library {item.library_value} {item.unit}, "
                     f"scenario {item.scenario_value} ({item.setting}){': ' + item.note if item.note else ''}")
    return "\n".join(lines)


def _value(model: LibraryModel, name: str) -> Optional[float]:
    value = model.value(name)
    return None if value is None else float(value.value)


def _number(value) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _hours_per_km(des_inputs, rovers, flow_rovers=None) -> Optional[float]:
    speed = _number((flow_rovers or {}).get("flat_speed_kph", rovers.get("flat_speed_kph")))
    if speed and speed > 0:
        return round(1.0 / speed, 6)
    return _number(des_inputs.get("Rover_Travel_Time", rovers.get("travel_time_hr_per_km")))


def _same(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) <= _TOLERANCE * max(1.0, abs(float(a)))
    except (TypeError, ValueError):
        return a == b


def check_before_run(scenario_json_path, sysml_file, models: Dict[str, LibraryModel], root=None) -> dict:
    """Step 3 checks again before the DES runs, as the page shows them.

    Compatibility (S24/library/compatibility.py) of the scenario logic stored in the
    scenario JSON (placed instances, SysML interfaces, rover routes) with each type's
    chosen model; static requirements of the SysML (S24/sysml/requirements.py) against
    the models. Returns ``{"compatibility", "static_requirements", "errors", "warnings"}``:
    a link that cannot exist (status in ``BLOCKING``) is an error; rate gaps and broken
    static requirements are warnings (flag, not block: design point 2, decision 4).
    """
    from pathlib import Path

    from S24.library.compatibility import BLOCKING, check_network, network_from_scenario_logic
    from S24.sysml.requirements import check_static, read_requirements

    out = {"compatibility": None, "static_requirements": [], "errors": [], "warnings": []}
    refs = {part: model.ref for part, model in models.items()}
    path = Path(scenario_json_path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    logic = data.get("scenario_logic") or {}
    if logic.get("instances"):
        parts = {part.get("name"): part for part in data.get("parts", []) if part.get("name")}
        report = check_network(network_from_scenario_logic(logic, refs, parts=parts, root=root), root=root)
        out["compatibility"] = report.to_dict()
        for check in report.checks:
            text = f"Compatibility ({check.status}): {check.title}: {check.reason}"
            if check.status in BLOCKING:
                out["errors"].append(f"[ERROR] {text}")
            elif check.status == "surplus":
                out["warnings"].append(f"[INFO] {text}")
            elif check.status != "compatible":
                out["warnings"].append(f"[WARNING] {text}")
    else:
        out["warnings"].append("[WARNING] Compatibility not checked: the scenario has no Urban Planning "
                               "scenario logic (placed modules and routes).")

    sysml_path = Path(sysml_file)
    if sysml_path.is_file():
        values = {part: (model.ref, {v.name: v.value for v in model.all_values()}) for part, model in models.items()}
        checks = check_static(read_requirements(sysml_path, root), values)
        out["static_requirements"] = [check.to_dict() for check in checks]
        out["warnings"].extend(f"[WARNING] Requirement not met: {check.message}"
                               for check in checks if check.status == "not_met")
        out["warnings"].extend(f"[WARNING] Requirement not checked: {check.message}"
                               for check in checks if check.status == "no_value")
    return out
