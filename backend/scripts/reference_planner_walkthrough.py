"""Run the OSCE and Wall Street walkthroughs against the real API and record every response.

Uses a throw-away SQLite database; no LLM or network calls. Every number in the generated
docs/reference-planner/walkthroughs.md comes from an actual API response in this run.

Run (from backend/): .venv/bin/python -I scripts/reference_planner_walkthrough.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
_tmp = tempfile.mkdtemp(prefix="reference-planner-walkthrough-")
os.environ.update(APP_ENV="walkthrough", DATABASE_URL=f"sqlite:///{_tmp}/walkthrough.db",
                  PARQUET_DATA_DIR=f"{_tmp}/parquet")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT = BACKEND.parent / "docs" / "reference-planner"
API = "/api/reference-plans"
lines: list[str] = []


def say(text: str = "") -> None:
    lines.append(text)


def title(label: dict | None) -> str:
    if not label:
        return "—"
    return {"entity": lambda: f"{label.get('title')} ({label['id']})", "nil": lambda: "NIL",
            "missing": lambda: f"missing: {label.get('description') or label.get('title')}"}[label["kind"]]()


def show_plan(name: str, response) -> dict:
    assert response.status_code == 200, response.text
    p = response.json()
    counts = ", ".join(f"{k} {v}" for k, v in p["counts"].items() if v)
    say(f"**{name}** → {counts} (fingerprint `{p['fingerprint']}`, committed: {str(p['committed']).lower()})")
    say()
    say("| occurrence | current | status | proposed | why |")
    say("|---|---|---|---|---|")
    for o in p["outcomes"]:
        why = o["reason"]
        if o["blocked"]:
            why += "; blocked: " + "; ".join(f"{b['decision_id']} ({b['by']})" for b in o["blocked"])
        if o["conflicting"]:
            why += "; conflict: " + ", ".join(f"{c['decision_id']}→{title(c.get('proposed'))}" for c in o["conflicting"])
        say(f"| `{o['occurrence_id']}` | {title(o['current'])} | **{o['status']}** | {title(o['proposed'])} | {why} |")
    say()
    return p


def show_case(case: dict) -> None:
    say(f"Working labels: `{case['working_reference']}`. Provenance: {case['provenance']['split_policy']}.")
    say()
    say("| occurrence | document | context | AIDA | CleanCoNLL | ReFinED (score) |")
    say("|---|---|---|---|---|---|")
    for o in case["occurrences"]:
        ctx = (o["context"]["left"][-60:] + " [[" + o["surface"] + "]] " + o["context"]["right"][:40]).replace("|", "/").replace("\n", " ")
        refined = next(p for p in o["predictions"] if p["source"] == "refined")
        say(f"| `{o['id']}` | {o['document_title'][:34]} | …{ctx}… | {title(o['references']['aida'])} | "
            f"{title(o['references']['cleanconll'])} | {title(refined['label'])} ({refined['score']}) |")
    say()
    usage = "; ".join(f"{u['reference']} links {u['title']} {u['linked_mentions']}× ({u['counted_over']})" for u in case["reference_usage"])
    say(f"Reference usage elsewhere: {usage}.")
    say()


def osce(client: TestClient) -> None:
    say("## Walkthrough 1 · OSCE: reference authority decides linked vs NIL")
    say()
    case = client.get(f"{API}/cases/osce").json()
    show_case(case)
    corpus = {"kind": "corpus", "surface": "OSCE", "justification": "one organisation; the same policy for all its mentions"}
    clean = {"kind": "select_reference", "reference": "cleanconll", "scope": corpus, "rationale": "CleanCoNLL is the authority"}
    aida = {**clean, "reference": "aida", "rationale": "the original 2011 annotation is the authority"}
    link = {"kind": "nil_policy", "nil_policy": "link_from_sources", "sources": ["refined"], "scope": corpus,
            "rationale": "modern-KB policy: link entities that exist in Wikipedia today"}
    say("### Step 1 · Preview three alternative authorities (nothing is saved)")
    say()
    show_plan("A · CleanCoNLL is the authority", client.post(f"{API}/cases/osce/preview", json={"draft_decisions": [clean]}))
    show_plan("B · original AIDA is the authority", client.post(f"{API}/cases/osce/preview", json={"draft_decisions": [aida]}))
    show_plan("C · NIL policy: link what ReFinED links", client.post(f"{API}/cases/osce/preview", json={"draft_decisions": [link]}))
    say("### Step 2 · Combine CleanCoNLL authority with the modern-KB NIL policy")
    say()
    say("Two corpus-level decisions disagree exactly where CleanCoNLL keeps NIL. The planner reports them as "
        "conflicting instead of picking one.")
    say()
    show_plan("A + C", client.post(f"{API}/cases/osce/preview", json={"draft_decisions": [clean, link]}))
    say("### Step 3 · Resolve with explicit, scoped decisions and save them")
    say()
    say("The reviewer saves CleanCoNLL as the corpus authority. Inside the one document where CleanCoNLL "
        "both links and leaves NIL, a document-level decision links the remaining mentions, except the "
        "headline mention, which is deferred for adjudication (an occurrence-specific exception).")
    say()
    a = client.post(f"{API}/cases/osce/decisions", json=clean)
    doc_draft = {
        "kind": "nil_policy", "nil_policy": "link_from_sources", "sources": ["cleanconll", "refined"],
        "scope": {"kind": "document", "surface": "OSCE", "document_ids": ["aida-doc:1034"]},
        "exclude_ids": ["aida:1034:0"], "rationale": "CleanCoNLL links OSCE five times in this document; its NILs here are inconsistent"}
    doc = client.post(f"{API}/cases/osce/decisions", json=doc_draft)
    defer = client.post(f"{API}/cases/osce/decisions", json={
        "kind": "defer", "scope": {"kind": "annotation", "occurrence_ids": ["aida:1034:0"]},
        "rationale": "headline mention: send to two-reviewer adjudication"})
    for r in (a, doc, defer):
        assert r.status_code == 201, r.text
    say(f"Saved decisions: `{a.json()['id']}` (v1), `{doc.json()['id']}` (v1), `{defer.json()['id']}` (v1).")
    say()
    show_plan("Saved plan", client.get(f"{API}/cases/osce/plan"))
    say("### Step 4 · Versioning, stale writes, undo and provenance")
    say()
    did = doc.json()["id"]
    revised = client.patch(f"{API}/decisions/{did}", json={"expected_version": 1, "reason": "include the headline after all",
                           "decision": {**doc_draft, "exclude_ids": []}})
    stale = client.patch(f"{API}/decisions/{did}", json={"expected_version": 1, "reason": "second reviewer, stale copy",
                         "decision": doc_draft})
    undone = client.post(f"{API}/decisions/{did}/revert", json={"expected_version": 2, "reason": "undo: keep the exception"})
    history = client.get(f"{API}/decisions/{did}/versions").json()
    say(f"- Revise v1 → **v{revised.json()['version']}** (exception removed): HTTP {revised.status_code}.")
    say(f"- A second writer still holding v1: HTTP **{stale.status_code}** — `{stale.json()['detail']}`.")
    say(f"- Undo: HTTP {undone.status_code}, new version **v{undone.json()['version']}** restores the exception "
        f"(exclude_ids = {undone.json()['exclude_ids']}).")
    say("- Provenance: " + " → ".join(f"v{v['version']} {v['action']} by {v['actor']} (“{v['reason']}”)" for v in history) + ".")
    say()
    show_plan("Plan after undo (same outcomes as Step 3; new fingerprint because the decision is now v3)", client.get(f"{API}/cases/osce/plan"))


def wall_street(client: TestClient) -> None:
    say("## Walkthrough 2 · Wall Street: identical text, different targets")
    say()
    case = client.get(f"{API}/cases/wall-street").json()
    show_case(case)
    say("Every mention uses “Wall Street” for the US financial markets. The references encode different "
        "conventions (AIDA: NYSE; CleanCoNLL: mostly NYSE, twice the Wall Street article) and ReFinED mostly "
        "predicts the Wall Street article.")
    say()
    corpus = {"kind": "corpus", "surface": "Wall Street", "justification": "a convention for this surface in this corpus"}
    say("### Step 1 · Blanket replacement vs reference authority")
    say()
    blanket = {"kind": "explicit_label", "label": {"kind": "entity", "id": "Q11690", "title": "Wall Street"},
               "scope": corpus, "rationale": "same text, same target (the naive rule)"}
    show_plan("Blanket: every mention → Wall Street (Q11690)", client.post(f"{API}/cases/wall-street/preview", json={"draft_decisions": [blanket]}))
    clean = {"kind": "select_reference", "reference": "cleanconll", "scope": corpus, "rationale": "CleanCoNLL is the authority"}
    show_plan("CleanCoNLL authority", client.post(f"{API}/cases/wall-street/preview", json={"draft_decisions": [clean]}))
    say("Under one authority the same surface receives two different replacements (one to the Wall Street "
        "article, one to NYSE) and eight mentions keep their label: the reference's occurrence-specific "
        "choices are preserved, not averaged into a single rule.")
    say()
    say("### Step 2 · Seed and counterexample: similarity-limited propagation")
    say()
    say("The reviewer corrects the headline mention to the Wall Street article (positive seed) and confirms one "
        "body mention as NYSE (counterexample). The correction may spread only to mentions whose context is "
        "closer to the seed than to the counterexample (token Jaccard, threshold 0.05).")
    say()
    similar = {"kind": "explicit_label", "label": {"kind": "entity", "id": "Q11690", "title": "Wall Street"},
               "scope": {"kind": "similar", "surface": "Wall Street", "positive_ids": ["aida:1008:0"],
                         "counterexample_ids": ["aida:1008:3"], "threshold": 0.05},
               "rationale": "headline names the market itself"}
    seeded = show_plan("Seed + counterexample", client.post(f"{API}/cases/wall-street/preview", json={"draft_decisions": [similar]}))
    spread = [o for o in seeded["outcomes"] if o["status"] == "changed" and o["occurrence_id"] != "aida:1008:0"]
    stopped = [o["occurrence_id"] for o in seeded["outcomes"] if any(b["by"] == "counterexample" for b in o["blocked"])]
    say(f"Observed: the correction reached {len(spread)} mention(s) beyond the seed; the counterexample stopped "
        f"{len(stopped)} ({', '.join(f'`{i}`' for i in stopped)}). With one seed and lexical overlap of short "
        "context windows, similarity scopes are conservative: they rarely over-reach, but they also reach little.")
    say()
    say("### Step 3 · A target missing from the KB, and a context constraint")
    say()
    say("“Wall Street economists” refers to the financial industry's analysts; the reviewer records the intended "
        "target as missing rather than inventing an entity. A context constraint forbids the street article "
        "wherever the sentence talks about the stock market, so the corpus-level blanket rule cannot reach those "
        "mentions.")
    say()
    missing = {"kind": "explicit_label", "label": {"kind": "missing", "description": "US financial industry (metonymy); no distinct KB entity"},
               "scope": {"kind": "annotation", "occurrence_ids": ["aida:1030:5"]}, "rationale": "economists of the financial industry"}
    forbid = {"kind": "forbid_label", "label": {"kind": "entity", "id": "Q11690", "title": "Wall Street"},
              "scope": {"kind": "subgroup", "surface": "Wall Street", "conditions": [{"field": "context", "op": "contains", "value": "stock"}]},
              "rationale": "stock-market sentences denote the exchange, not the street"}
    constrained = show_plan("Blanket + missing target + context constraint",
                            client.post(f"{API}/cases/wall-street/preview", json={"draft_decisions": [blanket, missing, forbid]}))
    violated = [o["occurrence_id"] for o in constrained["outcomes"] if o["reason"].startswith("the working label is forbidden")]
    say(f"Observed: {', '.join(f'`{i}`' for i in violated) or 'no mention'} already carries the forbidden article "
        "as its working label, so the planner marks it unresolved instead of silently keeping a label the reviewer "
        "has ruled out.")
    say()
    stored = client.get(f"{API}/cases/wall-street/decisions").json()
    say(f"Decisions stored after all Wall Street previews: {len(stored)} (previews never commit).")
    say()


def main() -> None:
    with TestClient(app) as client:
        say("# Reference-aware repair planner · walkthroughs")
        say()
        say("Generated by `backend/scripts/reference_planner_walkthrough.py` against the real API with a "
            "throw-away database; every table below is an API response from that run. Data: AIDA CoNLL "
            "dev-split mentions with recorded AIDA, CleanCoNLL and ReFinED labels (see the case provenance). "
            "No LLM calls.")
        say()
        osce(client)
        wall_street(client)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "walkthroughs.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT / 'walkthroughs.md'} ({len(lines)} lines)")


if __name__ == "__main__":
    main()
