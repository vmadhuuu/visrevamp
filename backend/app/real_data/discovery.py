from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import yaml
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.annotations.grouping import normalize_surface
from app.datasets.fixtures import read_rows, stable_id
from app.db.models import (
    Annotation,
    AnnotationCaseRecord,
    Dataset,
    KGCandidateCache,
    RepairBoundary,
    RiskRegion,
    SemanticColumn,
    SemanticTable,
)
from app.real_data.review_evidence import _review_evidence
from app.repair_boundaries.service import annotation_case_dict, create_risk_region
from app.schemas import (
    AnnotationCase,
    ProvisionalPatternCreate,
    RuntimeCandidate,
    RuntimeEntity,
    SemanticMapPoint,
)

ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = Path(__file__).with_name("pattern_config.yaml")
MAMMO_FEATURES = (
    ROOT / "backend/data/mammotab25/analysis/grasp-verification-risk-v1/pattern_features.parquet"
)
MAMMO_PREDICTIONS = (
    ROOT / "backend/data/mammotab25/external_baselines/adfr_grasp_published/predictions.parquet"
)
TOUGH_ROOT = ROOT / "data/manifests/external/ToughTables-WD_v3/DataSets/ToughTablesR2-WD/Test"
REAL_KEYS = ("mammotab25", "toughtables", "biodivtab")
# Back to v6 (decision 159 reverts 158): the v6 shortlist and its region ids are reused as-is.
REVIEW_REGION_SEMANTICS_VERSION = "cea-review-tasks-v6"
CEA_REVIEW_SITUATIONS = (
    "Ambiguous Entity",
    "Missing Candidate / NIL",
    "Conflicting Recurring Link",
)
REVIEW_PRIORITY_WEIGHTS = {
    "recurrence": 0.20,
    "source_tables": 0.20,
    "prediction_disagreement": 0.20,
    "candidate_ambiguity": 0.15,
    "candidate_coverage_gap": 0.10,
    "contextual_diversity": 0.10,
    "existing_risk": 0.05,
}
# MammoTab uses the same weights as every dataset. The gain-oriented weights of decision 158 were
# reverted at the user's request (decision 159); docs/benchmarks/phase51-gain-weights keeps them.
MAMMO_REVIEW_PRIORITY_WEIGHTS = dict(REVIEW_PRIORITY_WEIGHTS)
MAMMO_REVIEW_TASKS_PER_TYPE = 6
MAMMO_QUEUE_CANDIDATE_LIMIT = 8
# View 3 shows this many source-table rows on each side of the selected row (five rows in all).
NEIGHBOR_ROW_SPAN = 2


def row_window(rows: list[Any], position: int, span: int = NEIGHBOR_ROW_SPAN) -> tuple[list[Any], int]:
    """The selected row with up to `span` rows on each side, and the selected row's offset in it."""
    start = max(0, position - span)
    return list(rows[start : position + span + 1]), position - start


def keyed_row_window(
    row_map: dict[tuple[str, int], list[Any]],
    table_id: str,
    row_index: int,
    span: int = NEIGHBOR_ROW_SPAN,
) -> tuple[list[list[Any]], int]:
    """Like `row_window` for rows keyed by (table, row index): the contiguous run of rows that exist
    within `span` of the selected row, and the selected row's offset in that run."""
    before = []
    for step in range(1, span + 1):
        row = row_map.get((table_id, row_index - step))
        if row is None:
            break
        before.insert(0, row)
    after = []
    for step in range(1, span + 1):
        row = row_map.get((table_id, row_index + step))
        if row is None:
            break
        after.append(row)
    return [*before, row_map[(table_id, row_index)], *after], len(before)
TOUGH_REVIEW_TASK_LIMIT = 12
BIODIV_REVIEW_TASK_LIMIT = 12
BIODIV_RELATED_CASE_LIMIT = 60
REVIEW_REGION_CATEGORIES = (
    "Ambiguous Context",
    "Inconsistent Recurrence",
    "Weak Evidence",
    "Candidate Coverage",
    "Structural Variation",
    "Mixed / Uncertain Cases",
)
DATASET_IDS = {
    "mammotab25": "mammotab25-full",
    "toughtables": stable_id("ds", "toughtables", "R2-WD-v3"),
    "biodivtab": stable_id("ds", "biodivtab", "2021-wikidata"),
}
REAL_REGION_BUILD_LOCK = Lock()


@lru_cache(maxsize=1)
def pattern_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[\w]+", value.casefold(), flags=re.UNICODE))


def _normalize(value: str) -> str:
    return " ".join(sorted(_tokens(value)))


def _jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 1.0


@dataclass(frozen=True)
class PatternCaseFeatures:
    case_id: str
    annotation_type: str
    target_text: str
    normalized_target: str
    semantic_context_text: str
    header_signature: str
    structural_signature: str
    current_prediction_signature: str
    candidate_signature: tuple[str, ...]


def extract_pattern_features(case: AnnotationCase) -> PatternCaseFeatures:
    headers = case.table_context.get("headers", [])
    row_values = case.row_context.get("values", [])
    annotation_type = str(case.dataset_metadata.get("annotation_type", "CEA")).upper()
    prediction = case.current_predicted_entity.entity_id if case.current_predicted_entity else ""
    candidate_ids = tuple(sorted(candidate.entity_id for candidate in case.candidate_entities))
    header = str(case.column_context.get("header", ""))
    surrounding_values = [
        value for index, value in enumerate(row_values) if index != case.column_index
    ]
    semantic = " | ".join(
        str(value)
        for value in [header, *headers, *surrounding_values]
        if value is not None and value != ""
    )
    return PatternCaseFeatures(
        case_id=case.annotation_id,
        annotation_type=annotation_type,
        target_text=case.surface_value,
        normalized_target=_normalize(case.surface_value),
        semantic_context_text=semantic,
        header_signature=_normalize(" ".join(map(str, headers))),
        structural_signature=f"{annotation_type}:{_normalize(header)}:{case.column_index}:{len(headers)}",
        current_prediction_signature=prediction,
        candidate_signature=candidate_ids,
    )


class DeterministicTfidfRepresentationProvider:
    version = "deterministic-tfidf-v1"

    def fit(self, features: list[PatternCaseFeatures]):
        texts = [
            feature.semantic_context_text or feature.target_text or feature.case_id
            for feature in features
        ]
        vectorizer = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), max_features=1024)
        matrix = vectorizer.fit_transform(texts)
        return matrix, vectorizer.get_feature_names_out()

    def matrix(self, features: list[PatternCaseFeatures]) -> np.ndarray:
        return self.fit(features)[0]


class MultiSignalSimilarity:
    def __init__(self, features: list[PatternCaseFeatures]):
        self.features = features
        self.weights = pattern_config()["similarity"]
        self.semantic = cosine_similarity(
            DeterministicTfidfRepresentationProvider().matrix(features)
        )

    def pair(self, left: int, right: int) -> tuple[float, dict[str, float]]:
        a, b = self.features[left], self.features[right]
        available: dict[str, float] = {
            "semantic": float(self.semantic[left, right]),
            "lexical": 0.65 * _jaccard(_tokens(a.target_text), _tokens(b.target_text))
            + 0.35 * _jaccard(_tokens(a.header_signature), _tokens(b.header_signature)),
            "structural": 0.6 * float(a.annotation_type == b.annotation_type)
            + 0.4 * _jaccard(_tokens(a.structural_signature), _tokens(b.structural_signature)),
        }
        if a.candidate_signature or b.candidate_signature:
            available["candidate"] = _jaccard(
                set(a.candidate_signature), set(b.candidate_signature)
            )
        if a.current_prediction_signature or b.current_prediction_signature:
            available["prediction"] = float(
                bool(a.current_prediction_signature)
                and a.current_prediction_signature == b.current_prediction_signature
            )
        denominator = sum(float(self.weights[name]) for name in available)
        overall = (
            sum(float(self.weights[name]) * value for name, value in available.items())
            / denominator
        )
        return overall, available


def _stable_hash(prefix: str, values: list[str]) -> str:
    digest = hashlib.sha256("\x1f".join(sorted(values)).encode()).hexdigest()[:20]
    return f"{prefix}:{digest}"


def review_region_category(
    evidence_by_category: dict[str, list[str]],
) -> tuple[str, list[str]]:
    """Choose a broad review category from transparent, label-blind evidence counts."""
    supported = {
        category: sorted(set(evidence_by_category.get(category, [])))
        for category in REVIEW_REGION_CATEGORIES[:-1]
        if evidence_by_category.get(category)
    }
    if not supported:
        return REVIEW_REGION_CATEGORIES[-1], []
    dominance_order = (
        "Ambiguous Context",
        "Candidate Coverage",
        "Weak Evidence",
        "Inconsistent Recurrence",
        "Structural Variation",
    )
    category_order = {category: index for index, category in enumerate(dominance_order)}
    ranked = sorted(
        supported,
        key=lambda category: (-len(supported[category]), category_order[category]),
    )
    secondary_order = {category: index for index, category in enumerate(REVIEW_REGION_CATEGORIES)}
    return ranked[0], sorted(ranked[1:], key=lambda category: secondary_order[category])


