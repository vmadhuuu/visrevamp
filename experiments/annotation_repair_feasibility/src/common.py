"""Shared paths, I/O, gold isolation, cost ledger and the budget-guarded LLM client.

Gold isolation: evaluation labels live only under ``data/gold``. Code that builds method inputs
(``methods.py`` arms A-E, ``llm_arms.py``) receives the simulated reviewer's answers for the
selected seeds only, through ``oracle.Reviewer``; ``assert_no_gold_path`` guards prompt inputs.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
import time
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
RAW = ROOT / "data" / "raw"
CORPUS = ROOT / "data" / "corpus"  # label-free mentions, context, initial links (method-visible)
GOLD = ROOT / "data" / "gold"  # evaluation-only
CACHE = ROOT / "data" / "cache"
OUT = ROOT / "outputs"
CONFIGS = ROOT / "configs"
PROMPTS = ROOT / "prompts"
NIL = "NIL"
TEXT_DATASETS = ("aida", "aidaclean", "cweb", "wnedwiki", "aida_rf", "aidaclean_rf", "cweb_rf", "wnedwiki_rf")  # free text, mapped onto the table whitelist by the text adapter

CONFIG = json.loads((CONFIGS / "experiment.json").read_text())


def assert_no_gold_path(path: Path | str) -> None:
    resolved = Path(path).resolve()
    if GOLD.resolve() in resolved.parents or resolved == GOLD.resolve():
        raise PermissionError(f"method-side code attempted to read gold data: {resolved}")


def normalize_surface(value: Any) -> str:
    """Identical to backend app.annotations.grouping.normalize_surface (the population key)."""
    text = unicodedata.normalize("NFKC", str(value)).casefold().strip()
    return re.sub(r"\s+", " ", text)


TAG_RE = re.compile(r"</?[a-z]+[^>]*>")


def clean_cell(value: Any) -> str:
    return " ".join(TAG_RE.sub("", str(value)).split())


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows))


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n")


def stable_hash(value: Any, length: int = 16) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:length]


# --------------------------------------------------------------------------------------------
# Cost accounting and the LLM client
# --------------------------------------------------------------------------------------------

LEDGER = OUT / "cost_ledger.jsonl"
LLM_CACHE = CACHE / "llm"


def price_usd(usage: dict[str, int]) -> float:
    """Conservative: uncached input billed at the cache-write rate."""
    prices = CONFIG["llm"]["prices_per_million_usd"]
    cached = usage.get("cached_input_tokens", 0)
    uncached = max(0, usage.get("input_tokens", 0) - cached)
    return (uncached * prices["cache_write_input"] + cached * prices["cached_input"]
            + usage.get("output_tokens", 0) * prices["output"]) / 1e6


def total_spent() -> float:
    return round(sum(r.get("cost_usd", 0.0) for r in read_jsonl(LEDGER)), 6)


class BudgetExceeded(RuntimeError):
    pass


class LLM:
    """Responses-API client with a disk cache keyed by (prompt version, input) and a hard cap.

    Cache hits cost nothing and are not re-billed, so reruns are reproducible. Every billed call
    (including failures whose usage was returned) is appended to the ledger.
    """

    def __init__(self) -> None:
        from openai import OpenAI

        sys.path.insert(0, str(REPO / "backend"))
        from app.core.config import get_settings  # backend key loader (OPENAI_API_KEY / OPEN_API_KEY)

        settings = get_settings()
        key = settings.openai_api_key or type(settings)(_env_file=str(REPO / "backend" / ".env")).openai_api_key
        if not key:
            raise SystemExit("Blocked: no OpenAI API key configured")
        self.client = OpenAI(api_key=key, timeout=300, max_retries=2)
        self.cfg = CONFIG["llm"]
        self.lock = threading.Lock()
        self.inflight = 0.0

    def call(self, *, step: str, prompt_file: str, payload: dict[str, Any], schema: dict[str, Any],
             reserve_usd: float = 0.15, effort: str | None = None) -> dict[str, Any]:
        system = (PROMPTS / prompt_file).read_text()
        effort = effort or self.cfg["reasoning_effort"]
        user = json.dumps(payload, ensure_ascii=False, indent=1, default=str)
        key = stable_hash([self.cfg["model"], effort, prompt_file, system, user, schema], 32)
        cached = LLM_CACHE / key[:2] / f"{key}.json"
        if cached.exists():
            return json.loads(cached.read_text()) | {"cache_hit": True}
        with self.lock:
            if total_spent() + self.inflight + reserve_usd > self.cfg["budget_usd"]:
                raise BudgetExceeded(f"cap ${self.cfg['budget_usd']} would be exceeded")
            self.inflight += reserve_usd
        started = time.monotonic()
        usage = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
        result: dict[str, Any] = {"step": step, "prompt_file": prompt_file, "key": key}
        try:
            response = self.client.responses.create(
                model=self.cfg["model"], reasoning={"effort": effort},
                input=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                text={"format": {"type": "json_schema", "name": step.replace("-", "_"), "schema": schema, "strict": True}})
            u = response.usage
            usage.update(input_tokens=u.input_tokens, output_tokens=u.output_tokens,
                         cached_input_tokens=getattr(u.input_tokens_details, "cached_tokens", 0) or 0,
                         reasoning_tokens=getattr(u.output_tokens_details, "reasoning_tokens", 0) or 0)
            result |= {"output": json.loads(response.output_text), "resolved_model": response.model, "error": None}
        except Exception as exc:  # noqa: BLE001  recorded; failures are reported, not retried silently
            result |= {"output": None, "resolved_model": None, "error": f"{type(exc).__name__}: {exc}"[:500]}
        result |= {"usage": usage, "cost_usd": round(price_usd(usage), 6), "latency_s": round(time.monotonic() - started, 2),
                   "effort": effort, "at": datetime.now(UTC).isoformat()}
        with self.lock:
            self.inflight -= reserve_usd
            append_jsonl(LEDGER, {k: result[k] for k in ("step", "key", "cost_usd", "usage", "resolved_model", "latency_s", "error", "at")})
        if result["error"] is None:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(result, ensure_ascii=False))
        return result | {"cache_hit": False}
