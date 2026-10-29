from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from scipy import sparse
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from .cache import atomic_json, digest, save_array, save_matrix
from .features import FEATURE_VERSION, RuntimeCaseFeatures

CHANNELS = ("semantic", "schema", "candidate", "prediction", "lexical")
WEIGHTS = (0.50, 0.20, 0.15, 0.10, 0.05)


class SemanticEncoder(Protocol):
    version: str

    def encode(self, texts: list[str]) -> np.ndarray: ...


class TfidfBaselineEncoder:
    version = "explicit-tfidf-baseline"

    def encode(self, texts: list[str]) -> np.ndarray:
        raise RuntimeError("The explicit TF-IDF baseline must not request neural embeddings")


class LocalMiniLMEncoder:
    """Offline CPU ONNX inference; masked mean pooling, L2 normalization, 256 tokens."""

    def __init__(self, model_dir: Path, *, batch_size: int = 32, threads: int = 2):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ort.disable_telemetry_events()

        manifest_path = model_dir / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(
                "Local boundary encoder missing. Run scripts/setup_boundary_encoder.py explicitly."
            )
        manifest = json.loads(manifest_path.read_text())
        hashes = {}
        for filename in ("model.onnx", "tokenizer.json"):
            hashes[filename] = hashlib.sha256((model_dir / filename).read_bytes()).hexdigest()
            if hashes[filename] != manifest["sha256"][filename]:
                raise ValueError(f"Local model checksum mismatch: {filename}")
        self.version = "minilm-onnx-mean-l2-256-v1:" + digest(hashes)
        self.batch_size = batch_size
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(
            str(model_dir / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: list[str]) -> np.ndarray:
        batches = []
        for start in range(0, len(texts), self.batch_size):
            tokens = self.tokenizer.encode_batch(texts[start : start + self.batch_size])
            feed = {
                "input_ids": np.asarray([token.ids for token in tokens], dtype=np.int64),
                "attention_mask": np.asarray(
                    [token.attention_mask for token in tokens], dtype=np.int64
                ),
                "token_type_ids": np.asarray([token.type_ids for token in tokens], dtype=np.int64),
            }
            inputs = {item.name: feed[item.name] for item in self.session.get_inputs()}
            hidden = self.session.run(None, inputs)[0]
            mask = feed["attention_mask"][..., None].astype(np.float32)
            pooled = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
            batches.append(normalize(pooled).astype(np.float32))
        return np.vstack(batches) if batches else np.empty((0, 384), dtype=np.float32)


class EmbeddingCache:
    def __init__(self, root: Path, encoder: SemanticEncoder):
        self.root, self.encoder = root, encoder

    def encode(self, texts: list[str]) -> tuple[np.ndarray, int]:
        values = {}
        missing = []
        for text in dict.fromkeys(texts):
            key = digest({"encoder": self.encoder.version, "text": text})
            path = self.root / key[:2] / f"{key}.npy"
            try:
                vector = np.load(path, allow_pickle=False)
                if (
                    vector.ndim != 1
                    or not np.isfinite(vector).all()
                    or not np.isclose(np.linalg.norm(vector), 1, atol=1e-3)
                ):
                    raise ValueError("Invalid cached embedding")
                values[text] = vector
            except (OSError, ValueError, EOFError):
                missing.append((text, path))
        if missing:
            encoded = self.encoder.encode([text for text, _ in missing])
            if (
                encoded.ndim != 2
                or encoded.shape[0] != len(missing)
                or not np.isfinite(encoded).all()
            ):
                raise ValueError("Invalid semantic encoder output")
            encoded = normalize(encoded).astype(np.float32)
            for (text, path), vector in zip(missing, encoded, strict=True):
                if not np.isclose(np.linalg.norm(vector), 1, atol=1e-3):
                    raise ValueError("Semantic encoder returned a zero vector")
                save_array(path, vector)
                values[text] = vector
        return np.vstack([values[text] for text in texts]) if texts else np.empty(
            (0, 0), dtype=np.float32
        ), len(missing)


def _tfidf(texts: list[str], *, lexical: bool = False) -> tuple[sparse.csr_matrix, list[str]]:
    if not texts or not any(text.strip() for text in texts):
        return sparse.csr_matrix((len(texts), 0), dtype=np.float32), []
    options = (
        {"analyzer": "char_wb", "ngram_range": (2, 4)}
        if lexical
        else {"ngram_range": (1, 2), "token_pattern": r"(?u)\b\w+\b"}
    )
    vectorizer = TfidfVectorizer(dtype=np.float32, max_features=8192, **options)
    try:
        matrix = vectorizer.fit_transform(texts).tocsr()
    except ValueError as exc:
        if "empty vocabulary" not in str(exc):
            raise
        return sparse.csr_matrix((len(texts), 0), dtype=np.float32), []
    return matrix, vectorizer.get_feature_names_out().tolist()


def _dictionary(rows: list[dict[str, float]]) -> tuple[sparse.csr_matrix, list[str]]:
    if not rows or not any(rows):
        return sparse.csr_matrix((len(rows), 0), dtype=np.float32), []
    vectorizer = DictVectorizer(dtype=np.float32)
    return normalize(
        vectorizer.fit_transform(rows)
    ).tocsr(), vectorizer.get_feature_names_out().tolist()


def _candidate_row(case: RuntimeCaseFeatures) -> dict[str, float]:
    result = {}
    for candidate in case.candidates:
        if candidate.entity_id:
            result[f"entity:{candidate.entity_id}"] = 1.0
            if candidate.score is not None:
                result[f"score:{candidate.entity_id}"] = max(0.0, min(1.0, candidate.score))
        for entity_type in candidate.types:
            result[f"type:{entity_type.casefold()}"] = 1.0
        for token in (candidate.label, candidate.description, *candidate.aliases):
            for word in token.casefold().split():
                result[f"text:{word}"] = 0.25
    return result


@dataclass(frozen=True)
class CaseRepresentation:
    key: str
    features: tuple[RuntimeCaseFeatures, ...]
    channels: dict[str, sparse.csr_matrix]
    feature_names: dict[str, list[str]]
    encoder_version: str
    cache_hit: bool
    encoded_texts: int

    def fused(self, weights: tuple[float, ...] = WEIGHTS) -> sparse.csr_matrix:
        if (
            len(weights) != len(CHANNELS)
            or any(not np.isfinite(weight) or weight < 0 for weight in weights)
            or not sum(weights)
        ):
            raise ValueError("Channel weights must be finite, nonnegative, and have positive total")
        return normalize(
            sparse.hstack(
                [
                    self.channels[name] * np.sqrt(weight)
                    for name, weight in zip(CHANNELS, weights, strict=True)
                ],
                format="csr",
            )
        ).tocsr()


def prepare_representation(
    features: tuple[RuntimeCaseFeatures, ...],
    root: Path,
    embeddings: EmbeddingCache,
    *,
    semantic_mode: str = "minilm",
) -> CaseRepresentation:
    if semantic_mode not in {"minilm", "tfidf"}:
        raise ValueError("Semantic mode must be minilm or explicit tfidf baseline")
    version = embeddings.encoder.version if semantic_mode == "minilm" else "tfidf-word-1-2-8192-v1"
    key = digest(
        {
            "features": [asdict(case) for case in features],
            "version": FEATURE_VERSION,
            "encoder": version,
        }
    )
    directory = root / key
    metadata_path = directory / "representation.json"
    try:
        metadata = json.loads(metadata_path.read_text())
        channels = {name: sparse.load_npz(directory / f"{name}.npz").tocsr() for name in CHANNELS}
        if metadata["key"] != key or any(
            matrix.shape[0] != len(features)
            or matrix.shape[1] != len(metadata["feature_names"][name])
            or not np.isfinite(matrix.data).all()
            for name, matrix in channels.items()
        ):
            raise ValueError("Invalid cached representation")
        return CaseRepresentation(
            key, features, channels, metadata["feature_names"], version, True, 0
        )
    except (OSError, ValueError, KeyError, EOFError):
        pass
    channels, names = {}, {}
    encoded_texts = 0
    if semantic_mode == "minilm":
        matrix, encoded_texts = embeddings.encode([case.semantic_text for case in features])
        # Context-free text cannot create semantic edges through mention similarity alone.
        if len(features):
            matrix *= np.asarray([case.has_context for case in features], dtype=np.float32)[:, None]
        channels["semantic"] = sparse.csr_matrix(matrix)
        names["semantic"] = [f"embedding_dimension_{i}" for i in range(matrix.shape[1])]
    else:
        channels["semantic"], names["semantic"] = _tfidf(
            [case.semantic_text if case.has_context else "" for case in features]
        )
    schema_text, text_names = _tfidf([case.schema_text for case in features])
    schema_structure, structure_names = _dictionary(
        [
            {f"task:{case.annotation_type}": 1.0, f"column_count:{len(case.headers)}": 1.0}
            for case in features
        ]
    )
    channels["schema"] = (
        normalize(
            sparse.hstack(
                [schema_text * np.sqrt(0.8), schema_structure * np.sqrt(0.2)], format="csr"
            )
        ).tocsr()
        if features
        else sparse.csr_matrix((0, 0), dtype=np.float32)
    )
    names["schema"] = text_names + structure_names
    channels["candidate"], names["candidate"] = _dictionary(
        [_candidate_row(case) for case in features]
    )
    channels["prediction"], names["prediction"] = _dictionary(
        [
            {
                f"state:{case.prediction_state}": 1.0,
                **({f"entity:{case.prediction_id}": 1.0} if case.prediction_id else {}),
            }
            for case in features
        ]
    )
    channels["lexical"], names["lexical"] = _tfidf(
        [case.mention for case in features], lexical=True
    )
    for name, channel in channels.items():
        save_matrix(directory / f"{name}.npz", channel)
    atomic_json(
        metadata_path,
        {
            "key": key,
            "feature_names": names,
            "encoder_version": version,
            "feature_version": FEATURE_VERSION,
        },
    )
    return CaseRepresentation(key, features, channels, names, version, False, encoded_texts)
