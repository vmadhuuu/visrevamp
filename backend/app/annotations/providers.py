from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, Field

from app.annotations.schemas import CEAResponse, CTAResponse
from app.core.config import get_settings


class PredictedAlternative(BaseModel):
    label_uri: str
    label_text: str


class SemanticPrediction(BaseModel):
    target_key: str
    label_uri: str
    label_text: str
    confidence: float = Field(ge=0, le=1)
    rationale: str
    alternatives: list[PredictedAlternative] = Field(default_factory=list)


class StructuredPredictions(BaseModel):
    predictions: list[SemanticPrediction]


class TableAnnotationResult(BaseModel):
    annotations: list[SemanticPrediction]
    provider: str
    model: str


class RepairIntent(BaseModel):
    target_annotation_id: str | None
    proposed_label_uri: str | None
    scope: dict[str, Any]
    modality: str = "natural_language"
    requires_confirmation: bool = True


class AnnotationProvider(Protocol):
    async def annotate_table(self, rows: list[dict[str, Any]]) -> TableAnnotationResult: ...
    async def annotate_cells(self, cells: list[dict[str, Any]]) -> list[dict[str, Any]]: ...
    async def annotate_column(self, values: list[str]) -> dict[str, Any]: ...
    async def parse_repair_intent(
        self, instruction: str, target_id: str | None
    ) -> RepairIntent: ...


class MockAnnotationProvider:
    async def annotate_table(self, rows: list[dict[str, Any]]) -> TableAnnotationResult:
        return TableAnnotationResult(annotations=[], provider="mock", model="fixture_rules_v1")

    async def annotate_cells(self, cells: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"value": cell.get("value"), "uncertainty_category": "medium"} for cell in cells]

    async def annotate_column(self, values: list[str]) -> dict[str, Any]:
        return {"label_text": "entity", "model_score": 0.6, "values_examined": len(values)}

    async def parse_repair_intent(self, instruction: str, target_id: str | None) -> RepairIntent:
        lower = instruction.casefold()
        conditions = []
        for marker in ("country", "city", "kind", "region"):
            phrase = f"{marker} is "
            if phrase in lower:
                value = instruction[lower.index(phrase) + len(phrase) :].split(",")[0].strip()
                conditions.append({"column": marker, "operator": "equals", "value": value})
        return RepairIntent(
            target_annotation_id=target_id,
            proposed_label_uri=None,
            scope={
                "table_ids": [],
                "column_ids": [],
                "conditions": conditions,
                "exclude_row_ids": [],
            },
        )


class OpenAIAnnotationProvider(MockAnnotationProvider):
    """Responses API provider; offline demo never instantiates it without configuration."""

    prompt_version = "semantic_annotation_v1"

    def __init__(self, api_key: str, cache: dict[str, Any] | None = None):
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(api_key=api_key, timeout=30, max_retries=2)
        self.cache = cache if cache is not None else {}
        self.model = get_settings().openai_model

    async def annotate_table(self, rows: list[dict[str, Any]]) -> TableAnnotationResult:
        payload = json.dumps(rows, sort_keys=True)
        key = hashlib.sha256(f"{self.model}|{self.prompt_version}|{payload}".encode()).hexdigest()
        if key in self.cache:
            return TableAnnotationResult.model_validate(self.cache[key])
        response = await self.client.responses.parse(
            model=self.model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "You annotate semantic-table targets against Wikidata. For CEA, choose the "
                        "entity expressed by the cell using its row context. For CTA, choose the "
                        "Wikidata class best describing the column. Return one prediction for every "
                        "target_key. Use canonical http://www.wikidata.org/entity/Q... URIs. Do not "
                        "invent a match when the evidence is insufficient; in that case use "
                        "http://www.wikidata.org/entity/Q35120 (entity) with low confidence and "
                        "explain the uncertainty. Never add target keys not present in the input."
                    ),
                },
                {"role": "user", "content": payload},
            ],
            text_format=StructuredPredictions,
        )
        result = response.output_parsed
        if result is None:
            raise RuntimeError("The annotation response did not contain structured output")
        wrapped = TableAnnotationResult(
            annotations=result.predictions,
            provider="openai",
            model=getattr(response, "model", self.model),
        )
        self.cache[key] = wrapped.model_dump()
        return wrapped