def _mammo_review_evidence(spec: dict[str, Any]) -> dict[str, list[str]]:
    reasons = [
        str(item).casefold()
        for source in ("heuristic_risk_reasons", "boundary_reasons")
        for item in json.loads(spec.get(source) or "[]")
        if not re.search(r"[+-]0(?:\.0+)?$", str(item).strip())
    ]
    rules = {
        "Ambiguous Context": ("generic", "very short", "heterogeneous pattern context"),
        "Inconsistent Recurrence": ("inconsistent", "prediction disagreement"),
        "Weak Evidence": (
            "nil prediction",
            "context agreement unavailable",
            "sparse neighboring context",
        ),
        "Candidate Coverage": ("absent from cached candidates", "candidate rank unavailable"),
        "Structural Variation": ("schema variation", "structural variation"),
    }
    return {
        category: [reason for reason in reasons if any(term in reason for term in terms)]
        for category, terms in rules.items()
    }


def _pattern_evidence_labels(
    component_means: dict[str, float], dominant_header: str, target_share: float
) -> list[str]:
    labels: list[str] = []
    if dominant_header:
        labels.append("Similar table/column context")
    if component_means.get("candidate", 0) > 0:
        labels.append("Shared candidate evidence")
    if target_share >= 0.35:
        labels.append("Recurring surface values")
    if component_means.get("structural", 0) >= 0.5:
        labels.append("Structural similarity")
    if component_means.get("semantic", 0) >= 0.25:
        labels.append("Similar semantic context")
    if component_means.get("prediction", 0) >= 0.5:
        labels.append("Shared current prediction")
    return labels


_CONTEXT_LABEL_KEYWORDS = {
    "Astronomy context": {"astronomy", "planet", "orbit", "radius", "solar", "moon"},
    "Automobile / manufacturer context": {
        "automobile",
        "automotive",
        "car",
        "vehicle",
        "marque",
        "manufacturer",
        "engine",
        "driver",
        "motorsport",
        "racing",
    },
    "Film / media context": {
        "film",
        "movie",
        "director",
        "actor",
        "actress",
        "cast",
        "screenplay",
        "starring",
        "producer",
        "television",
        "episode",
    },
    "Political / constituency context": {
        "election",
        "constituency",
        "parliament",
        "assembly",
        "candidate",
        "party",
        "labour",
        "conservative",
        "liberal",
        "democratic",
        "republican",
    },
    "Publication context": {
        "publication",
        "journal",
        "book",
        "press",
        "publisher",
        "isbn",
        "article",
        "author",
    },
    "Geographic context": {
        "country",
        "city",
        "location",
        "place",
        "state",
        "region",
        "county",
        "geographic",
    },
    "Sports / competition context": {
        "tournament",
        "league",
        "match",
        "score",
        "season",
        "team",
        "player",
        "championship",
        "sport",
        "sports",
        "arena",
        "stadium",
    },
    "Organization context": {"organization", "company", "club", "institution"},
    "Taxonomic context": {"species", "taxon", "taxonomy", "genus", "family", "scientific"},
    "Person context": {"person", "artist", "politician", "born"},
}


def _semantic_pattern_label(
    member_cases: list[AnnotationCase],
    *,
    dominant_header: str,
    is_ungrouped: bool,
    pattern_index: int,
) -> str:
    targets = [case.surface_value.strip() for case in member_cases]
    year_share = sum(
        bool(re.fullmatch(r"(?:1[0-9]{3}|20[0-9]{2})", target)) for target in targets
    ) / len(targets)
    numeric_share = sum(bool(re.fullmatch(r"[\d\W]+", target)) for target in targets) / len(targets)
    context_tokens: list[set[str]] = []
    nonempty_counts: list[int] = []
    contextual_values: Counter[str] = Counter()
    for case in member_cases:
        row = list(case.row_context.get("values", []))
        nonempty_counts.append(sum(value not in (None, "") for value in row))
        surrounding = [value for index, value in enumerate(row) if index != case.column_index]
        contextual_values.update(
            str(value).strip()
            for value in surrounding
            if value not in (None, "")
            and not re.fullmatch(r"(?:1[0-9]{3}|20[0-9]{2})", str(value).strip())
        )
        context_tokens.append(
            _tokens(
                " ".join(
                    str(value)
                    for value in [
                        case.column_context.get("header", ""),
                        *surrounding,
                    ]
                )
            )
        )
    header_tokens = _tokens(dominant_header)
    column_suffix = ""
    # Only label a pattern "Year / date context" when the annotated values themselves are dates
    # (year_share) or the annotated column is literally named year/date/time (header_tokens). A
    # year/date value merely sitting in a *neighboring* column (e.g. a "Season" column next to the
    # "Team" column actually being annotated) used to trigger this too, which is why almost every
    # pattern in a sports-season table ended up mislabeled "Year / date context" regardless of what
    # was actually being annotated — burying the real, discriminating signal (team names, in that
    # example) under a label that was true of every pattern in the region and therefore meaningless.
    if year_share >= 0.6 or header_tokens & {"year", "date", "time"}:
        common_value, common_count = (
            contextual_values.most_common(1)[0] if contextual_values else ("", 0)
        )
        detail = (
            f" · {common_value[:32]}"
            if common_count >= max(2, len(member_cases) * 0.3) and len(common_value) >= 3
            else ""
        )
        return f"Year / date context{detail}{column_suffix}"
    if numeric_share >= 0.6:
        return f"Identifier-like numeric context{column_suffix}"
    category_scores = {
        label: sum(bool(tokens & keywords) for tokens in context_tokens)
        for label, keywords in _CONTEXT_LABEL_KEYWORDS.items()
    }
    category, score = max(category_scores.items(), key=lambda item: item[1])
    if score >= max(1, len(member_cases) * 0.35):
        return category
    missing_candidate_share = sum(not case.candidate_entities for case in member_cases) / len(
        member_cases
    )
    prediction_ids = {
        str(
            case.current_predicted_entity.entity_id
            or case.current_predicted_entity.uri
            or "missing"
        )
        if case.current_predicted_entity
        else "missing"
        for case in member_cases
    }
    nil_prediction_share = sum(
        bool(case.current_predicted_entity)
        and str(case.current_predicted_entity.entity_id or "").upper() == "NIL"
        for case in member_cases
    ) / len(member_cases)
    if missing_candidate_share >= 0.8 and nil_prediction_share >= 0.8:
        return f"NIL prediction without candidates{column_suffix}"
    if missing_candidate_share >= 0.8 and len(prediction_ids) == 1:
        return f"Shared prediction without candidates{column_suffix}"
    if missing_candidate_share >= 0.8:
        return f"Mixed predictions without candidates{column_suffix}"
    sparse = sum(nonempty_counts) / len(nonempty_counts) <= 2
    if sparse:
        return f"Sparse / unclear context{column_suffix}"
    if is_ungrouped:
        return "Sparse / unclear context"
    if dominant_header and not re.fullmatch(r"col(?:umn)?\s*\d+", dominant_header.casefold()):
        readable_header = dominant_header.replace("_", " ").strip()
        return f"{readable_header[:32]} context"
    return "Sparse / unclear context"


def _representatives(
    member_indexes: list[int], cases: list[AnnotationCase], similarity: MultiSignalSimilarity
) -> list[str]:
    maximum = int(pattern_config()["representatives"]["maximum"])
    average = {
        index: sum(similarity.pair(index, other)[0] for other in member_indexes if other != index)
        / max(1, len(member_indexes) - 1)
        for index in member_indexes
    }
    ranked = sorted(
        member_indexes,
        key=lambda index: (
            -average[index],
            -float(cases[index].risk_signals.get("risk_priority", 0)),
            cases[index].annotation_id,
        ),
    )
    chosen: list[int] = []
    seen_tables: set[str] = set()
    for index in ranked:
        if not chosen or cases[index].table_id not in seen_tables:
            chosen.append(index)
            seen_tables.add(cases[index].table_id)
        if len(chosen) >= min(maximum, len(member_indexes)):
            break
    for index in ranked:
        if index not in chosen and len(chosen) < min(maximum, len(member_indexes)):
            chosen.append(index)
    return [cases[index].annotation_id for index in chosen]


