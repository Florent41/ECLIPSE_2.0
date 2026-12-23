"""Where the model library lives on disk.

clean_database/library/
    modules/<model_id>/model.json                       store 2: the model record and its versions
    modules/<model_id>/versions/<vN>/<category>.json    store 3: one file per category, holding store-4 values;
                                                        each version is a full copy, never rewritten
    modules/<model_id>/submissions/                     copy of every file received
    requirements/                         Requirements store (task 2)
    schema/<ModuleType>.json              content rules per module type (step 1)
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from S24.library.records import CATEGORIES, LibraryFormatError, version_number
from S24.utils.setup_paths import _find_project_root


def library_root(root: Optional[Path] = None) -> Path:
    """Library folder. ``root`` is the repository root (found automatically if omitted)."""
    base = Path(root) if root is not None else _find_project_root()
    return base / "clean_database" / "library"


def modules_dir(root: Optional[Path] = None) -> Path:
    return library_root(root) / "modules"


def requirements_dir(root: Optional[Path] = None) -> Path:
    return library_root(root) / "requirements"


def module_schema_dir(root: Optional[Path] = None) -> Path:
    return library_root(root) / "schema"


def model_dir(model_id: str, root: Optional[Path] = None) -> Path:
    return modules_dir(root) / model_id


def model_record_path(model_id: str, root: Optional[Path] = None) -> Path:
    return model_dir(model_id, root) / "model.json"


def version_dir(model_id: str, version: str, root: Optional[Path] = None) -> Path:
    version_number(version)
    return model_dir(model_id, root) / "versions" / version


def category_path(model_id: str, category: str, root: Optional[Path] = None, *, version: str) -> Path:
    if category not in CATEGORIES:
        raise LibraryFormatError(f"category {category!r} is not one of {', '.join(CATEGORIES)}")
    return version_dir(model_id, version, root) / CATEGORIES[category]


def list_model_ids(root: Optional[Path] = None) -> List[str]:
    """Identifiers of every model stored in the library, sorted."""
    folder = modules_dir(root)
    if not folder.is_dir():
        return []
    return sorted(path.parent.name for path in folder.glob("*/model.json"))
