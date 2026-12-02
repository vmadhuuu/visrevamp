"""Contextual similarity for View 4's review suggestions (decision 297): cached label-blind MiniLM vectors, verified
against the context map's corpus, never a model run. The caches are local (data/processed is not versioned), so these
tests skip where they are absent."""

import pytest

from app.reference_planner import context_similarity
from app.reference_planner.context_map import CONTEXT_MAP_DIR
from app.reference_planner.context_similarity import neighbours, usages

API = "/api/reference-plans"
needs_cache = pytest.mark.skipif(not (CONTEXT_MAP_DIR / "reddit-el-minilm.npz").is_file(), reason="no local context-map vectors")


@needs_cache
def test_neighbours_are_the_cases_own_most_similar_occurrences_ranked_deterministically(client):
    result = client.get(f"{API}/cases/reddit-el-people/context-neighbours").json()
    assert result["basis"] == "minilm" and result["missing"] == [] and result["k"] == 8
    ids = {o["id"] for o in client.get(f"{API}/cases/reddit-el-people").json()["occurrences"]}
    assert set(result["neighbours"]) == ids
    for oid, near in result["neighbours"].items():
        assert oid not in [n for n, _ in near] and {n for n, _ in near} <= ids  # within the case, never itself
        assert near == sorted(near, key=lambda pair: (-pair[1], pair[0]))  # most similar first, ties by id
    assert client.get(f"{API}/cases/reddit-el-people/context-neighbours").json() == result  # reproducible


@needs_cache
def test_a_stale_cache_is_refused_rather_than_guessed_at(monkeypatch):
    context_similarity._text_vectors.cache_clear()
    real = context_similarity.corpus

    def changed(manifest):
        mentions, review, source = real(manifest)
        return [{**mentions[0], "surface": mentions[0]["surface"] + "x"}, *mentions[1:]], review, source

    monkeypatch.setattr(context_similarity, "corpus", changed)
    try:
        result = neighbours("reddit-el-people")
        assert result["basis"] is None and "no longer match" in result["reason"]
    finally:
        context_similarity._text_vectors.cache_clear()


def test_a_dataset_without_vectors_says_so():
    result = neighbours("biodivtab-actinobacteria")
    assert result["basis"] is None and result["reason"]


@needs_cache
def test_usages_are_a_label_blind_reproducible_context_tree_with_contiguous_groups_and_context_words(client, monkeypatch):
    result = client.get(f"{API}/cases/reddit-el-people/usages").json()
    assert result["basis"] == "minilm" and result["missing"] == []
    ids = {o["id"] for o in client.get(f"{API}/cases/reddit-el-people").json()["occurrences"]}
    order, tree, groups = result["order"], result["tree"], result["groups"]
    n = len(order)
    assert set(order) == ids and n == len(ids)
    # A binary tree over the order: n − 1 merges, each child used once, Ward heights never decrease.
    assert len(tree) == n - 1 and sorted(c for a, b, _ in tree for c in (a, b)) == list(range(2 * n - 2))
    assert all(x[2] <= y[2] for x, y in zip(tree, tree[1:], strict=False))
    # Groups are the tree's cut: contiguous runs of the order, numbered left to right, 2..8 of them.
    runs = [g for i, g in enumerate(groups) if i == 0 or groups[i - 1] != g]
    assert runs == sorted(set(groups)) == list(range(len(runs))) and 2 <= len(runs) <= 8
    similarity = result["similarity"]
    assert len(similarity) == n and all(len(row) == n for row in similarity)
    assert all(abs(similarity[i][i] - 1) < 1e-3 and all(abs(similarity[i][j] - similarity[j][i]) < 1e-9 for j in range(n)) for i in range(n))
    words = [row["word"] for row in result["words"]]
    assert 2 <= len(words) <= 60 and len(set(words)) == len(words) and "people" not in words  # never the mention itself
    assert all(len(row["members"]) >= 2 and set(row["members"]) <= ids for row in result["words"])
    # Similar contexts sit together: the gun-free-zone threads share a group, as do the exercise studies.
    group = {oid: groups[i] for i, oid in enumerate(order)}
    members = {row["word"]: row["members"] for row in result["words"]}
    assert len({group[m] for m in members["gun-free"]}) == 1 and len({group[m] for m in members["exercise"]}) == 1
    assert client.get(f"{API}/cases/reddit-el-people/usages").json() == result  # deterministic
    # Label-blind: references and predictions play no part in the order, tree, groups or words.
    from app.reference_planner import context_similarity as module
    real = module.load_case

    def blind(case_id):
        case = real(case_id)
        return case.model_copy(update={"occurrences": [o.model_copy(update={"references": {}, "predictions": []}) for o in case.occurrences]})

    monkeypatch.setattr(module, "load_case", blind)
    assert usages("reddit-el-people") == result


@needs_cache
def test_usages_of_a_small_case_keep_single_mention_words_and_one_group():
    result = usages("msnbc-diaz")
    if result["basis"] is None:
        pytest.skip(result["reason"])
    assert len(result["order"]) == 3 and result["groups"] == [0, 0, 0] and len(result["tree"]) == 2
    assert any(len(row["members"]) == 1 for row in result["words"])


def test_usages_without_vectors_say_so():
    result = usages("biodivtab-actinobacteria")
    assert result["basis"] is None and result["reason"]
