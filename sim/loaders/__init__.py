"""Dataset loader interface with convention-based extension.

Adding ``tough_tables.py`` with a ``load(**kwargs)`` function requires no caller changes.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any


def load_dataset(name: str, **kwargs: Any):  # type: ignore[no-untyped-def]
    module = import_module(f"{__name__}.{name}")
    return module.load(**kwargs)


__all__ = ["load_dataset"]
