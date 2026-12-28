"""Write fictional model submissions for testing a DoE / tradespace on ISRU_Mission.

Each file starts from an existing library submission of the same module type
(examples/submissions/) and changes the values that drive the DES, so that the
models trade one thing against another (light and fast, heavy and slow, high
yield and high energy...). A few models break a static requirement of
ISRU_Mission on purpose, to test pruning before a DoE.

Port values (ports plan, step 7): the solar arrays, ISRU plants and habitats also
declare values on their Power ports: the bus voltage a solar array gives, the
voltage a consumer accepts, and the power a plant draws. One solar array
(PB-300, a 270-290 V bus) is incompatible on purpose: every link it feeds is
blocked (status mismatch), so the DoE must prune it.

All providers and systems are fictional.

    python -X utf8 tools/make_doe_submissions.py          # writes examples/submissions/doe/
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/submissions"
TARGET = SOURCE / "doe"

TEMPLATES = {
    "RegolithRover": "lunar_mobility_lab_rover_exact.csv",
    "LOXRover": "eclipse_baseline_LOXRover.csv",
    "ISRUPlant": "eclipse_baseline_ISRUPlant.csv",
    "SolarPowerSystem": "eclipse_baseline_SolarPowerSystem.csv",
    "HabitationModule": "habitat_systems_co_habitat_exact.yaml",
}

# (file stem, provider, model name, purpose, {attribute: value})
MODELS = {
    "RegolithRover": [
        ("selene_rovers_sr_light_3", "Selene Rovers (fictional)", "SR Light 3",
         "light and fast; breaks LSP1_2_1 (capacity) and LSP1_2_4 (battery)",
         {"maxCapacity": 3000, "batteryCapacity": 80, "energyPerKmPerKg": 0.00022, "hoursPerKm": 2.5,
          "slopeSpeedPenaltyPerDeg": 0.04, "RegolithRover_dims.length": 3.5, "RegolithRover_dims.width": 2.2,
          "RegolithRover_dims.height": 1.6}),
        ("selene_rovers_sr_hauler_6", "Selene Rovers (fictional)", "SR Hauler 6",
         "balanced", {"maxCapacity": 6000, "batteryCapacity": 150, "energyPerKmPerKg": 0.00030, "hoursPerKm": 4,
                      "slopeSpeedPenaltyPerDeg": 0.05, "RegolithRover_dims.length": 5.0,
                      "RegolithRover_dims.width": 3.0, "RegolithRover_dims.height": 2.2}),
        ("mare_logistics_ml_titan_9", "Mare Logistics (fictional)", "ML Titan 9",
         "heavy and slow", {"maxCapacity": 9000, "batteryCapacity": 220, "energyPerKmPerKg": 0.00038, "hoursPerKm": 6,
                            "slopeSpeedPenaltyPerDeg": 0.07, "RegolithRover_dims.length": 7.0,
                            "RegolithRover_dims.width": 3.8, "RegolithRover_dims.height": 2.8}),
        ("mare_logistics_ml_sprint_5", "Mare Logistics (fictional)", "ML Sprint 5",
         "fast at the capacity limit", {"maxCapacity": 5000, "batteryCapacity": 120, "energyPerKmPerKg": 0.00026,
                                        "hoursPerKm": 2.0, "slopeSpeedPenaltyPerDeg": 0.06,
                                        "RegolithRover_dims.length": 4.5, "RegolithRover_dims.width": 2.6,
                                        "RegolithRover_dims.height": 1.9}),
    ],
    "LOXRover": [
        ("cryo_mobility_cm_tanker_5", "Cryo Mobility (fictional)", "CM Tanker 5",
         "balanced", {"maxCapacity": 5000, "batteryCapacity": 110, "energyPerKmPerKg": 0.00032, "hoursPerKm": 4.5}),
        ("cryo_mobility_cm_tanker_8", "Cryo Mobility (fictional)", "CM Tanker 8",
         "large tank, slower", {"maxCapacity": 8000, "batteryCapacity": 180, "energyPerKmPerKg": 0.00036,
                                "hoursPerKm": 5.5, "LOXRover_dims.length": 6.5, "LOXRover_dims.width": 3.4}),
        ("mare_logistics_ml_cryo_light_3", "Mare Logistics (fictional)", "ML Cryo Light 3",
         "light and fast; breaks LSP1_3_1 (capacity) and LSP1_3_2 (battery)",
         {"maxCapacity": 3000, "batteryCapacity": 90, "energyPerKmPerKg": 0.00025, "hoursPerKm": 3,
          "LOXRover_dims.length": 4.0, "LOXRover_dims.width": 2.4}),
    ],
    "ISRUPlant": [
        ("ilmenox_ix_1200_compact", "Ilmenox (fictional)", "IX-1200 Compact",
         "small and frugal; breaks LSP1_1_1 (processing rate >= 1600)",
         {"processingRate": 1200, "conversionEfficiency": 0.0025, "reactorEnergyCoeff": 0.36,
          "processingBatch": 3000, "inputStorageCapacity": 15000, "ISRUPlant_dims.length": 14,
          "ISRUPlant_dims.width": 10, "ISRUPlant_dims.height": 6}),
        ("ilmenox_ix_2400", "Ilmenox (fictional)", "IX-2400",
         "faster, more energy", {"processingRate": 2400, "conversionEfficiency": 0.0026, "reactorEnergyCoeff": 0.40,
                                 "electrolysisEnergyCoeff": 8.0, "processingBatch": 6000,
                                 "inputStorageCapacity": 30000, "ISRUPlant_dims.length": 24,
                                 "ISRUPlant_dims.width": 16}),
        ("oxyflow_of_3200_high_yield", "Oxyflow (fictional)", "OF-3200 High Yield",
         "highest rate and yield, highest energy",
         {"processingRate": 3200, "conversionEfficiency": 0.0030, "reactorEnergyCoeff": 0.45,
          "electrolysisEnergyCoeff": 7.8, "liquefactionEnergyCoeff": 1.1, "processingBatch": 8000,
          "inputStorageCapacity": 40000, "loxStorageEnergyCoeff": 0.25, "ISRUPlant_dims.length": 30,
          "ISRUPlant_dims.width": 20, "ISRUPlant_dims.height": 10}),
    ],
    "SolarPowerSystem": [
        ("helio_lunar_hl_80", "Helio Lunar (fictional)", "HL-80",
         "small; breaks LSP1_6_1 (power output >= 100 kW) and LSP1_6_2 (battery >= 500 kWh)",
         {"powerOutput": 80.0, "batteryCapacity": 400.0, "batteryCharge": 400.0,
          "SolarPowerSystem_dims.length": 20.0, "SolarPowerSystem_dims.width": 20.0}),
        ("helio_lunar_hl_150", "Helio Lunar (fictional)", "HL-150",
         "medium", {"powerOutput": 150.0, "batteryCapacity": 800.0, "batteryCharge": 800.0,
                    "SolarPowerSystem_dims.length": 30.0, "SolarPowerSystem_dims.width": 30.0}),
        ("photon_basin_pb_300", "Photon Basin (fictional)", "PB-300",
         "large, slightly degraded", {"powerOutput": 300.0, "powerDegradationFactor": 0.95,
                                      "batteryCapacity": 1500.0, "batteryCharge": 1500.0,
                                      "batteryDegradationFactor": 0.97, "SolarPowerSystem_dims.length": 45.0,
                                      "SolarPowerSystem_dims.width": 40.0}),
    ],
    "HabitationModule": [
        ("habitat_systems_co_h_2_compact", "Habitat Systems Co. (fictional stakeholder B)", "HSC Compact Habitat H-2",
         "small crew, low power", {"constantPowerRate": 2.5, "HabitationModule_dims.length": 8,
                                   "HabitationModule_dims.width": 5, "HabitationModule_dims.height": 4}),
        ("regolith_dwellings_rd_8", "Regolith Dwellings (fictional)", "RD-8",
         "large crew, high power; breaks LSP1_8_1 (constant power <= 5 kW)", {"constantPowerRate": 7.0, "HabitationModule_dims.length": 18,
                                    "HabitationModule_dims.width": 8, "HabitationModule_dims.height": 6}),
    ],
}


SOLAR_PORTS = ["Power_PowerPortOutToPropellantDepot", "Power_PowerPortOutToISRUPlant",
               "Power_PowerPortOutToHabitationModule", "Power_PowerPortOutToLaunchLandingZone",
               "Power_PowerPortOutToISRUExcavation"]


def solar_voltage(low, high, note):
    return [(f"{port}.voltage", "V", f"{low}..{high}", note) for port in SOLAR_PORTS]


# Port values per model (file stem): (attribute, unit, value or "min..max", description).
PORT_VALUES = {
    "helio_lunar_hl_80": solar_voltage(118, 122, "Bus voltage range (regulated 120 V bus)."),
    "helio_lunar_hl_150": solar_voltage(115, 125, "Bus voltage range (120 V bus)."),
    "photon_basin_pb_300": solar_voltage(270, 290, "Bus voltage range (high-voltage bus; incompatible on purpose)."),
    "ilmenox_ix_1200_compact": [("ISRU_PowerPortIn.voltage", "V", "110..130", "Input voltage accepted."),
                                ("ISRU_PowerPortIn.rate", "kW", "30..45", "Electrical power drawn.")],
    "ilmenox_ix_2400": [("ISRU_PowerPortIn.voltage", "V", "112..128", "Input voltage accepted."),
                        ("ISRU_PowerPortIn.rate", "kW", "60..80", "Electrical power drawn.")],
    "oxyflow_of_3200_high_yield": [("ISRU_PowerPortIn.voltage", "V", "117..123", "Input voltage accepted (narrow)."),
                                   ("ISRU_PowerPortIn.rate", "kW", "90..120", "Electrical power drawn.")],
    "habitat_systems_co_h_2_compact": [("Habitation_PowerPortIn.voltage", "V", "110..130", "Input voltage accepted.")],
    "regolith_dwellings_rd_8": [("Habitation_PowerPortIn.voltage", "V", "100..140", "Input voltage accepted.")],
}


def template_rows(module_type: str):
    """(attribute rows as dicts, list of attribute names) of the template submission."""
    path = SOURCE / TEMPLATES[module_type]
    if path.suffix == ".yaml":
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        rows = [{"Attribute name": a["name"], "Unit": a.get("unit", ""), "Value": a["value"],
                 "Description": a.get("description", "")} for a in data["attributes"]]
    else:
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
        rows = list(csv.DictReader(io.StringIO("\n".join(lines))))
    return rows


def render(module_type, provider, model_name, purpose, overrides, port_values=()) -> str:
    rows = template_rows(module_type)
    names = {row["Attribute name"] for row in rows}
    unknown = set(overrides) - names
    if unknown:
        raise ValueError(f"{model_name}: {sorted(unknown)} not in the {module_type} template")
    out = io.StringIO()
    out.write(f"# provider: {provider}\n# module_type: {module_type}\n# model_name: {model_name}\n")
    out.write("# vocabulary: library (exact attribute names and units)\n")
    out.write(f"# note: fictional model for DoE / tradespace tests ({purpose}). Written by tools/make_doe_submissions.py\n")
    writer = csv.DictWriter(out, fieldnames=["Attribute name", "Unit", "Value", "Description"], lineterminator="\n")
    writer.writeheader()
    for row in rows:
        row = dict(row)
        if row["Attribute name"] in overrides:
            row["Value"] = overrides[row["Attribute name"]]
        writer.writerow(row)
    for name, unit, value, description in port_values:
        writer.writerow({"Attribute name": name, "Unit": unit, "Value": value, "Description": description})
    return out.getvalue()


def main() -> int:
    TARGET.mkdir(parents=True, exist_ok=True)
    written = []
    for module_type, models in MODELS.items():
        for stem, provider, model_name, purpose, overrides in models:
            path = TARGET / f"{stem}.csv"
            path.write_text(render(module_type, provider, model_name, purpose, overrides, PORT_VALUES.get(stem, ())),
                            encoding="utf-8")
            written.append(path)
    for path in written:
        print(path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
