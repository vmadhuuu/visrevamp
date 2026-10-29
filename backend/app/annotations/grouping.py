from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from typing import Any


def normalize_surface(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value)).casefold().strip()
    return re.sub(r"\s+", " ", text)


def selected_context(row: dict[str, Any], target_source_name: str) -> dict[str, str]:
    context = {
        key: normalize_surface(value)
        for key, value in row.items()
        if key != target_source_name and not key.startswith("__") and normalize_surface(value)
    }
    return dict(sorted(context.items())[:6])


def context_signature(
    row: dict[str, Any],
    target_source_name: str,
    preliminary_cta: str | None,
) -> str:
    payload = {
        "preliminary_cta": preliminary_cta or "",
        "row_context": selected_context(row, target_source_name),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def group_cea_targets(
    targets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for target in targets:
        surface = normalize_surface(target["surface_form"])
        signature = context_signature(
            target["row"],
            target["source_name"],
            target.get("preliminary_cta"),
        )
        key = (
            surface,
            target["column_id"],
            target.get("preliminary_cta") or "",
            signature,
        )
        grouped[key].append(target)
    return [
        {
            "normalized_surface_form": key[0],
            "column_id": key[1],
            "preliminary_cta": key[2] or None,
            "context_signature_hash": key[3],
            "targets": items,
        }
        for key, items in sorted(grouped.items(), key=lambda item: item[0])
    ]