def generate_patterns(
    region_id: str, cases: list[AnnotationCase]
) -> list[ProvisionalPatternCreate]:
    features = [extract_pattern_features(case) for case in cases]
    similarity = MultiSignalSimilarity(features)
    config = pattern_config()["clustering"]
    threshold, k = float(config["edge_threshold"]), int(config["nearest_neighbors"])
    parent = list(range(len(cases)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        a, b = find(left), find(right)
        if a != b:
            parent[max(a, b)] = min(a, b)

    for left in range(len(cases)):
        neighbors = sorted(
            (
                (similarity.pair(left, right)[0], right)
                for right in range(len(cases))
                if right != left
            ),
            key=lambda item: (-item[0], cases[item[1]].annotation_id),
        )[:k]
        for score, right in neighbors:
            if score >= threshold:
                union(left, right)
    components: dict[int, list[int]] = defaultdict(list)
    for index in range(len(cases)):
        components[find(index)].append(index)
    minimum = int(config["minimum_pattern_size"])
    coherent = [members for members in components.values() if len(members) >= minimum]
    ungrouped = [
        index for members in components.values() if len(members) < minimum for index in members
    ]
    coherent.sort(
        key=lambda members: (-len(members), [cases[index].annotation_id for index in members])
    )
    maximum = int(config["maximum_patterns"])
    if len(coherent) > maximum:
        for members in coherent[maximum - 1 :]:
            ungrouped.extend(members)
        coherent = coherent[: maximum - 1]
    groups = [*coherent, *([sorted(ungrouped)] if ungrouped else [])]
    patterns: list[ProvisionalPatternCreate] = []
    for pattern_index, members in enumerate(groups):
        is_ungrouped = members is groups[-1] and bool(ungrouped)
        case_ids = [cases[index].annotation_id for index in members]
        member_features = [features[index] for index in members]
        targets = Counter(
            feature.normalized_target for feature in member_features if feature.normalized_target
        )
        headers = Counter(
            str(cases[index].column_context.get("header", "")).strip() for index in members
        )
        dominant_target, target_count = targets.most_common(1)[0] if targets else ("", 0)
        dominant_header = headers.most_common(1)[0][0] if headers else ""
        pair_rows = [
            similarity.pair(left, right)
            for offset, left in enumerate(members)
            for right in members[offset + 1 :]
        ]
        component_means: dict[str, float] = {}
        for name in pattern_config()["similarity"]:
            values = [parts[name] for _, parts in pair_rows if name in parts]
            if values:
                component_means[name] = round(sum(values) / len(values), 3)
        target_share = target_count / len(members)
        label = _semantic_pattern_label(
            [cases[index] for index in members],
            dominant_header=dominant_header,
            is_ungrouped=is_ungrouped,
            pattern_index=pattern_index,
        )
        why_grouped = _pattern_evidence_labels(component_means, dominant_header, target_share)
        if is_ungrouped:
            why_grouped = ["Mixed or weak grouping evidence"]
        patterns.append(
            ProvisionalPatternCreate(
                pattern_id=_stable_hash(f"{region_id}:pattern", case_ids),
                label=label,
                case_ids=case_ids,
                representative_case_ids=_representatives(members, cases, similarity),
                grouping_evidence={
                    "status": "low_cohesion" if is_ungrouped else "machine_derived",
                    "shared_normalized_target": dominant_target or None,
                    "target_share": round(target_share, 3),
                    "common_header": dominant_header or None,
                    "why_grouped": why_grouped,
                    "average_similarity_components": component_means,
                    "representation_provider": DeterministicTfidfRepresentationProvider.version,
                    "algorithm_version": pattern_config()["algorithm_version"],
                },
                metadata={"provisional": True, "authorizes_repair": False},
            )
        )
    return patterns


SEMANTIC_MAP_VERSION = "deterministic-tfidf-truncated-svd-v1"


def _map_axis(values: np.ndarray, *, fallback_offset: int) -> np.ndarray:
    minimum, maximum = float(values.min()), float(values.max())
    if maximum - minimum > 1e-9:
        return 0.07 + 0.86 * ((values - minimum) / (maximum - minimum))
    count = len(values)
    if count <= 1:
        return np.full(count, 0.5)
    order = np.array([(index + fallback_offset) % count for index in range(count)], dtype=float)
    return 0.18 + 0.64 * (order / max(1, count - 1))


def _map_cluster_label(label: str) -> str:
    concise = label.split(" ·", 1)[0]
    if concise.endswith(" context"):
        concise = concise[: -len(" context")]
    return "Sparse context" if concise == "Sparse / unclear" else concise


def generate_semantic_map_points(
    cases: list[AnnotationCase], patterns: list[ProvisionalPatternCreate]
) -> list[SemanticMapPoint]:
    """Project local table context upstream; coordinates never encode labels or authorization."""
    if not cases:
        return []
    features = [extract_pattern_features(case) for case in cases]
    matrix, terms = DeterministicTfidfRepresentationProvider().fit(features)
    component_count = min(2, matrix.shape[0] - 1, matrix.shape[1] - 1)
    if component_count > 0:
        projection = TruncatedSVD(n_components=component_count, random_state=0).fit_transform(
            matrix
        )
    else:
        projection = np.zeros((len(cases), 1), dtype=float)
    raw_x = projection[:, 0]
    raw_y = projection[:, 1] if projection.shape[1] > 1 else np.zeros(len(cases))
    xs, ys = _map_axis(raw_x, fallback_offset=0), _map_axis(raw_y, fallback_offset=1)
    index_by_id = {case.annotation_id: index for index, case in enumerate(cases)}
    point_payloads: list[dict[str, Any]] = []
    for pattern in patterns:
        indexes = [index_by_id[case_id] for case_id in pattern.case_ids]
        center_x = round(float(np.mean(xs[indexes])), 6)
        center_y = round(float(np.mean(ys[indexes])), 6)
        mean_weights = np.asarray(matrix[indexes].mean(axis=0)).ravel()
        target_terms = {token for index in indexes for token in _tokens(cases[index].surface_value)}
        ranked_terms = [
            str(terms[index])
            for index in np.argsort(mean_weights)[::-1]
            if mean_weights[index] > 0
            and len(str(terms[index])) >= 3
            and not re.fullmatch(r"col\d+", str(terms[index]))
            and not (_tokens(str(terms[index])) & target_terms)
        ]
        common_terms = list(dict.fromkeys(ranked_terms))[:4]
        cluster_label = _map_cluster_label(pattern.label)
        description = cluster_label
        if common_terms:
            description = f"{cluster_label}: {' · '.join(common_terms[:3])}"
        representative_ids = set(pattern.representative_case_ids)
        for index in indexes:
            case = cases[index]
            point_payloads.append(
                {
                    "case_id": case.annotation_id,
                    "x": round(float(xs[index]), 6),
                    "y": round(float(ys[index]), 6),
                    "surface_value": case.surface_value,
                    "current_entity": case.current_predicted_entity,
                    "table_id": case.table_id,
                    "cluster_id": pattern.pattern_id,
                    "cluster_label": cluster_label,
                    "cluster_center_x": center_x,
                    "cluster_center_y": center_y,
                    "context_description": description,
                    "common_context_terms": common_terms,
                    "is_representative": case.annotation_id in representative_ids,
                    "risk_priority": float(case.risk_signals.get("risk_priority", 0)),
                }
            )
    return [SemanticMapPoint.model_validate(payload) for payload in point_payloads]


def _cached_candidates(db: Session, surface_value: str) -> list[dict[str, Any]]:
    normalized = normalize_surface(surface_value)
    rows = list(
        db.scalars(
            select(KGCandidateCache)
            .where(
                KGCandidateCache.normalized_query == normalized,
                KGCandidateCache.status != "failed",
            )
            .order_by(KGCandidateCache.cache_key)
        ).all()
    )
    populated = [row for row in rows if row.candidates]
    if not populated:
        return []
    selected = max(populated, key=lambda row: (len(row.candidates), row.cache_key))
    return list(selected.candidates)[:MAMMO_QUEUE_CANDIDATE_LIMIT]


def _review_priority_components(
    *,
    occurrence_count: int,
    table_count: int,
    distinct_prediction_count: int,
    candidate_count: int,
    nil_count: int,
    contextual_heterogeneity: float,
    existing_risk: float,
) -> dict[str, float]:
    """Return bounded, label-blind signals for an operational review ordering."""
    return {
        "recurrence": min(1.0, occurrence_count / 30),
        "source_tables": min(1.0, table_count / 20),
        "prediction_disagreement": min(1.0, max(0, distinct_prediction_count - 1) / 2),
        "candidate_ambiguity": min(1.0, max(0, candidate_count - 1) / 4),
        "candidate_coverage_gap": max(
            1.0 if candidate_count == 0 else 0.0,
            nil_count / occurrence_count if occurrence_count else 0.0,
        ),
        "contextual_diversity": min(1.0, contextual_heterogeneity / 0.35),
        "existing_risk": min(1.0, existing_risk / 0.7),
    }


def _review_priority_score(
    components: dict[str, float], weights: dict[str, float] = REVIEW_PRIORITY_WEIGHTS
) -> float:
    return round(sum(weights[name] * components[name] for name in weights), 4)


def _why_surfaced(
    review_type: str,
    *,
    occurrence_count: int,
    table_count: int,
    prediction_count: int,
    candidate_count: int,
) -> str:
    if review_type == "Conflicting Recurring Link":
        return (
            f"Surfaced because {occurrence_count} recurring occurrences across "
            f"{table_count} tables have {prediction_count} different current entity links."
        )
    if review_type == "Ambiguous Entity":
        return (
            f"Surfaced because the mention recurs in {table_count} table contexts and "
            f"has {candidate_count} plausible cached entity candidates."
        )
    return (
        f"Surfaced because {occurrence_count} contextualized occurrences have NIL or "
        "insufficient candidate coverage for a direct entity choice."
    )


def _select_mammo_review_specs(
    eligible: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Keep a small, understandable queue with the strongest tasks of each type."""
    selected = [
        row
        for review_type in CEA_REVIEW_SITUATIONS
        for row in [item for item in eligible if item["review_situation"] == review_type][
            :MAMMO_REVIEW_TASKS_PER_TYPE
        ]
    ]
    return sorted(
        selected,
        key=lambda row: (
            -float(row["priority_score"]),
            -len(row["member_table_ids"]),
            str(row["group_id"]),
        ),
    )


def _mammo_specs(db: Session, *, curated: bool = True) -> list[dict[str, Any]]:
    columns = [
        "group_id",
        "raw_mention",
        "member_target_ids",
        "member_table_ids",
        "heuristic_risk_score",
        "heuristic_risk_reasons",
        "boundary_reasons",
        "contextual_heterogeneity",
        "mention_is_numeric",
        "mention_is_generic",
    ]
    feature_rows = pq.read_table(MAMMO_FEATURES, columns=columns).to_pylist()
    predictions = {
        row["target_id"]: row
        for row in pq.read_table(
            MAMMO_PREDICTIONS,
            columns=["target_id", "predicted_entity_uri", "predicted_entity_label"],
        ).to_pylist()
    }
    grouped: dict[str, dict[str, Any]] = {}
    for row in feature_rows:
        surface = str(row["raw_mention"]).strip()
        key = normalize_surface(surface)
        if not key:
            continue
        item = grouped.setdefault(
            key,
            {
                "group_id": f"mention:{key}",
                "raw_mention": surface,
                "member_target_ids": set(),
                "member_table_ids": set(),
                "source_group_ids": set(),
                "heuristic_risk_score": 0.0,
                "heuristic_risk_reasons": set(),
                "boundary_reasons": set(),
                "contextual_heterogeneity": 0.0,
                "mention_is_numeric": bool(row.get("mention_is_numeric")),
                "mention_is_generic": bool(row.get("mention_is_generic")),
            },
        )
        item["member_target_ids"].update(row["member_target_ids"] or [])
        item["member_table_ids"].update(row["member_table_ids"] or [])
        item["source_group_ids"].add(str(row["group_id"]))
        item["heuristic_risk_score"] = max(
            item["heuristic_risk_score"], float(row.get("heuristic_risk_score") or 0)
        )
        item["contextual_heterogeneity"] = max(
            item["contextual_heterogeneity"],
            float(row.get("contextual_heterogeneity") or 0),
        )
        item["heuristic_risk_reasons"].update(json.loads(row.get("heuristic_risk_reasons") or "[]"))
        item["boundary_reasons"].update(json.loads(row.get("boundary_reasons") or "[]"))

    # Read the existing cache once; exploration must not perform one DB query per mention.
    cache_index: dict[str, tuple[int, str, list[dict[str, Any]]]] = {}
    for cache in db.scalars(select(KGCandidateCache).where(KGCandidateCache.status != "failed")):
        if not cache.candidates:
            continue
        prior = cache_index.get(cache.normalized_query)
        if prior is None or (len(cache.candidates), cache.cache_key) > prior[:2]:
            cache_index[cache.normalized_query] = (
                len(cache.candidates),
                cache.cache_key,
                list(cache.candidates)[:MAMMO_QUEUE_CANDIDATE_LIMIT],
            )
    eligible: list[dict[str, Any]] = []
    for item in grouped.values():
        target_ids = sorted(item["member_target_ids"])
        table_ids = sorted(item["member_table_ids"])
        if not 5 <= len(target_ids) <= 150:
            continue
        if item["mention_is_numeric"] or item["mention_is_generic"]:
            continue
        if len(item["raw_mention"]) < 3 or not any(char.isalpha() for char in item["raw_mention"]):
            continue
        cached = cache_index.get(normalize_surface(item["raw_mention"]))
        candidate_rows = cached[2] if cached else []
        candidate_uris = {
            str(row.get("uri") or row.get("entity_id"))
            for row in candidate_rows
            if row.get("uri") or row.get("entity_id")
        }
        prediction_uris = {
            str(predictions[target_id]["predicted_entity_uri"])
            for target_id in target_ids
            if target_id in predictions
        }
        non_nil_predictions = {uri for uri in prediction_uris if uri and uri != "NIL"}
        nil_count = sum(
            predictions[target_id]["predicted_entity_uri"] == "NIL"
            for target_id in target_ids
            if target_id in predictions
        )
        prediction_coverage = len(
            [target_id for target_id in target_ids if target_id in predictions]
        ) / len(target_ids)
        if prediction_coverage < 0.8:
            continue
        if len(non_nil_predictions) > 1 and len(table_ids) > 1:
            situation = "Conflicting Recurring Link"
        elif len(candidate_uris - non_nil_predictions) >= 1 and len(candidate_uris) > 1:
            situation = "Ambiguous Entity"
        elif nil_count or not candidate_rows:
            situation = "Missing Candidate / NIL"
        else:
            continue
        components = _review_priority_components(
            occurrence_count=len(target_ids),
            table_count=len(table_ids),
            distinct_prediction_count=len(prediction_uris),
            candidate_count=len(candidate_uris),
            nil_count=nil_count,
            contextual_heterogeneity=float(item["contextual_heterogeneity"]),
            existing_risk=float(item["heuristic_risk_score"]),
        )
        priority_score = _review_priority_score(components, MAMMO_REVIEW_PRIORITY_WEIGHTS)
        risk_priority = _review_priority_score(components)
        eligible.append(
            {
                **item,
                "member_target_ids": target_ids,
                "member_table_ids": table_ids,
                "source_group_ids": sorted(item["source_group_ids"]),
                "heuristic_risk_reasons": json.dumps(sorted(item["heuristic_risk_reasons"])),
                "boundary_reasons": json.dumps(sorted(item["boundary_reasons"])),
                "review_situation": situation,
                "candidate_rows": candidate_rows,
                "review_evidence": _review_evidence(
                    [
                        AnnotationCaseRecord(
                            id=f"mammotab25:{target_id}",
                            current_prediction={
                                "entity_id": predictions[target_id]["predicted_entity_uri"],
                                "label": predictions[target_id].get("predicted_entity_label"),
                            }
                            if target_id in predictions
                            else None,
                            candidate_entities=candidate_rows,
                        )
                        for target_id in target_ids
                    ],
                    len(target_ids),
                    candidate_limit=MAMMO_QUEUE_CANDIDATE_LIMIT,
                ),
                "prediction_count": len(prediction_uris),
                "non_nil_prediction_count": len(non_nil_predictions),
                "nil_prediction_count": nil_count,
                "priority_components": components,
                "priority_score": priority_score,
                "risk_priority": risk_priority,
                "why_surfaced": _why_surfaced(
                    situation,
                    occurrence_count=len(target_ids),
                    table_count=len(table_ids),
                    prediction_count=len(non_nil_predictions),
                    candidate_count=len(candidate_uris),
                ),
            }
        )
    eligible.sort(
        key=lambda row: (
            -float(row["priority_score"]),
            -len(row["member_table_ids"]),
            str(row["group_id"]),
        )
    )
    return _select_mammo_review_specs(eligible) if curated else eligible


def _mammo_cases(db: Session, spec: dict[str, Any]) -> list[AnnotationCase]:
    dataset = db.get(Dataset, DATASET_IDS["mammotab25"])
    if not dataset:
        return []
    target_ids = list(spec["member_target_ids"])
    predictions = {
        row["target_id"]: row
        for row in pq.read_table(
            MAMMO_PREDICTIONS,
            columns=[
                "target_id",
                "predicted_entity_uri",
                "predicted_entity_label",
                "kg_source",
                "model_identifier",
            ],
            filters=[("target_id", "in", target_ids)],
        ).to_pylist()
    }
    benchmark_root = Path(dataset.metadata_json["official_benchmark"]["root"])
    targets = pq.read_table(
        benchmark_root / "targets.parquet",
        columns=["target_id", "table_id", "row_index", "challenge_row_index", "column_index"],
        filters=[("target_id", "in", target_ids)],
    ).to_pylist()
    table_ids = sorted({str(item["table_id"]) for item in targets})
    rows = pq.read_table(
        benchmark_root / "rows.parquet",
        columns=["table_id", "row_index", "values"],
        filters=[("table_id", "in", table_ids)],
    ).to_pylist()
    row_map = {
        (str(item["table_id"]), int(item["row_index"])): list(item["values"]) for item in rows
    }
    column_rows = pq.read_table(
        benchmark_root / "columns.parquet",
        filters=[("table_id", "in", table_ids)],
    ).to_pylist()
    header_map: dict[str, list[str]] = defaultdict(list)
    for item in sorted(
        column_rows, key=lambda row: (str(row["table_id"]), int(row["column_index"]))
    ):
        header_map[str(item["table_id"])].append(str(item["display_name"]))
    table_rows = pq.read_table(
        benchmark_root / "tables.parquet",
        filters=[("table_id", "in", table_ids)],
    ).to_pylist()
    table_map = {str(item["table_id"]): item for item in table_rows}
    contexts = []
    for item in targets:
        table_id, row_index = str(item["table_id"]), int(item["row_index"])
        contexts.append(
            {
                **item,
                "values": row_map[(table_id, row_index)],
                "window": keyed_row_window(row_map, table_id, row_index),
                "headers": header_map[table_id],
                "display_name": table_map[table_id]["display_name"],
                "caption": "",
            }
        )
    cached_candidates = [
        RuntimeCandidate(
            entity_id=str(row.get("uri") or row.get("entity_id") or index),
            uri=row.get("uri"),
            label=re.sub(r"<[^>]+>", "", str(row.get("label") or "")) or None,
            description=re.sub(r"<[^>]+>", "", str(row.get("description") or "")) or None,
            aliases=list(row.get("aliases") or []),
            types=list(row.get("types") or []),
            evidence={
                "retrieval_method": row.get("retrieval_method"),
                "retrieval_score": row.get("retrieval_score"),
                "cached": True,
            },
        )
        for index, row in enumerate(spec.get("candidate_rows", []))
    ]
    candidate_by_uri = {
        candidate.uri: candidate for candidate in cached_candidates if candidate.uri
    }
    cases = []
    for item in contexts:
        prediction = predictions.get(item["target_id"], {})
        row_values, headers = list(item["values"]), list(item["headers"])
        column = int(item["column_index"])
        case_id = f"mammotab25:{item['target_id']}"
        predicted_uri = str(prediction.get("predicted_entity_uri") or "")
        matched_candidate = candidate_by_uri.get(predicted_uri)
        cases.append(
            AnnotationCase(
                annotation_id=case_id,
                dataset_id=dataset.id,
                table_id=f"mammotab25:{item['table_id']}",
                row_index=int(item["row_index"]),
                column_index=column,
                surface_value=str(row_values[column] if column < len(row_values) else ""),
                current_predicted_entity=RuntimeEntity(
                    entity_id=predicted_uri,
                    uri=predicted_uri,
                    label=(
                        matched_candidate.label
                        if matched_candidate
                        else str(prediction.get("predicted_entity_label") or predicted_uri)
                    ),
                    kg_source=str(prediction.get("kg_source") or ""),
                )
                if predicted_uri
                else None,
                candidate_entities=cached_candidates,
                row_context={
                    "values": row_values,
                    "neighboring_rows": [list(row) for row in item["window"][0]],
                    "target_row_offset": item["window"][1],
                },
                column_context={
                    "header": headers[column] if column < len(headers) else f"col{column}"
                },
                table_context={
                    "headers": headers,
                    "display_name": item["display_name"],
                    "caption": item["caption"],
                },
                risk_signals={
                    "risk_priority": float(spec["risk_priority"]),
                    "reason_codes": json.loads(spec.get("heuristic_risk_reasons") or "[]"),
                    "group_reason_codes": json.loads(spec.get("boundary_reasons") or "[]"),
                    "review_situation": spec["review_situation"],
                    "prediction_count": spec["prediction_count"],
                    "source_table_count": len(spec["member_table_ids"]),
                },
                review_status="flagged",
                dataset_metadata={
                    "real_data": True,
                    "scope_label": "official SemTab 2025 evaluation subset",
                    "annotation_type": "CEA",
                    "source_table_identifier": item["table_id"],
                    "prediction_source": prediction.get("model_identifier"),
                },
            )
        )
    return cases


def _mammo_mention_target_ids(normalized_mention: str) -> tuple[str, ...]:
    """Resolve a complete mention population without applying review-task size limits."""
    path = ROOT / "backend/data/mammotab25/benchmark/semtab-2025-round-1/targets.parquet"
    stat = path.stat()
    return _mammo_runtime_mention_index((str(path), stat.st_mtime_ns, stat.st_size)).get(
        normalized_mention, ()
    )


@lru_cache(maxsize=1)
def _mammo_runtime_mention_index(signature: tuple[str, int, int]) -> dict[str, tuple[str, ...]]:
    rows = pq.read_table(
        signature[0],
        columns=["raw_value", "target_id"],
    ).to_pylist()
    populations: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        populations[normalize_surface(str(row["raw_value"]))].add(str(row["target_id"]))
    return {mention: tuple(sorted(ids)) for mention, ids in populations.items()}


def refresh_row_context_windows(db: Session) -> dict[str, int]:
    """Widen stored real-data cases to the current neighbouring-row window.

    Only `row_context.neighboring_rows` and `target_row_offset` change, re-read from the immutable
    source tables; a case whose own row values no longer match its source is left untouched.
    Returns how many stored cases each dataset updated.
    """
    from app.repair_boundaries.service import _case_payload, row_context_window_only_differs

    fresh: dict[str, AnnotationCase] = {}
    for spec in _tough_specs():
        fresh.update({case.annotation_id: case for case in _tough_cases(db, spec)})
    for spec in _biodiv_specs(db):
        fresh.update({case.annotation_id: case for case in _biodiv_cases(db, spec)})
    updated = {"mammotab25": 0, "toughtables": 0, "biodivtab": 0}
    mammo = list(
        db.scalars(select(AnnotationCaseRecord).where(AnnotationCaseRecord.id.like("mammotab25:%")))
    )
    dataset = db.get(Dataset, DATASET_IDS["mammotab25"])
    if mammo and dataset:
        root = Path(dataset.metadata_json["official_benchmark"]["root"])
        table_ids = sorted({record.table_identifier.split(":", 1)[1] for record in mammo})
        rows = pq.read_table(
            root / "rows.parquet",
            columns=["table_id", "row_index", "values"],
            filters=[("table_id", "in", table_ids)],
        ).to_pylist()
        row_map = {(str(item["table_id"]), int(item["row_index"])): list(item["values"]) for item in rows}
        for record in mammo:
            key = (record.table_identifier.split(":", 1)[1], int(record.row_index))
            context = dict(record.row_context or {})
            if key not in row_map or list(context.get("values") or []) != row_map[key]:
                continue
            window, offset = keyed_row_window(row_map, *key)
            widened = {**context, "neighboring_rows": [list(row) for row in window], "target_row_offset": offset}
            if widened != context:
                record.row_context = widened
                updated["mammotab25"] += 1
    for identifier, case in fresh.items():
        record = db.get(AnnotationCaseRecord, identifier)
        if record is None:
            continue
        payload = _case_payload(case)
        stored = {key: getattr(record, key) for key in payload}
        if row_context_window_only_differs(stored, payload):
            record.row_context = payload["row_context"]
            updated[identifier.split(":", 1)[0]] += 1
    db.commit()
    return updated


def full_mention_population_cases(
    db: Session,
    *,
    dataset_key: str,
    seed_record: AnnotationCaseRecord,
) -> list[AnnotationCase]:
    """Load the seed's full normalized-mention population independently of a review region."""
    normalized = normalize_surface(seed_record.surface_value)
    if dataset_key == "mammotab25":
        target_ids = _mammo_mention_target_ids(normalized)
        return _mammo_cases(
            db,
            {
                "member_target_ids": list(target_ids),
                "candidate_rows": list(seed_record.candidate_entities or []),
                "risk_priority": float((seed_record.risk_signals or {}).get("risk_priority", 0)),
                "heuristic_risk_reasons": "[]",
                "boundary_reasons": "[]",
                "review_situation": str(
                    (seed_record.risk_signals or {}).get("review_situation", "Ambiguous Entity")
                ),
                "prediction_count": int(
                    (seed_record.risk_signals or {}).get("prediction_count", 0)
                ),
                "member_table_ids": [],
            },
        )
    if dataset_key == "toughtables":
        return next(
            (
                _tough_cases(db, spec)
                for spec in _tough_specs()
                if normalize_surface(str(spec["surface_value"])) == normalized
            ),
            [],
        )
    if dataset_key == "biodivtab":
        return [
            case
            for case in _biodiv_case_pool(db)
            if normalize_surface(case.surface_value) == normalized
        ]
    stored = db.scalars(
        select(AnnotationCaseRecord).where(
            AnnotationCaseRecord.dataset_id == seed_record.dataset_id
        )
    ).all()
    return [
        AnnotationCase.model_validate(annotation_case_dict(record))
        for record in stored
        if normalize_surface(record.surface_value) == normalized
    ]


@lru_cache(maxsize=1)
def _tough_tables() -> dict[str, tuple[tuple[str, ...], ...]]:
    """Read the real R2 test tables once for queue and map adapter construction."""
    result: dict[str, tuple[tuple[str, ...], ...]] = {}
    for path in sorted((TOUGH_ROOT / "tables").glob("*.csv")):
        with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
            result[path.stem] = tuple(tuple(row) for row in csv.reader(handle))
    return result


@lru_cache(maxsize=1)
def _tough_headers() -> dict[str, list[str]]:
    return {table_id: list(rows[0]) if rows else [] for table_id, rows in _tough_tables().items()}


def _clean_tough_surface(value: str) -> str:
    # Footnote/citation markers are presentation noise, not part of the entity mention.
    cleaned = re.sub(r"\[(?:fn\s*)?\d+\]", "", value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _meaningful_entity_surface(value: str) -> bool:
    text = value.strip()
    return (
        3 <= len(text) <= 120
        and any(character.isalpha() for character in text)
        and not text.casefold().startswith(("http://", "https://"))
        and normalize_surface(text) not in {"n a", "na", "none", "nil", "unknown"}
    )


@lru_cache(maxsize=1)
def _tough_specs() -> list[dict[str, Any]]:
    """Build concrete, recurring CEA mentions without consulting evaluation labels."""
    tables = _tough_tables()
    grouped: dict[str, dict[str, Any]] = {}
    target_path = TOUGH_ROOT / "target/cea_target.csv"
    with target_path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.reader(handle):
            table_id, row_index, column_index = row[0], int(row[1]), int(row[2])
            table_rows = tables.get(table_id, ())
            if row_index >= len(table_rows):
                continue
            source_row = table_rows[row_index]
            raw_surface = source_row[column_index] if column_index < len(source_row) else ""
            surface = _clean_tough_surface(raw_surface)
            if not _meaningful_entity_surface(surface):
                continue
            normalized = normalize_surface(surface)
            bucket = grouped.setdefault(
                normalized,
                {
                    "surface_counts": Counter(),
                    "coordinates": [],
                    "count": 0,
                    "table_ids": set(),
                    "headers": Counter(),
                },
            )
            bucket["count"] += 1
            bucket["surface_counts"][surface] += 1
            bucket["table_ids"].add(table_id)
            headers = table_rows[0] if table_rows else ()
            header = headers[column_index] if column_index < len(headers) else f"col{column_index}"
            bucket["headers"][header] += 1
            # Tasks larger than 150 are intentionally ineligible, so retaining more coordinates
            # would only increase memory while scanning the 586k target file.
            if len(bucket["coordinates"]) <= 150:
                bucket["coordinates"].append((table_id, row_index, column_index))

    eligible: list[dict[str, Any]] = []
    for normalized, bucket in grouped.items():
        occurrence_count = int(bucket["count"])
        table_ids = sorted(bucket["table_ids"])
        if not 5 <= occurrence_count <= 150 or len(table_ids) < 2:
            continue
        surface = bucket["surface_counts"].most_common(1)[0][0]
        dominant_header_count = bucket["headers"].most_common(1)[0][1]
        contextual_heterogeneity = 1 - dominant_header_count / occurrence_count
        components = _review_priority_components(
            occurrence_count=occurrence_count,
            table_count=len(table_ids),
            distinct_prediction_count=0,
            candidate_count=0,
            nil_count=occurrence_count,
            contextual_heterogeneity=contextual_heterogeneity,
            existing_risk=0.75,
        )
        eligible.append(
            {
                "key": f"mention:{normalized}",
                "surface_value": surface,
                "coordinates": sorted(bucket["coordinates"]),
                "member_table_ids": table_ids,
                "review_situation": "Missing Candidate / NIL",
                "priority_components": components,
                "priority_score": _review_priority_score(components),
                "why_surfaced": (
                    f"Surfaced because “{surface}” recurs {occurrence_count} times across "
                    f"{len(table_ids)} real source tables, but this target split has no stored "
                    "prediction or candidate evidence."
                ),
                "contextual_heterogeneity": contextual_heterogeneity,
            }
        )
    eligible.sort(
        key=lambda item: (
            -float(item["priority_score"]),
            -len(item["member_table_ids"]),
            str(item["surface_value"]).casefold(),
        )
    )
    return eligible[:TOUGH_REVIEW_TASK_LIMIT]


def _tough_cases(db: Session, spec: dict[str, Any]) -> list[AnnotationCase]:
    dataset = db.get(Dataset, DATASET_IDS["toughtables"])
    if not dataset:
        return []
    by_table: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    for coordinate in spec["coordinates"]:
        by_table[coordinate[0]].append(coordinate)
    cases = []
    tables = _tough_tables()
    for table_id, coordinates in sorted(by_table.items()):
        rows = tables.get(table_id, ())
        if not rows:
            continue
        headers, data = list(rows[0]), rows[1:]
        for _, source_row_index, column_index in coordinates:
            position = source_row_index - 1
            if position < 0 or position >= len(data):
                continue
            row = list(data[position])
            case_id = f"toughtables:CEA:{table_id}:{source_row_index}:{column_index}"
            cases.append(
                AnnotationCase(
                    annotation_id=case_id,
                    dataset_id=dataset.id,
                    table_id=f"toughtables:{table_id}",
                    row_index=source_row_index,
                    column_index=column_index,
                    surface_value=str(row[column_index] if column_index < len(row) else ""),
                    current_predicted_entity=None,
                    candidate_entities=[],
                    row_context={
                        "values": row,
                        "neighboring_rows": [list(item) for item in row_window(data, position)[0]],
                        "target_row_offset": row_window(data, position)[1],
                    },
                    column_context={
                        "header": headers[column_index]
                        if column_index < len(headers)
                        else f"col{column_index}"
                    },
                    table_context={"headers": headers, "display_name": table_id},
                    risk_signals={
                        "risk_priority": 0.75,
                        "reason_codes": ["missing_prediction", "missing_candidates"],
                    },
                    review_status="flagged",
                    dataset_metadata={
                        "real_data": True,
                        "scope_label": "official R2 Wikidata test targets",
                        "annotation_type": "CEA",
                        "source_table_identifier": table_id,
                        "prediction_source": "unavailable for this target split",
                    },
                )
            )
    return cases


def _biodiv_case_pool(db: Session) -> list[AnnotationCase]:
    """Materialize all stored real BioDivTab CEA predictions as runtime cases."""
    query = (
        select(Annotation, SemanticTable, SemanticColumn)
        .join(SemanticTable, Annotation.table_id == SemanticTable.id)
        .join(SemanticColumn, Annotation.column_id == SemanticColumn.id)
        .where(SemanticTable.dataset_id == DATASET_IDS["biodivtab"], Annotation.task_type == "CEA")
    )
    rows = db.execute(query.order_by(Annotation.id)).all()
    table_rows: dict[str, list[dict[str, Any]]] = {}
    table_columns: dict[str, list[SemanticColumn]] = {}
    for _, table, _ in rows:
        if table.id not in table_rows:
            table_rows[table.id] = read_rows(table, 0, table.row_count)
            table_columns[table.id] = list(
                db.scalars(
                    select(SemanticColumn)
                    .where(SemanticColumn.table_id == table.id)
                    .order_by(SemanticColumn.position)
                ).all()
            )
    cases = []
    for annotation, table, column in rows:
        source_rows = table_rows[table.id]
        row_position = next(
            (
                index
                for index, row in enumerate(source_rows)
                if row.get("__row_id") == annotation.row_id
            ),
            -1,
        )
        if row_position < 0:
            continue
        source = source_rows[row_position]
        columns = table_columns[table.id]
        row_values = [source.get(item.source_name) for item in columns]
        candidates = [
            RuntimeCandidate(
                entity_id=str(
                    item.get("uri") or item.get("entity_id") or item.get("text") or index
                ),
                uri=item.get("uri"),
                label=item.get("label") or item.get("text"),
                description=item.get("description"),
                aliases=item.get("aliases", []),
                types=item.get("types", []),
                evidence=item.get("evidence", {}),
            )
            for index, item in enumerate(annotation.alternatives or [])
        ]
        prediction = (
            None
            if annotation.status == "no_valid_candidate"
            else RuntimeEntity(
                entity_id=annotation.label_uri,
                uri=annotation.label_uri,
                label=annotation.label_text,
                kg_source=annotation.kg_source,
            )
        )
        case_id = f"biodivtab:{annotation.id}"
        cases.append(
            AnnotationCase(
                annotation_id=case_id,
                dataset_id=DATASET_IDS["biodivtab"],
                table_id=f"biodivtab:{table.source_table_identifier}",
                row_index=row_position,
                column_index=column.position,
                surface_value=str(source.get(column.source_name, "")),
                current_predicted_entity=prediction,
                candidate_entities=candidates,
                row_context={
                    "values": row_values,
                    "neighboring_rows": [
                        [item.get(col.source_name) for col in columns]
                        for item in row_window(source_rows, row_position)[0]
                    ],
                    "target_row_offset": row_window(source_rows, row_position)[1],
                },
                column_context={
                    "header": column.display_name,
                    "primitive_type": column.primitive_type,
                },
                table_context={
                    "headers": [item.display_name for item in columns],
                    "display_name": table.display_name,
                },
                risk_signals={
                    "risk_priority": round(1 - float(annotation.model_score or 0), 4),
                    "reason_codes": ["missing_candidates"]
                    if annotation.status == "no_valid_candidate"
                    else ["model_review_priority"],
                    "stored_model_score": annotation.model_score,
                },
                review_status="flagged",
                dataset_metadata={
                    "real_data": True,
                    "scope_label": "local real-data sample (8 tables)",
                    "annotation_type": "CEA",
                    "source_table_identifier": table.source_table_identifier,
                    "prediction_source": annotation.model_identifier or "stored annotation",
                },
            )
        )
    return cases


def _biodiv_specs(db: Session) -> list[dict[str, Any]]:
    """Create concrete, label-blind tasks around actual BioDivTab cell mentions."""
    cases = _biodiv_case_pool(db)
    meaningful = [
        case for case in cases
        if _meaningful_entity_surface(case.surface_value)
    ]
    by_surface: dict[str, list[AnnotationCase]] = defaultdict(list)
    by_header: dict[str, list[AnnotationCase]] = defaultdict(list)
    for case in meaningful:
        by_surface[normalize_surface(case.surface_value)].append(case)
        by_header[str(case.column_context.get("header") or "")].append(case)

    selected: list[dict[str, Any]] = []
    seen_surfaces: set[str] = set()

    # Cross-header recurrence is a source-backed contrast, not a dataset-specific column rule.
    # It lets reviewers inspect whether one mention has different meanings across real schemas.
    recurring = sorted(
        (
            group for group in by_surface.values()
            if len(group) >= 5
            and len({case.table_id for case in group}) >= 2
            and len({str(case.column_context.get("header") or "") for case in group}) >= 2
            and len({case.current_predicted_entity.entity_id for case in group if case.current_predicted_entity}) >= 2
        ),
        key=lambda group: (-len(group), group[0].surface_value.casefold()),
    )
    for group in recurring[:4]:
        if len(selected) >= BIODIV_REVIEW_TASK_LIMIT:
            break
        anchor = group[0]
        normalized = normalize_surface(anchor.surface_value)
        table_ids = sorted({case.table_id for case in group})
        prediction_ids = {case.current_predicted_entity.entity_id for case in group if case.current_predicted_entity}
        candidates = {candidate.entity_id for case in group for candidate in case.candidate_entities}
        nil_count = sum(case.current_predicted_entity is None for case in group)
        components = _review_priority_components(
            occurrence_count=len(group), table_count=len(table_ids),
            distinct_prediction_count=len(prediction_ids), candidate_count=len(candidates),
            nil_count=nil_count, contextual_heterogeneity=1.0,
            existing_risk=max(float(case.risk_signals.get("risk_priority", 0)) for case in group),
        )
        ordered = sorted(group, key=lambda case: (case.table_id, case.row_index, case.column_index))
        selected.append({
            "key": f"cross-context-mention:{normalized}",
            "surface_value": anchor.surface_value,
            "primary_case_id": ordered[0].annotation_id,
            "case_ids": [case.annotation_id for case in ordered[:150]],
            "occurrence_case_ids": [case.annotation_id for case in ordered],
            "member_table_ids": table_ids,
            "review_situation": "Conflicting Recurring Link",
            "priority_components": components,
            "priority_score": _review_priority_score(components),
            "why_surfaced": (
                f"“{anchor.surface_value}” recurs under {len({str(case.column_context.get('header') or '') for case in group})} "
                f"source headers with {len(prediction_ids)} different current links across {len(table_ids)} tables."
            ),
            "source_status": "stored predictions",
            "source_header": "multiple authentic headers",
        })
        seen_surfaces.add(normalized)

    anchors = sorted(
        (case for case in meaningful if not case.candidate_entities),
        key=lambda case: (
            case.current_predicted_entity is not None,
            -float(case.risk_signals.get("risk_priority", 0)),
            case.surface_value.casefold(),
            case.annotation_id,
        ),
    )
    for anchor in anchors:
        if len(selected) >= BIODIV_REVIEW_TASK_LIMIT:
            break
        normalized = normalize_surface(anchor.surface_value)
        if normalized in seen_surfaces:
            continue
        occurrence_cases = by_surface[normalized]
        related = sorted(
            by_header[str(anchor.column_context.get("header") or "")],
            key=lambda case: (
                case.annotation_id != anchor.annotation_id,
                abs(case.row_index - anchor.row_index),
                case.annotation_id,
            ),
        )[:BIODIV_RELATED_CASE_LIMIT]
        if len(related) < 2:
            continue
        table_ids = sorted({case.table_id for case in occurrence_cases})
        current_entities = {
            case.current_predicted_entity.entity_id
            for case in occurrence_cases
            if case.current_predicted_entity
        }
        candidate_entities = {
            candidate.entity_id
            for case in occurrence_cases
            for candidate in case.candidate_entities
        }
        nil_count = sum(case.current_predicted_entity is None for case in occurrence_cases)
        components = _review_priority_components(
            occurrence_count=len(occurrence_cases),
            table_count=len(table_ids),
            distinct_prediction_count=len(current_entities),
            candidate_count=len(candidate_entities),
            nil_count=nil_count,
            contextual_heterogeneity=0.0,
            existing_risk=float(anchor.risk_signals.get("risk_priority", 0)),
        )
        if anchor.current_predicted_entity:
            why = (
                f"Surfaced because “{anchor.surface_value}” has a stored current link but no "
                "alternative candidate evidence for checking that decision."
            )
        else:
            why = (
                f"Surfaced because “{anchor.surface_value}” has meaningful table context but no "
                "stored entity prediction or candidate."
            )
        selected.append(
            {
                "key": f"mention:{normalized}",
                "surface_value": anchor.surface_value,
                "primary_case_id": anchor.annotation_id,
                "case_ids": [case.annotation_id for case in related],
                "occurrence_case_ids": [case.annotation_id for case in occurrence_cases],
                "member_table_ids": table_ids,
                "review_situation": "Missing Candidate / NIL",
                "priority_components": components,
                "priority_score": _review_priority_score(components),
                "why_surfaced": why,
                "source_status": (
                    "no stored prediction"
                    if anchor.current_predicted_entity is None
                    else "stored prediction"
                ),
                "source_header": str(anchor.column_context.get("header") or ""),
            }
        )
        seen_surfaces.add(normalized)
    return selected


def _biodiv_cases(db: Session, spec: dict[str, Any]) -> list[AnnotationCase]:
    selected = set(spec.get("case_ids") or [])
    cases = [case for case in _biodiv_case_pool(db) if case.annotation_id in selected]
    order = {case_id: index for index, case_id in enumerate(spec.get("case_ids") or [])}
    return sorted(cases, key=lambda case: order.get(case.annotation_id, len(order)))


def dataset_summaries(db: Session) -> list[dict[str, Any]]:
    mammotab = db.get(Dataset, DATASET_IDS["mammotab25"])
    tough = db.get(Dataset, DATASET_IDS["toughtables"])
    biodiv = db.get(Dataset, DATASET_IDS["biodivtab"])
    biodiv_annotations = (
        db.scalar(
            select(func.count())
            .select_from(Annotation)
            .join(SemanticTable)
            .where(SemanticTable.dataset_id == DATASET_IDS["biodivtab"])
        )
        or 0
    )
    biodiv_tables = (
        db.scalar(
            select(func.count()).select_from(SemanticTable).where(
                SemanticTable.dataset_id == DATASET_IDS["biodivtab"]
            )
        ) or 0
    )
    return [
        {
            "key": "mammotab25",
            "dataset_id": DATASET_IDS["mammotab25"],
            "name": "MAmmoTab25",
            "scope_label": "official SemTab 2025 evaluation subset",
            "available": bool(mammotab and MAMMO_FEATURES.exists() and MAMMO_PREDICTIONS.exists()),
            "unavailable_reason": None if mammotab else "MAmmoTab25 corpus is not ingested",
            "table_count": int(
                (mammotab.metadata_json if mammotab else {})
                .get("official_benchmark", {})
                .get("target_table_count", 0)
            ),
            "annotation_case_count": 84_907 if MAMMO_PREDICTIONS.exists() else 0,
            "annotation_types": ["CEA"],
            "prediction_source": "AD Freiburg GRASP · Qwen3-Next-80B-A3B-Instruct",
            "provenance": {
                "dataset_snapshot": "semtab-2025-round-1",
                "real_data": True,
                "evaluation_labels_used": False,
            },
        },
        {
            "key": "toughtables",
            "dataset_id": DATASET_IDS["toughtables"],
            "name": "Tough Tables",
            "scope_label": "official R2 Wikidata test targets",
            "available": bool(tough and TOUGH_ROOT.exists()),
            "unavailable_reason": None if tough else "Tough Tables dataset record is not ingested",
            "table_count": len(_tough_headers()) if TOUGH_ROOT.exists() else 0,
            "annotation_case_count": 586_118,
            "annotation_types": ["CEA", "CTA"],
            "prediction_source": "Unavailable for the complete test target split",
            "provenance": {
                "dataset_snapshot": "R2-WD-v3-test",
                "real_data": True,
                "evaluation_labels_used": False,
            },
        },
        {
            "key": "biodivtab",
            "dataset_id": DATASET_IDS["biodivtab"],
            "name": "BioDivTab",
            "scope_label": f"local real-data sample ({biodiv_tables} tables)",
            "available": bool(biodiv and biodiv_annotations),
            "unavailable_reason": None
            if biodiv_annotations
            else "No stored BioDivTab model annotations are available",
            "table_count": int(biodiv_tables),
            "annotation_case_count": int(biodiv_annotations),
            "annotation_types": ["CEA", "CTA"],
            "prediction_source": "stored model annotations",
            "provenance": {
                "dataset_snapshot": f"2021-wikidata-local-{biodiv_tables}-tables-{biodiv_annotations}-annotations",
                "real_data": True,
                "evaluation_labels_used": False,
            },
        },
    ]


def _mammo_definition(db: Session, spec: dict[str, Any]):
    cases = _mammo_cases(db, spec)
    evidence = _mammo_review_evidence(spec)
    situation = spec["review_situation"]
    return (
        spec["group_id"],
        situation,
        "Recurring entity-linking cases with a concrete candidate choice or contextual conflict.",
        cases,
        float(spec["priority_score"]),
        {
            "review_region_category": situation,
            "review_situation": situation,
            "secondary_categories": [],
            "category_evidence": {name: values for name, values in evidence.items() if values},
            "source_detail": f"Mention: “{spec['raw_mention']}”",
            "surface_value": spec["raw_mention"],
            "source_group_ids": spec["source_group_ids"],
            "why_surfaced": spec["why_surfaced"],
            "priority_components": spec["priority_components"],
            "priority_weights": MAMMO_REVIEW_PRIORITY_WEIGHTS,
        },
    )


def _region_definitions(
    db: Session, key: str
) -> list[tuple[str, str, str, list[AnnotationCase], float, dict[str, Any]]]:
    definitions = []
    if key == "mammotab25":
        for spec in _mammo_specs(db):
            definitions.append(_mammo_definition(db, spec))
    elif key == "toughtables":
        for spec in _tough_specs():
            cases = _tough_cases(db, spec)
            evidence = {
                "Candidate Coverage": ["candidate evidence unavailable"],
                "Weak Evidence": ["prediction evidence unavailable"],
                "Structural Variation": ["recurring mention across source-table contexts"],
            }
            definitions.append(
                (
                    spec["key"],
                    "Missing Candidate / NIL",
                    "Recurring real entity-linking targets with table context but no stored prediction or candidate evidence.",
                    cases,
                    float(spec["priority_score"]),
                    {
                        "review_region_category": "Missing Candidate / NIL",
                        "review_situation": "Missing Candidate / NIL",
                        "secondary_categories": [],
                        "category_evidence": evidence,
                        "source_detail": f"Mention: “{spec['surface_value']}”",
                        "surface_value": spec["surface_value"],
                        "primary_case_id": cases[0].annotation_id if cases else None,
                        "occurrence_case_ids": [case.annotation_id for case in cases],
                        "occurrence_table_ids": spec["member_table_ids"],
                        "why_surfaced": spec["why_surfaced"],
                        "priority_components": spec["priority_components"],
                        "priority_weights": REVIEW_PRIORITY_WEIGHTS,
                    },
                )
            )
    elif key == "biodivtab":
        for spec in _biodiv_specs(db):
            cases = _biodiv_cases(db, spec)
            situation = spec.get("review_situation", "Missing Candidate / NIL")
            evidence = {
                "Source Context": [spec["why_surfaced"]],
            }
            detail = f"Source status: {spec['source_status']} · header: {spec['source_header']}"
            definitions.append(
                (
                    spec["key"],
                    situation,
                    "A recurring entity mention with source-table context and stored annotation evidence.",
                    cases,
                    float(spec["priority_score"]),
                    {
                        "review_region_category": situation,
                        "review_situation": situation,
                        "secondary_categories": [],
                        "category_evidence": evidence,
                        "source_detail": detail,
                        "surface_value": spec["surface_value"],
                        "primary_case_id": spec["primary_case_id"],
                        "occurrence_case_ids": spec["occurrence_case_ids"],
                        "occurrence_table_ids": spec["member_table_ids"],
                        "why_surfaced": spec["why_surfaced"],
                        "priority_components": spec["priority_components"],
                        "priority_weights": REVIEW_PRIORITY_WEIGHTS,
                    },
                )
            )
    return definitions


def real_region_cache(db: Session, key: str):
    if key not in REAL_KEYS:
        raise ValueError(f"Unsupported real dataset: {key}")
    summary = dataset_summaries(db)[REAL_KEYS.index(key)]
    cache_payload = {
        "dataset_id": DATASET_IDS[key],
        "dataset_snapshot": summary["provenance"]["dataset_snapshot"],
        "feature_version": pattern_config()["feature_version"],
        "pattern_label_version": pattern_config()["pattern_label_version"],
        "algorithm_version": pattern_config()["algorithm_version"],
        "semantic_map_version": SEMANTIC_MAP_VERSION,
        "review_region_semantics_version": REVIEW_REGION_SEMANTICS_VERSION,
        "parameters": {
            "similarity": pattern_config()["similarity"],
            "clustering": pattern_config()["clustering"],
            "representatives": pattern_config()["representatives"],
        },
    }
    cache_key = hashlib.sha256(
        json.dumps(cache_payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:12]
    prefix = f"{key}:region:{cache_key}:"
    return summary, cache_key, prefix


def _create_real_region(
    db: Session, key: str, summary: dict[str, Any], cache_key: str, prefix: str, definition
):
    source_key, name, description, cases, priority, review_metadata = definition
    if not cases:
        return None
    region_id = (
        f"{prefix}{hashlib.sha1(source_key.encode(), usedforsecurity=False).hexdigest()[:14]}"
    )
    existing = db.get(RiskRegion, region_id)
    if existing:
        return existing
    patterns = generate_patterns(region_id, cases)
    return create_risk_region(
        db,
        region_id=region_id,
        dataset_id=DATASET_IDS[key],
        name=name,
        description=description,
        cases=cases,
        risk_signals={
            "review_priority": round(priority, 4),
            "label_blind": True,
            "review_region_category": name,
            "supporting_categories": review_metadata["secondary_categories"],
        },
        related_region_ids=[],
        metadata={
            "real_data": True,
            "dataset_key": key,
            **review_metadata,
            "scope_label": cases[0].dataset_metadata.get("scope_label"),
            "annotation_type": "CEA",
            "proposed_repair_action": "Select a concrete entity correction before teaching scope.",
            "region_generator": "transparent-label-blind-grouping-v2",
            "algorithm_version": REVIEW_REGION_SEMANTICS_VERSION,
            "feature_version": pattern_config()["feature_version"],
            "semantic_map_version": SEMANTIC_MAP_VERSION,
            "parameters": {
                "minimum_cases": 5,
                "maximum_cases": 150,
                "tasks_per_review_type": MAMMO_REVIEW_TASKS_PER_TYPE,
                "priority_weights": MAMMO_REVIEW_PRIORITY_WEIGHTS
                if key == "mammotab25"
                else REVIEW_PRIORITY_WEIGHTS,
            },
            "generated_at": datetime.now(UTC).isoformat(),
            "dataset_snapshot": summary["provenance"]["dataset_snapshot"],
            "cache_key": cache_key,
            "evaluation_labels_used": False,
        },
        patterns=patterns,
        semantic_map_points=generate_semantic_map_points(cases, patterns),
    )


def _ensure_real_regions_unlocked(db: Session, key: str) -> list[RiskRegion]:
    summary, cache_key, prefix = real_region_cache(db, key)
    existing = list(
        db.scalars(
            select(RiskRegion).where(RiskRegion.id.like(f"{prefix}%")).order_by(RiskRegion.id)
        ).all()
    )
    existing = [
        region for region in existing if not (region.metadata_json or {}).get("explore_only")
    ]
    expected_count = (
        len(_tough_specs())
        if key == "toughtables"
        else len(_biodiv_specs(db))
        if key == "biodivtab"
        else None
    )
    if existing and (expected_count is None or len(existing) >= expected_count):
        return existing
    for source_key, name, description, cases, priority, review_metadata in _region_definitions(
        db, key
    ):
        _create_real_region(
            db,
            key,
            summary,
            cache_key,
            prefix,
            (source_key, name, description, cases, priority, review_metadata),
        )
    return [
        region
        for region in list(
            db.scalars(
                select(RiskRegion).where(RiskRegion.id.like(f"{prefix}%")).order_by(RiskRegion.id)
            ).all()
        )
        if not (region.metadata_json or {}).get("explore_only")
    ]


def ensure_real_regions(
    db: Session, key: str, *, include_explored: bool = False
) -> list[RiskRegion]:
    # Queue and semantic-map endpoints are fetched concurrently by the dashboard. Region creation
    # is transactional but its deterministic IDs still need a process-level critical section to
    # prevent two first-load requests from inserting the same regions/patterns simultaneously.
    with REAL_REGION_BUILD_LOCK:
        regions = _ensure_real_regions_unlocked(db, key)
        if include_explored:
            _, _, prefix = real_region_cache(db, key)
            return list(
                db.scalars(
                    select(RiskRegion)
                    .where(RiskRegion.id.like(f"{prefix}%"))
                    .order_by(RiskRegion.id)
                )
            )
        return regions


def region_summaries(db: Session, key: str) -> list[dict[str, Any]]:
    regions = ensure_real_regions(db, key)
    summaries = []
    for region in regions:
        cases = [db.get(AnnotationCaseRecord, case_id) for case_id in region.case_ids]
        summaries.append(
            {
                "id": region.id,
                "dataset_id": region.dataset_id,
                "name": region.name,
                "description": region.description,
                "case_count": len(region.case_ids),
                "table_count": len({case.table_identifier for case in cases if case}),
                "annotation_types": sorted(
                    {
                        str((case.dataset_metadata or {}).get("annotation_type", "CEA"))
                        for case in cases
                        if case
                    }
                ),
                "review_priority": float((region.risk_signals or {}).get("review_priority", 0)),
                "secondary_detail": (region.metadata_json or {}).get("source_detail"),
                "supporting_categories": list(
                    (region.metadata_json or {}).get("secondary_categories", [])
                ),
                "generator": {
                    key: (region.metadata_json or {}).get(key)
                    for key in (
                        "region_generator",
                        "algorithm_version",
                        "feature_version",
                        "parameters",
                        "generated_at",
                        "dataset_snapshot",
                    )
                },
            }
        )
    return sorted(summaries, key=lambda item: (-item["review_priority"], item["id"]))


def boundary_for_region(db: Session, region_id: str) -> RepairBoundary | None:
    return db.scalar(
        select(RepairBoundary)
        .where(RepairBoundary.source_risk_region_id == region_id)
        .order_by(RepairBoundary.updated_at.desc())
    )
