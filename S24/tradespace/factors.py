"""Candidates of each module type for a tradespace study, and the models left out before any run.

A factor is a module type active in the scenario; its levels are the accepted library models
of that type (latest version of each). A model is left out, with the reason, when it lacks a
value its type requires (it could not run), when it breaks a static requirement of the
scenario's SysML (decision 4 of Dec 23 flags these in a single run; a study prunes them so it
does not spend runs on them), or when the user did not select it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence

from S24.library.scenario_overrides import check_library_models
from S24.library.store import list_models, load_model
from S24.sysml.requirements import check_static


@dataclass
class Factor:
    module_type: str
    candidates: List[str] = field(default_factory=list)  # model_id@vN kept for the study
    pruned: List[dict] = field(default_factory=list)  # {"ref", "reasons"}

    def to_dict(self) -> dict:
        return {"candidates": list(self.candidates), "pruned": [dict(item) for item in self.pruned]}


def _matches(ref: str, wanted: Iterable[str]) -> bool:
    model_id = ref.split("@")[0]
    return any(item == ref or item == model_id for item in wanted)


def build_factors(parts: Sequence[str], requirements, *, root: Optional[Path] = None,
                  selected: Optional[Mapping[str, Sequence[str]]] = None,
                  exclude: Sequence[str] = ()) -> Dict[str, Factor]:
    """One factor per active part (module type), in the order of ``parts``.

    ``selected`` maps a type to the models the user kept (``model_id`` or ``model_id@vN``);
    a type it does not name keeps all its models. ``exclude`` leaves models out by ref or id.
    """
    records = [record for record in list_models(root) if record.status == "accepted"]
    factors: Dict[str, Factor] = {}
    for part in parts:
        part = str(part)
        factor = Factor(part)
        for record in sorted((r for r in records if r.module_type == part), key=lambda r: r.model_id):
            ref = f"{record.model_id}@{record.latest_version}"
            reasons = []
            if selected and part in selected and not _matches(ref, selected[part]):
                reasons.append("not selected for this study")
            elif _matches(ref, exclude):
                reasons.append("left out for this study")
            else:
                _, errors = check_library_models([part], {part: ref}, root)
                reasons.extend(errors)
                if not errors:
                    model = load_model(ref, root)
                    values = {value.name: value.value for value in model.all_values()}
                    reasons.extend(check.message for check in check_static(requirements, {part: (ref, values)})
                                   if check.status == "not_met")
            if reasons:
                factor.pruned.append({"ref": ref, "reasons": reasons})
            else:
                factor.candidates.append(ref)
        factors[part] = factor
    return factors


def count_all(factors: Mapping[str, Factor]) -> int:
    return math.prod(len(f.candidates) + len(f.pruned) for f in factors.values()) if factors else 0


def count_kept(factors: Mapping[str, Factor]) -> int:
    return math.prod(len(f.candidates) for f in factors.values()) if factors else 0
