"""Build the per-module-type library schemas from the attribute workbook.

Source: ECLIPSE_SysML_attributes_per_module (PDF export of the workbook),
transcribed by hand on 2026-12-13. The Excel file itself is not in the
repository.

Run from the repository root:

    python tools/build_library_schemas.py

It rewrites clean_database/library/schema/<ModuleType>.json. Checks:
tests/test_library_schemas.py (counts against the workbook summary, names
against clean_database/sysml/ECLIPSE_Project.sysml).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from S24.library.schema import STATUS_CATEGORY  # noqa: E402

SOURCE = "ECLIPSE_SysML_attributes_per_module (PDF export), transcribed 2026-12-13"
NONE = "—"   # no unit
FACTOR = "×"  # dimensionless factor
WATERTIGHT = "Only if the CAD mesh is watertight."

# Workbook issues proposed to the SysML template owner (see docs/LIBRARY_INGESTION_PLAN.md).
DIMS_INPUT = ("Labelled Auto (CAD), but the CAD is scaled to fit these dimensions: "
              "they are inputs, not values derived from the CAD.")
INITIAL_AS_COUNTER = "Initial value labelled Counter in the workbook; it is an input of the run."
DISTANCE_UNSPECIFIED = "Distance unit not specified in the workbook (m or km)."


def attr(name, unit, status, description, *, condition=None, issue=None):
    item = {"name": name, "unit": unit, "status": status, "description": description}
    if condition:
        item["condition"] = condition
    if issue:
        item["issue"] = issue
    return item


def cad_block(module, *, source_volume=False):
    """The Auto (CAD) attributes, identical for every module."""
    d = f"{module}_dims"
    items = [
        attr(f"{d}.length", "m", "auto_cad",
             "Overall length. The CAD is scaled to fit within these dimensions.", issue=DIMS_INPUT),
        attr(f"{d}.width", "m", "auto_cad", "Overall width.", issue=DIMS_INPUT),
        attr(f"{d}.height", "m", "auto_cad", "Overall height.", issue=DIMS_INPUT),
        attr(f"{d}.metersPerUnit", "m/unit", "auto_cad", "Model unit (1 = meters)."),
        attr(f"{d}.upAxis", NONE, "auto_cad", "Up axis of the model."),
        attr("cadAreaScaleFactor", FACTOR, "auto_cad", "Length factor squared."),
        attr("cadCenterOfMassXM", "m", "auto_cad",
             "Center of mass in the scene, X axis (after scaling, rotation and recentering)."),
        attr("cadCenterOfMassYM", "m", "auto_cad", "Center of mass in the scene, Y axis."),
        attr("cadCenterOfMassZM", "m", "auto_cad", "Center of mass in the scene, Z axis (0 = ground)."),
        attr("cadFormat", NONE, "auto_cad", "Format of the source CAD file."),
        attr("cadLengthScaleFactor", FACTOR, "auto_cad",
             "Uniform (fit) scale factor applied to the CAD so it fits the _dims dimensions."),
        attr("cadMetadataScaleFactor", FACTOR, "auto_cad", "Equal to the length factor."),
        attr("cadSourceCenterOfMassXM", "m", "auto_cad",
             "Center of mass of the source CAD, X axis (surface centroid if the mesh is not watertight)."),
        attr("cadSourceCenterOfMassYM", "m", "auto_cad", "Center of mass of the source CAD, Y axis."),
        attr("cadSourceCenterOfMassZM", "m", "auto_cad", "Center of mass of the source CAD, Z axis."),
        attr("cadSourceFile", NONE, "auto_cad", "Name of the uploaded CAD file."),
        attr("cadSourceFrontAxis", NONE, "auto_cad", "Front axis of the source CAD, chosen at upload."),
        attr("cadSourceSurfaceAreaM2", "m²", "auto_cad",
             "Surface area of the CAD as uploaded (before scaling)."),
        attr("cadSourceUpAxis", NONE, "auto_cad", "Up axis of the source CAD, chosen at upload."),
    ]
    if source_volume:
        items.append(attr("cadSourceVolumeM3", "m³", "auto_cad",
                          "Volume of the CAD as uploaded. Only if the mesh is watertight.",
                          condition=WATERTIGHT))
    items += [
        attr("cadSurfaceAreaM2", "m²", "auto_cad", "Surface area at scene scale."),
        attr("cadVolumeAvailable", "boolean", "auto_cad", "Could the volume be computed (watertight mesh)?"),
        attr("cadVolumeScaleFactor", FACTOR, "auto_cad", "Length factor cubed."),
        attr("cadVolumeStatus", NONE, "auto_cad",
             "available, or mesh_not_watertight if the mesh is not watertight."),
        attr("cadVolumeM3", "m³", "auto_cad",
             "Volume at scene scale. Only if the mesh is watertight.", condition=WATERTIGHT),
    ]
    return items


def volume(module):
    return [attr(f"{module}_volume", "liters", "computed",
                 "Volume of the _dims bounding box (not the CAD volume).")]


def placement(module, *, rotation=False):
    d = f"{module}_dims"
    items = [attr(f"{d}.{axis}", "m", "placement", f"{axis} position in the scene.") for axis in "XYZ"]
    if rotation:
        items += [attr(f"{d}.r{axis}_deg", "°", "placement", f"Rotation about {axis}.")
                  for axis in "XYZ"]
    return items


def references(module, *, unit_declarations=False):
    if not unit_declarations:
        return [attr("geometry", NONE, "reference", "USD geometry file."),
                attr("material", NONE, "reference", "USD material file.")]
    d = f"{module}_dims"
    return [
        attr(f"{d}.angleUnit", NONE, "reference", "Declared angle unit."),
        attr(f"{d}.pressureUnit", NONE, "reference", "Declared pressure unit."),
        attr(f"{d}.massUnit", NONE, "reference", "Declared mass unit."),
        attr(f"{d}.lengthUnit", NONE, "reference", "Declared length unit."),
        attr("geometry", NONE, "reference", "USD geometry file."),
        attr("materialRef", NONE, "reference", "Material reference."),
    ]


def ports(*names):
    return [attr(n, NONE, "port", "Connection point of a flow.") for n in names]


def requirements(*names):
    return [attr(n, NONE, "requirement", "Requirement the module must satisfy.") for n in names]


def counter(name, unit, description, issue=None):
    return attr(name, unit, "counter", description, issue=issue)


ENERGY_CONSUMED = ("totalEnergyConsumed", "kWh", "Cumulative energy consumed.")


def rover(module, port, reqs, *, source_volume):
    return (
        [
            attr("batteryCapacity", "kWh", "to_provide", "Rover battery capacity."),
            attr("maxCapacity", "kg", "to_provide", "Cargo mass carried per trip."),
            attr("energyPerKmPerKg", "kWh/km/kg", "to_provide",
                 "Energy per trip = distance × coeff × cargo mass."),
            attr("hoursPerKm", "h/km", "to_provide", "Travel time per km on flat terrain."),
        ]
        + cad_block(module, source_volume=source_volume)
        + [
            counter("batteryCharge", "kWh", "Initial battery charge (≤ batteryCapacity).",
                    issue=INITIAL_AS_COUNTER + " SolarPowerSystem lists batteryCharge as To provide."),
            counter("totalDistanceTraveled", "km", "Cumulative distance traveled."),
            counter(*ENERGY_CONSUMED),
        ]
        + volume(module) + placement(module) + references(module)
        + ports(port) + requirements(*reqs)
    )


MODULES = {
    "RegolithRover": ("regolith rover", rover(
        "RegolithRover", "RegolithRover_RegolithPortInOut",
        ["regolithRoverCapacityTest", "regolithRoverEnergyTest",
         "regolithRoverBatteryTest", "regolithRoverRangeTest"],
        source_volume=True)),

    "LOXRover": ("LOX rover", rover(
        "LOXRover", "LOXRover_LOXPortInOut",
        ["loxRoverCapacityTest", "loxRoverBatteryTest", "loxRoverEnergyTest"],
        source_volume=False)),

    "HabitationModule": ("habitat", (
        [attr("constantPowerRate", "kW", "to_provide", "Continuous electrical consumption of the habitat.")]
        + cad_block("HabitationModule")
        + [counter(*ENERGY_CONSUMED)]
        + volume("HabitationModule") + placement("HabitationModule") + references("HabitationModule")
        + ports("Habitation_PowerPortIn")
        + requirements("habitatPowerTest", "habitatEnergyTest"))),

    "SolarPowerSystem": ("power grid", (
        [
            attr("powerOutput", "kW", "to_provide", "Nominal output, constant over time (no day/night cycle)."),
            attr("powerDegradationFactor", "(0 to 1)", "to_provide", "Actual output = powerOutput × factor."),
            attr("batteryCapacity", "kWh", "to_provide", "Storage capacity for surplus production."),
            attr("batteryDegradationFactor", "(0 to 1)", "to_provide", "Reduces the usable battery capacity."),
            attr("batteryCharge", "kWh", "to_provide", "Initial battery charge (≤ capacity)."),
        ]
        + cad_block("SolarPowerSystem")
        + [counter("totalEnergyGenerated", "kWh", "Cumulative energy generated."),
           counter("totalEnergyFromBattery", "kWh", "Cumulative energy drawn from the battery.")]
        + volume("SolarPowerSystem") + placement("SolarPowerSystem") + references("SolarPowerSystem")
        + ports("Power_PowerPortOutToPropellantDepot", "Power_PowerPortOutToISRUPlant",
                "Power_PowerPortOutToHabitationModule", "Power_PowerPortOutToLaunchLandingZone",
                "Power_PowerPortOutToISRUExcavation")
        + requirements("solarPowerOutputTest", "solarBatteryCapacityTest", "solarEnergyGenerationTest"))),

    "LaunchLandingZone": ("launch and landing zone", (
        [
            attr("loxCapacity", "kg", "to_provide", "Maximum LOX stock. Beyond it, the simulation stops (error)."),
            attr("utilitiesPowerRate", "kW", "to_provide", "Fixed utilities power (lighting, services)."),
            attr("chillingPowerPerKgLox", "kW/kg", "to_provide", "Chilling power per kg of stored LOX."),
        ]
        + cad_block("LaunchLandingZone")
        + [counter("loxStored", "kg", "Initial LOX stock, increases with each delivery.",
                   issue=INITIAL_AS_COUNTER),
           counter(*ENERGY_CONSUMED)]
        + volume("LaunchLandingZone") + placement("LaunchLandingZone") + references("LaunchLandingZone")
        + ports("LaunchZone_PowerPortIn")
        + requirements("launchZonePowerTest"))),

    "ISRUPlant": ("LOX production plant", (
        [
            attr("processingRate", "kg/h", "to_provide", "Regolith processing rate."),
            attr("conversionEfficiency", "kg LOX / kg regolith", "to_provide",
                 "LOX produced = conversionEfficiency × processed regolith."),
            attr("regHeadGrade", "mass fraction", "to_provide", "Ilmenite content of the regolith (0.1 = 10 %)."),
            attr("ilmeniteRecoveryFraction", "fraction", "to_provide",
                 "Fraction of ilmenite recovered during beneficiation."),
            attr("beneficiationRegolithMultiplier", "", "to_provide",
                 "Enrichment factor: sets the mass of beneficiated regolith, and therefore the gangue.",
                 issue="No unit in the workbook."),
            attr("waterRecoveryFraction", "fraction", "to_provide",
                 "Fraction of water recovered during ilmenite reduction."),
            attr("excavationEnergyCoeff", "kWh/kg", "to_provide", "Excavation energy = coeff × regolith mass.",
                 issue="Also listed in ISRUExcavation: the attribute needs one owner."),
            attr("transportEnergyCoeff", "kWh/(kg·distance)", "to_provide",
                 "Transport energy = coeff × mass × distance.", issue=DISTANCE_UNSPECIFIED),
            attr("gangueTransportEnergyCoeff", "kWh/(kg·distance)", "to_provide",
                 "Gangue (waste) disposal energy.", issue=DISTANCE_UNSPECIFIED),
            attr("liftHeight", "m", "to_provide", "Regolith lift height (beneficiation)."),
            attr("gangueTransportDist", "distance (unspecified)", "to_provide", "Gangue disposal distance.",
                 issue=DISTANCE_UNSPECIFIED),
            attr("reactorEnergyCoeff", "kWh/kg", "to_provide", "Reactor energy per kg of beneficiated regolith."),
            attr("electrolysisEnergyCoeff", "kWh/kg H₂O", "to_provide", "Electrolysis energy per kg of water."),
            attr("liquefactionEnergyCoeff", "kWh/kg O₂", "to_provide", "Liquefaction energy per kg of O₂."),
        ]
        + cad_block("ISRUPlant")
        + [counter("LOXStored", "kg", "LOX stock at the plant, waiting for a rover."),
           counter(*ENERGY_CONSUMED)]
        + volume("ISRUPlant") + placement("ISRUPlant")
        + [
            attr("waterMolarMass", "g/mol", "physical_constant", "Molar mass of water."),
            attr("ilmeniteMolarMass", "g/mol", "physical_constant", "Molar mass of ilmenite."),
            attr("oxygenMolarMass", "g/mol", "physical_constant", "Molar mass of dioxygen."),
            attr("joulesPerKWh", "J/kWh", "physical_constant", "Joules → kWh conversion."),
            attr("lunarGravity", "m/s²", "physical_constant", "Lunar gravity (lifting energy)."),
        ]
        + references("ISRUPlant")
        + ports("ISRU_LOXPortOut", "ISRU_PowerPortIn", "ISRU_RegolithPortIn")
        + requirements("isruProductionRateTest", "isruProcessingRateTest",
                       "loxProductionTest", "energyConsumptionTest"))),

    "ISRUExcavation": ("regolith excavation", (
        [attr("excavationEnergyCoeff", "kWh/kg", "to_provide", "Excavation energy per kg of regolith.",
              issue="Also listed in ISRUPlant: the attribute needs one owner.")]
        + cad_block("ISRUExcavation")
        + volume("ISRUExcavation") + placement("ISRUExcavation", rotation=True)
        + references("ISRUExcavation", unit_declarations=True)
        + ports("Excavation_PowerPortIn", "Excavation_RegolithPortOut")
        + requirements("excavationEnergyCoeffTest"))),

    "PropellantDepot": ("propellant depot", (
        cad_block("PropellantDepot")
        + volume("PropellantDepot") + placement("PropellantDepot", rotation=True)
        + references("PropellantDepot", unit_declarations=True)
        + ports("Propellant_LOXPortIn", "Propellant_PowerPortIn"))),
}


def build(module_type, title, attributes):
    for item in attributes:
        item["category"] = STATUS_CATEGORY[item["status"]]
        item["required"] = item["status"] == "to_provide"
    ordered = [
        {key: item[key] for key in
         ("name", "unit", "status", "category", "required", "description", "condition", "issue")
         if key in item}
        for item in attributes
    ]
    return {"module_type": module_type, "title": title, "source": SOURCE, "attributes": ordered}


def main():
    out_dir = ROOT / "clean_database" / "library" / "schema"
    out_dir.mkdir(parents=True, exist_ok=True)
    for module_type, (title, attributes) in MODULES.items():
        path = out_dir / f"{module_type}.json"
        path.write_text(json.dumps(build(module_type, title, attributes), indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
        print(f"[WRITE] {path.relative_to(ROOT)} ({len(attributes)} attributes)")


if __name__ == "__main__":
    main()
