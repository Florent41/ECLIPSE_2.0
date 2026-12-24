import json
from pathlib import Path
from typing import Dict, Any

from S24.utils import resolve_database_paths
from S24.sysml.main_api import sysml_to_json_transformer
from S24.jsonio.writer import write_json, write_json_assets
from S24.pipeline.scenario_state import chosen_models, keep_previous_state, read_previous_state


def _overlay_chosen_models(sysml_text: str, models: Dict[str, str], root=None):
    """Lay each chosen library model over its part, in memory (the SysML file is not changed).

    Same overlay as Run DES (``write_model_to_scenario``), so Run Graph gives the
    JSON the model values instead of dropping them.
    """
    report = {"models": {}, "cad_metadata": {}, "warnings": []}
    if not models:
        return sysml_text, report
    from S24.library.scenario_writer import apply_model_to_sysml, library_cad_metadata
    from S24.library.store import load_model

    for part, ref in sorted(models.items()):
        try:
            model = load_model(ref, root)
            sysml_text, _ = apply_model_to_sysml(sysml_text, model, part)
        except Exception as error:  # Run Graph must still give the JSON and graph
            report["warnings"].append(f"library model {ref} not applied to {part}: {error}")
            continue
        report["models"][part] = ref
        cad = library_cad_metadata(model)
        if cad:
            report["cad_metadata"][part] = cad
    return sysml_text, report

def run_sysml_to_json_pipeline(
    sysml_file: str,
    *,
    verbose: int,
    use_repo: bool = True,
    namespace: str = "S24_PIPELINE",
    write_individual: bool = True,
    ) -> Dict[str, Any]:
    
    # Automatically set up the paths in the database (right now the default is the clean_database).
    paths = resolve_database_paths(sysml_file=sysml_file, use_repo=use_repo)
    SYSML_FILE = paths["SYSML_FILE"]
    JSON_FILE = paths["JSON_FILE"]
    JSON_ASSETS_DIR = paths["JSON_ASSETS"]

    # transform sysml text into ready for json writing python parts.
    with open(SYSML_FILE, "r", encoding="utf-8") as f:
        sysml_text = f.read()

    # The scenario JSON holds what the SysML does not (placement, routes, scenario
    # logic, chosen library models, CAD values): read it before it is rewritten.
    previous_document, previous_parts = read_previous_state(JSON_FILE, JSON_ASSETS_DIR)
    sysml_text, library_report = _overlay_chosen_models(
        sysml_text, chosen_models(previous_parts), root=Path(JSON_FILE).parents[3])  # <root>/clean_database/json/<s>/<s>.json

    data = sysml_to_json_transformer(verbose=verbose,sysml_text=sysml_text, namespace=namespace)
    for part in data["parts"]:
        extra = library_report["cad_metadata"].get(part.get("name"))
        if extra:
            part["metadata"] = {**(part.get("metadata") or {}), **extra}
    kept = keep_previous_state(data, previous_document, previous_parts)
    kept["library_models"] = library_report["models"]
    kept["warnings"] = library_report["warnings"]
    for warning in library_report["warnings"]:
        print(f"[WARN] {warning}")
    metadata = data['metadata']
    parts = data["parts"]
    connections = data['connections']

    # write json file 
    output_path = write_json(data, JSON_FILE)

    # Requirements of the SysML (skipped by the parser), sorted for the web page and Run DES.
    requirements_path = None
    try:
        from S24.sysml.requirements import REQUIREMENTS_FILE, write_requirements_json
        requirements_path = write_requirements_json(SYSML_FILE, Path(output_path).parent / REQUIREMENTS_FILE)
    except Exception as error:  # Run Graph must still give the JSON and graph
        print(f"[WARN] requirements not written: {error}")

    # Write individual json files for each part. 
    if write_individual:
        asset_paths = write_json_assets(
            parts,
            JSON_ASSETS_DIR,
        )
    
    # Debugging prints
    if verbose >= 1:
        print(f"\n[WRITE] Full JSON → {output_path}")
        print("\n[METADATA]")
        print(json.dumps(metadata, indent=2))
        print(f"[SUMMARY] Wrote {len(parts)} part files")
        print(f"[KEPT] sections {kept['sections']}, library models {kept['library_models']}, "
              f"{len(kept['parts'])} part(s) with JSON-only values")

        for file_path, part in zip(asset_paths, parts):
            print(f"[WRITE] {part['name']} → {file_path}")

    return {
        "data": data,
        "paths": {
            "main_json": output_path, # main json file path
            "assets": asset_paths,    # individual json part files paths
            "requirements": str(requirements_path) if requirements_path else None,
        },
        "kept": kept,  # JSON-only state carried over from the previous scenario JSON
    }