class RemoteKGProvider:
    def __init__(self, endpoint: str, source: str):
        self.endpoint, self.source = endpoint, source

    async def search_entities(self, query: str) -> list[dict[str, Any]]:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(
                    self.endpoint,
                    params={
                        "search": query,
                        "action": "wbsearchentities",
                        "language": "en",
                        "format": "json",
                    },
                )
                response.raise_for_status()
                return [
                    {
                        "uri": item.get("concepturi", ""),
                        "label": item.get("label", ""),
                        "description": item.get("description", ""),
                        "kg_source": self.source,
                    }
                    for item in response.json().get("search", [])
                ]
        except (httpx.HTTPError, ValueError):
            return []


def WikidataProvider() -> RemoteKGProvider:
    return RemoteKGProvider("https://www.wikidata.org/w/api.php", "Wikidata")


def DBpediaProvider() -> RemoteKGProvider:
    return RemoteKGProvider("https://lookup.dbpedia.org/api/search", "DBpedia")


@dataclass
class StructuredProviderResult:
    parsed: dict[str, Any]
    raw_response: dict[str, Any]
    returned_model_identifier: str
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    latency_ms: float


class OpenAIResponsesAnnotationClient:
    """Synchronous Responses API adapter used only by explicit offline jobs."""

    def __init__(
        self,
        api_key: str,
        model: str,
        reasoning_effort: str,
    ):
        from openai import OpenAI

        settings = get_settings()
        self.client = OpenAI(
            api_key=api_key,
            timeout=settings.kg_request_timeout_seconds * 4,
            max_retries=2,
        )
        self.model = model
        self.reasoning_effort = reasoning_effort

    @staticmethod
    def prompt_text(prompt_version: str) -> str:
        path = Path(__file__).parent / "prompts" / f"{prompt_version}.txt"
        return path.read_text(encoding="utf-8")

    def execute(
        self, task_type: str, prompt_version: str, payload: dict[str, Any]
    ) -> StructuredProviderResult:
        schema = CTAResponse if task_type == "CTA" else CEAResponse
        settings = get_settings()
        started = time.perf_counter()
        response = self.client.responses.parse(
            model=self.model,
            reasoning={"effort": self.reasoning_effort},
            max_output_tokens=(
                settings.cta_max_output_tokens
                if task_type == "CTA"
                else settings.cea_max_output_tokens
            ),
            input=[
                {"role": "system", "content": self.prompt_text(prompt_version)},
                {
                    "role": "user",
                    "content": json.dumps(payload, sort_keys=True, separators=(",", ":")),
                },
            ],
            text_format=schema,
        )
        parsed = response.output_parsed
        if parsed is None:
            raise ValueError("Structured response was empty or refused")
        usage = getattr(response, "usage", None)
        input_details = getattr(usage, "input_tokens_details", None)
        raw = response.model_dump(mode="json")
        return StructuredProviderResult(
            parsed=parsed.model_dump(mode="json"),
            raw_response=raw,
            returned_model_identifier=getattr(response, "model", self.model),
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            cached_input_tokens=int(getattr(input_details, "cached_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
            latency_ms=round((time.perf_counter() - started) * 1000, 3),
        )

    @staticmethod
    def batch_body(
        *,
        model: str,
        reasoning_effort: str,
        task_type: str,
        prompt_version: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        from openai.lib._pydantic import to_strict_json_schema

        schema = CTAResponse if task_type == "CTA" else CEAResponse
        settings = get_settings()
        return {
            "model": model,
            "reasoning": {"effort": reasoning_effort},
            "max_output_tokens": (
                settings.cta_max_output_tokens
                if task_type == "CTA"
                else settings.cea_max_output_tokens
            ),
            "input": [
                {
                    "role": "system",
                    "content": OpenAIResponsesAnnotationClient.prompt_text(prompt_version),
                },
                {
                    "role": "user",
                    "content": json.dumps(payload, sort_keys=True, separators=(",", ":")),
                },
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": schema.__name__,
                    "strict": True,
                    "schema": to_strict_json_schema(schema),
                }
            },
        }
