"""Where scenario settings replace library values in the ISRU DES (step 4).

Proposed rule: the library value is the default; a scenario setting may
replace it, but the replacement is shown to the user. This module

- lists the settings of a DES run that replace a library model's values
  (``find_overrides``);
- builds the DES inputs that use the library values instead
  (``apply_library_values``).

It covers the ISRU engine (``ISRU_DES_Model_V5_2_PV``), which reads:

- the rover capacity from ``rovers.<flow>.max_capacity_kg`` (the payload set in
  the scenario), not from ``maxCapacity``;
- the rover energy from ``rovers.energy_kwh_per_km_per_kg`` (DES form slider),
  shared by every rover type;
- the rover speed from ``rovers.flat_speed_kph`` (or ``travel_time_hr_per_km``),
  also shared, not from ``hoursPerKm``;
- the habitat power from its power profile (``power.module_models``) or
  ``power.continuous_load_kw.habitation``, not from ``constantPowerRate``.

``batteryCapacity`` is the only value of these two models the engine takes
from the module file.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from S24.library.store import LibraryModel

ROVER_FLOWS = {"RegolithRover": "regolith", "LOXRover": "lox"}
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
            energy = des_inputs.get("Rover_Energy_Consumption", rovers.get("energy_kwh_per_km_per_kg"))
            compare(part, model, "energyPerKmPerKg", _number(energy), "rovers.energy_kwh_per_km_per_kg",
                    "DES form slider, applied to every rover type")
            compare(part, model, "hoursPerKm", _hours_per_km(des_inputs, rovers), "rovers.flat_speed_kph",
                    "DES form speed, applied to every rover type")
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


def apply_library_values(des_inputs: Dict[str, Any], models: Dict[str, LibraryModel]) -> Dict[str, Any]:
    """Copy of ``des_inputs`` where the library values are used instead of the scenario settings."""
    inputs = copy.deepcopy(des_inputs)
    config = scenario_config_of(inputs)
    rovers = config.setdefault("rovers", {})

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
                    regolith = config.setdefault("regolith", {})
                    regolith["rover_load_kg"] = min(float(regolith.get("rover_load_kg", capacity)), capacity)
            energy = _value(model, "energyPerKmPerKg")
            if energy is not None:
                rovers["energy_kwh_per_km_per_kg"] = energy
                inputs["Rover_Energy_Consumption"] = energy
            hours = _value(model, "hoursPerKm")
            if hours:
                rovers["travel_time_hr_per_km"] = hours
                rovers["flat_speed_kph"] = 1.0 / hours
                inputs["Rover_Travel_Time"] = hours
        elif module_type == "HabitationModule":
            power = config.setdefault("power", {})
            (power.get("module_models") or {}).pop(module_type, None)
            (power.get("module_models") or {}).pop(part, None)
            rate = _value(model, "constantPowerRate")
            if rate is not None:
                power.setdefault("continuous_load_kw", {})["habitation"] = rate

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


def _hours_per_km(des_inputs, rovers) -> Optional[float]:
    speed = _number(rovers.get("flat_speed_kph"))
    if speed and speed > 0:
        return round(1.0 / speed, 6)
    return _number(des_inputs.get("Rover_Travel_Time", rovers.get("travel_time_hr_per_km")))


def _same(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) <= _TOLERANCE * max(1.0, abs(float(a)))
    except (TypeError, ValueError):
        return a == b
