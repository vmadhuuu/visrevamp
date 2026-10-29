from __future__ import annotations

from pathlib import Path
from typing import Protocol

import yaml


class DatasetAdapter(Protocol):
    def validate(self) -> None: ...
    def table_paths(self) -> list[Path]: ...


class GenericTabularAdapter:
    def __init__(self, source: Path):
        self.source = source

    def validate(self) -> None:
        if not self.source.exists():
            raise ValueError(f"Source path does not exist: {self.source}")
        unsupported = [
            p
            for p in self.source.rglob("*")
            if p.is_file() and p.suffix not in {".csv", ".parquet"}
        ]
        if not any(self.source.rglob("*.csv")) and not any(self.source.rglob("*.parquet")):
            raise ValueError("Expected at least one CSV or Parquet table")
        if unsupported:
            pass

    def table_paths(self) -> list[Path]:
        return sorted([*self.source.rglob("*.csv"), *self.source.rglob("*.parquet")])


class BenchmarkAdapter(GenericTabularAdapter):
    name = "benchmark"

    def __init__(self, source: Path, annotations: Path | None = None):
        super().__init__(source)
        self.annotations = annotations

    def validate(self) -> None:
        super().validate()
        if self.annotations and not self.annotations.exists():
            raise ValueError(f"{self.name} annotation path does not exist: {self.annotations}")


class BioDivTabAdapter(BenchmarkAdapter):
    name = "BioDivTab"


class ToughTablesAdapter(BenchmarkAdapter):
    name = "ToughTables"


def load_manifest(path: Path) -> dict:
    if not path.exists():
        raise ValueError(
            f"Manifest not found: {path}. Set source_path to a downloaded dataset; "
            "VisRevamp does not fabricate benchmark files."
        )
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict) or "adapter" not in data:
        raise ValueError("Manifest must contain an adapter field")
    return data
