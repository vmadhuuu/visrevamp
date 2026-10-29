"""Shared tool-using loop for the paid LLM steps (Method C, Baselines 3 and 4).

Every response's usage is booked to outputs/cost_ledger.jsonl immediately, so a crash never loses
billed tokens. A hard budget check runs before every request.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fcommon import LEDGER, MODEL_CONFIG, append_jsonl, price_usd, total_spent

BUDGET = float(MODEL_CONFIG["budget_usd_total"])


class BudgetExceeded(RuntimeError):
    pass


def loop(client: Any, *, run_id: str, step: str, system: str, user: str, tools: list[dict[str, Any]],
         execute: Callable[[str, dict[str, Any]], Any], schema: dict[str, Any], max_tools: int, max_calls: int,
         max_output: int, reserve_usd: float) -> dict[str, Any]:
    usage_total = {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
    trace: list[dict[str, Any]] = []
    started = time.monotonic()
    next_input: Any = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    previous, final, error, model, tool_calls = None, None, None, None, 0
    for call in range(max_calls):
        if total_spent() + reserve_usd > BUDGET:
            raise BudgetExceeded(f"budget guard: spent {total_spent():.3f} + reserve {reserve_usd} > {BUDGET}")
        exhausted = tool_calls >= max_tools or call == max_calls - 1
        response = client.responses.create(
            model=MODEL_CONFIG["model"], input=next_input, previous_response_id=previous, tools=tools,
            tool_choice="none" if exhausted else "auto", reasoning={"effort": MODEL_CONFIG["reasoning_effort"]},
            max_output_tokens=max_output, text={"format": {"type": "json_schema", "name": f"{step}_result", "schema": schema, "strict": True}})
        u = response.usage
        usage = {"input_tokens": u.input_tokens, "cached_input_tokens": getattr(u.input_tokens_details, "cached_tokens", 0) or 0,
                 "output_tokens": u.output_tokens, "reasoning_tokens": getattr(u.output_tokens_details, "reasoning_tokens", 0) or 0}
        for k, v in usage.items():
            usage_total[k] += v
        append_jsonl(LEDGER, {"run_id": run_id, "step": step, "call": call, "usage": usage, "cost_usd": round(price_usd(usage), 6),
                              "model": getattr(response, "model", None), "at": datetime.now(UTC).isoformat()})
        previous, model = response.id, getattr(response, "model", None)
        calls = [o for o in response.output if getattr(o, "type", "") == "function_call"]
        if not calls:
            try:
                final = json.loads(response.output_text)
            except (json.JSONDecodeError, TypeError) as exc:
                error = f"unparseable final output: {exc}; status={getattr(response, 'status', None)}"
            break
        outputs = []
        for fc in calls:
            args = json.loads(fc.arguments or "{}")
            try:
                result = {"error": "tool budget exhausted; answer now"} if tool_calls >= max_tools else execute(fc.name, args)
            except Exception as exc:  # noqa: BLE001 - tool failures are returned to the model, not raised
                result = {"error": f"{type(exc).__name__}: {exc}"}
            tool_calls += 1
            text = json.dumps(result, ensure_ascii=False, default=str)
            trace.append({"tool": fc.name, "args": args, "result": text[:4000]})
            outputs.append({"type": "function_call_output", "call_id": fc.call_id, "output": text[:24000]})
        next_input = outputs
    return {"run_id": run_id, "step": step, "final": final, "error": error, "tool_calls": tool_calls, "trace": trace,
            "resolved_model": model, "usage": usage_total, "cost_usd": round(price_usd(usage_total), 6),
            "latency_s": round(time.monotonic() - started, 2), "finished_at": datetime.now(UTC).isoformat()}


def fn(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "function", "name": name, "description": description, "strict": True,
            "parameters": {"type": "object", "additionalProperties": False, "required": list(properties), "properties": properties}}
