from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    database_url: str = "sqlite:///./data/visrevamp.db"
    parquet_data_dir: Path = Path("./data/processed")
    annotation_provider: str = "mock"
    openai_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENAI_API_KEY", "OPEN_API_KEY"),
    )
    openai_annotation_model: str = "gpt-5.6-terra"
    openai_validation_model: str = "gpt-5.6-sol"
    openai_reasoning_effort: str = "low"
    annotation_execution_mode: str = "batch"
    annotation_artifact_dir: Path = Path("./data/annotation_runs")
    mammotab_data_dir: Path = Path("./data/mammotab25")
    mammotab_batch_max_requests: int = 50_000
    mammotab_batch_max_bytes: int = 190_000_000
    mammotab_groups_per_request: int = 12
    mammotab_candidate_limit: int = 10
    mammotab_candidate_requests_per_second: float = 5.0
    mammotab_batch_poll_seconds: float = 30.0
    mammotab_annotation_model: str = "gpt-5.6-luna"
    mammotab_hard_api_cap_usd: float = 100.0
    mammotab_budget_safety_margin_usd: float = 15.0
    mammotab_target_spend_min_usd: float = 0.0
    mammotab_target_spend_max_usd: float = 85.0
    mammotab_official_subset_archive: Path = Path(
        "../data/manifests/external/mammotab_semtab_2025.zip"
    )
    mammotab_embedding_model: str = "text-embedding-3-small"
    mammotab_embedding_dimensions: int = 256
    mammotab_embedding_price_per_million: float = 0.02
    mammotab_calibration_groups: int = 240
    mammotab_grouping_version: str = "mammotab_context_v2"
    mammotab_semantic_grouping_version: str = "mammotab_mention_context_v3"
    mammotab_ranker_version: str = "wikidata_hybrid_ranker_v1"
    cta_max_sample_rows: int = 20
    cta_max_output_tokens: int = 900
    cea_max_entity_candidates: int = 10
    cea_max_output_tokens: int = 800
    kg_request_timeout_seconds: float = 8.0
    kg_max_retries: int = 2
    kg_throttle_seconds: float = 0.1
    annotation_input_price_per_million: float = 2.5
    annotation_cached_input_price_per_million: float = 0.25
    annotation_output_price_per_million: float = 15.0
    kg_provider: str = "fixture"
    propagation_strategy: str = "hybrid_evidence_v1"
    propagation_config: Path = Path("./backend/app/propagation/config/hybrid_evidence_v1.yaml")
    max_propagation_candidates: int = 1000
    enable_llm_explanation: bool = False
    enable_evidence_detective: bool = True
    evidence_detective_model: str = "gpt-6-luna"
    # Convention compiler (an explicit View 3 action): the model that proposes a structured interpretation.
    convention_compiler_model: str | None = None
    # A recorded Wikidata snapshot to compile against instead of live Wikidata (tests, offline demos).
    reference_kg_replay: str | None = None
    boundary_encoder_dir: Path = Path("./data/models/boundary-minilm")
    boundary_graph_cache_dir: Path = Path("./data/boundary_graph_cache")

    @property
    def openai_model(self) -> str:
        """Compatibility alias for the earlier provider implementation."""
        return self.openai_annotation_model


@lru_cache
def get_settings() -> Settings:
    return Settings()
