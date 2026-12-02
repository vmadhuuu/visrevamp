"""Run the ORIGINAL evaluated planner code (revision1/original_code) in place of the revised one.

The first EuroVis evaluation ran on an uncommitted working tree. Its four source digests (protocol.json) identify
contextual, compiler, intent and refinement; the snapshot in evaluation/eurovis/revision1/original_code reproduces
them exactly (SHA256SUMS). install() must run before anything imports app.reference_planner: it loads that package
and app.api.reference_planner from the snapshot, so the original recordings replay under the code that made them.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
ORIGINAL = BACKEND.parent / "evaluation" / "eurovis" / "revision1" / "original_code"


def install() -> None:
    if "app.reference_planner" in sys.modules:
        raise RuntimeError("app.reference_planner is already imported; install the overlay first")
    sys.path.insert(0, str(BACKEND))
    import app  # noqa: F401  (the real package; only reference_planner and its API module are replaced)

    package = ORIGINAL / "reference_planner"
    spec = importlib.util.spec_from_file_location("app.reference_planner", package / "__init__.py", submodule_search_locations=[str(package)])
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["app.reference_planner"] = module
    spec.loader.exec_module(module)
    sys.modules["app"].reference_planner = module  # type: ignore[attr-defined]
    import app.api  # noqa: F401

    spec = importlib.util.spec_from_file_location("app.api.reference_planner", ORIGINAL / "api" / "reference_planner.py")
    assert spec and spec.loader
    api = importlib.util.module_from_spec(spec)
    sys.modules["app.api.reference_planner"] = api
    spec.loader.exec_module(api)
    sys.modules["app.api"].reference_planner = api  # type: ignore[attr-defined]
