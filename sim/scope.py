"""Label-blind propagation scopes and oracle-taught exception boundaries.

Boundary teaching uses oracle-labeled positive examples and counterexamples. Classifier inputs
remain deployable evidence: harness-computed seed cosine, system disagreement, candidate ranker
score/margin/variance, header and GRASP-group matches, and three explicit NIL-likeness signals
(empty candidate set, low top-1 score, and a NIL current prediction). No gold value is present in
prediction features; gold is used only to simulate teaching labels and evaluate affected sets.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.tree import DecisionTreeClassifier


@dataclass(frozen=True)
class ScopeResult:
    indices: np.ndarray
    name: str
    k: int = 0


class ScopeModels:
    def __init__(self, observations: pd.DataFrame, *, seed: int = 0) -> None:
        self.frame = observations.reset_index(drop=True)
        self.rng = np.random.default_rng(seed)
        self.populations = {
            mention: np.asarray(indices, dtype=int)
            for mention, indices in self.frame.groupby(
                "normalized_value", sort=False
            ).indices.items()
        }
        documents = (
            (
                self.frame["normalized_header"].fillna("")
                + " "
                + self.frame["row_context"].fillna("")
                + " "
                + self.frame["schema_context"].fillna("")
            )
            .str.strip()
            .replace("", "empty context")
        )
        self.vectorizer = TfidfVectorizer(
            min_df=2 if len(self.frame) >= 2 else 1,
            max_features=20_000,
            ngram_range=(1, 2),
        )
        self.text = self.vectorizer.fit_transform(documents)

    def population(self, index: int) -> np.ndarray:
        mention = self.frame.at[index, "normalized_value"]
        return self.populations[mention]

    def similarities(self, index: int) -> tuple[np.ndarray, np.ndarray]:
        population = self.population(index)
        similarities = (self.text[population] @ self.text[index].T).toarray().ravel()
        return population, similarities

    def cell_only(self, index: int) -> ScopeResult:
        return ScopeResult(np.asarray([index]), "cell_only")

    def propagate_all(self, index: int, tau: float) -> ScopeResult:
        if not str(self.frame.at[index, "normalized_value"]).strip():
            return self.cell_only(index)
        population, similarities = self.similarities(index)
        return ScopeResult(population[similarities >= tau], f"propagate_all:{tau:.2f}")

    def grasp_safe_propagate(self, index: int) -> ScopeResult:
        if not str(self.frame.at[index, "normalized_value"]).strip():
            return self.cell_only(index)
        group_id = self.frame.at[index, "grasp_group_id"]
        population = self.population(index)
        mask = (
            self.frame.loc[population, "grasp_group_id"].eq(group_id)
            & self.frame.loc[population, "grasp_safe_to_propagate"].astype(bool)
        ).to_numpy()
        selected = population[mask]
        if index not in selected:
            selected = np.asarray([index])
        return ScopeResult(selected, "grasp_safe_propagate")

    def authorized_boundary(
        self,
        index: int,
        *,
        correction: str | None = None,
        authorized_include_ids: list[str] | tuple[str, ...] = (),
        authorized_exclude_ids: list[str] | tuple[str, ...] = (),
        deferred_ids: list[str] | tuple[str, ...] = (),
        machine_proposed_include_ids: list[str] | tuple[str, ...] = (),
    ) -> ScopeResult:
        """Build the deployable, gold-free scope from the current governed boundary state.

        Only human-authorized inclusions form the repair scope. Machine proposals remain
        unresolved until a reviewer authorizes them; they may inform optional verification cost,
        but never enter the apply set. Authorized exclusions and deferrals are hard stops. The
        seed is included unless it is explicitly excluded or deferred.

        This method is shared by the UI consequence endpoint and simulation integration tests, so
        ``ScopeResult.indices`` is the authoritative definition of which annotations a proposed
        repair would touch.
        """
        ids = self.frame["target_id"].astype(str).to_numpy()
        by_id = {target_id: position for position, target_id in enumerate(ids)}
        population = set(map(int, self.population(index)))

        def positions(values: list[str] | tuple[str, ...]) -> set[int]:
            return {
                by_id[value] for value in values if value in by_id and by_id[value] in population
            }

        blocked = positions(authorized_exclude_ids) | positions(deferred_ids)
        # ``machine_proposed_include_ids`` remains in the shared boundary-state API but is
        # intentionally non-authorizing.
        selected = positions(authorized_include_ids)
        if index not in blocked:
            selected.add(index)
        selected -= blocked
        if correction is not None:
            selected = {
                position
                for position in selected
                if str(self.frame.at[position, "predicted_entity_uri"]) != correction
            }
        return ScopeResult(np.asarray(sorted(selected), dtype=int), "authorized_boundary")

    def boundary_taught(
        self,
        index: int,
        correction: str,
        gold: np.ndarray,
        *,
        tau: float,
        k: int,
    ) -> ScopeResult:
        if not str(self.frame.at[index, "normalized_value"]).strip():
            return self.cell_only(index)
        pool = self.propagate_all(index, tau).indices
        population, similarities = self.similarities(index)
        similarity_by_index = dict(zip(population, similarities, strict=True))
        positive = pool[gold[pool] == correction]
        negative = pool[gold[pool] != correction]
        if not len(positive) or not len(negative):
            selected = pool if len(positive) else np.asarray([index])
            return ScopeResult(selected, f"boundary_taught:{tau:.2f}:k={k}", k)
        train_pos = self.rng.choice(positive, size=k, replace=len(positive) < k)
        train_neg = self.rng.choice(negative, size=k, replace=len(negative) < k)
        train = np.concatenate([train_pos, train_neg])
        labels = np.concatenate([np.ones(k, dtype=int), np.zeros(k, dtype=int)])
        features = self._boundary_features(train, index, similarity_by_index)
        classifier = DecisionTreeClassifier(max_depth=3, min_samples_leaf=2, random_state=0)
        classifier.fit(features, labels)
        predicted = classifier.predict(
            self._boundary_features(population, index, similarity_by_index)
        )
        selected = population[predicted.astype(bool)]
        if index not in selected:
            selected = np.unique(np.append(selected, index))
        return ScopeResult(selected, f"boundary_taught:{tau:.2f}:k={k}", k)

    def _boundary_features(
        self, indices: np.ndarray, seed: int, similarity_by_index: dict[int, float]
    ) -> np.ndarray:
        frame = self.frame.loc[indices]
        numeric = np.column_stack(
            [
                [similarity_by_index[int(i)] for i in indices],
                frame["system_disagreement"].astype(float).to_numpy(),
                frame["top1_ranker_score"].fillna(0.0).to_numpy(float),
                frame["ranker_margin"].fillna(0.0).to_numpy(float),
                frame["candidate_score_variance"].fillna(0.0).to_numpy(float),
                frame["candidate_count"].eq(0).to_numpy(float),
                (1.0 - frame["top1_ranker_score"].fillna(0.0)).to_numpy(float),
                frame["predicted_entity_uri"].eq("NIL").to_numpy(float),
                frame["normalized_header"]
                .eq(self.frame.at[seed, "normalized_header"])
                .to_numpy(float),
                frame["grasp_group_id"].eq(self.frame.at[seed, "grasp_group_id"]).to_numpy(float),
            ]
        )
        return numeric
