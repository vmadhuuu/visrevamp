"""Final evaluation: the focused refinement experiment (evaluation/eurovis/final-eval/protocol.json). Not a user study.

    cd backend
    .venv/bin/python -I scripts/eurovis/final_eval/experiment.py freeze-code  # code digests into protocol.json (once)
    .venv/bin/python -I scripts/eurovis/final_eval/experiment.py freeze       # the protocol, once the author's policy is FINAL
    .venv/bin/python -I scripts/eurovis/final_eval/experiment.py status     # what is ready, what blocks
    REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en-eval \
        .venv/bin/python -I scripts/eurovis/final_eval/experiment.py run    # the five conditions; P3/preview answers recorded once
    REFERENCE_PROVIDER_AUTHORIZED_DATASETS=mewsli9-en-eval \
        .venv/bin/python -I scripts/eurovis/final_eval/experiment.py control  # unchanged-reading re-inference replicates

Conditions (per convention, per seed, one shared permutation of the DERIVATION split):
  S1  instance-only: the queried occurrence takes the oracle's answer.
  S2  fixed-scope propagation: also every unreviewed occurrence of the convention (either split) whose current annotation
      equals the queried one's old annotation takes the answer.
  S3  S2 with matched verification: the propagation is applied only if the first V unreviewed affected DERIVATION
      occurrences (seed order, budget-charged) all have the propagated answer as their oracle answer.
  S4  unguarded LLM refinement: P3 is asked for every challenge (diagnosis bypassed in this process only) and every
      executable refinement is authorized: no expectation check, no protection check, no verification.
  S5  ConVera: diagnosis (decision 318); P3 when the routed actions include agent_revision; preview; authorization only if
      (a) the expectation is achieved, (b) no reviewed occurrence is contradicted, (c) the first V unreviewed affected
      DERIVATION occurrences are verified correct (budget-charged); otherwise the routed one-occurrence fallback.
TEST occurrences are never queried, verified, used as examples or read by any acceptance step; their references are read
only by `score`. S4 and S5 generate, preview and accept refinements on the derivation-only view of the case (splitcases.py),
so a test occurrence's source context is not read until an interpretation is frozen; each authorized interpretation is then
compiled on the test-only view, which is how the change reaches unseen occurrences. References come from the author's sheets through protocol.reference_policy; until both sheets are complete
and the policy is set, every step that needs them writes BLOCKED.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "final_study"), str(HERE.parent), str(HERE.parents[2])]
import fe  # noqa: E402,F401  (rebinds fs_common to final-eval before anything imports it)
from fs_common import PROTOCOL, RECORDINGS, STUDY, read_jsonl, write_jsonl  # noqa: E402
from oracle_sim import Answer, Oracle, same  # noqa: E402
from splitcases import derivation, test_view  # noqa: E402

KINDS = ("entity", "nil", "withhold", "not_applicable", "undecidable")
# Amendment A-2: the semantic decision behind an annotation, recorded separately from the annotation itself, because
# preserving an existing annotation does not establish correct applicability reasoning.
DECISIONS = ("link", "nil", "withhold", "outside")
DECISION_OF_KIND = {"entity": "link", "nil": "nil", "withhold": "withhold", "not_applicable": "outside"}


def decision_of(action: str | None, label: str | None) -> str:
    """The planner action's semantic decision: set_entity -> link, set_nil -> nil, withhold -> withhold, outside_scope ->
    outside; keep (the convention applies and confirms the current annotation) -> nil for a NIL annotation, else link."""
    if action == "withhold":
        return "withhold"
    if action == "outside_scope":
        return "outside"
    if action == "set_nil" or (action != "set_entity" and str(label or "nil:").startswith("nil")):
        return "nil"
    return "link"


def answer_decision(answer: Answer) -> str | None:
    """A reviewer decision's semantic kind: an explicit label, defer (withhold) or confirm_current (outside)."""
    return DECISION_OF_KIND.get(getattr(answer, "kind", "entity" if str(answer.reference).startswith("entity:") else "nil"))


@dataclass
class Judgment(Answer):
    """One human reference (amendment A-1): its kind is kept, so a QID, NIL, withholding, non-applicability and an
    undecidable judgment are never merged. For `withhold` and `not_applicable` the correct final state is the occurrence's
    existing annotation (simulate() sets `reference` to it); they differ in how they are challenged and decided."""

    kind: str = "entity"

V = PROTOCOL["conditions"]["verification_V"]
SEEDS = list(range(1, PROTOCOL["conditions"]["seeds"] + 1))
SPLITS = json.loads((STUDY / "population" / "splits.json").read_text())
EXPOSED = set((STUDY / "population" / "liberal_exposed_targets.txt").read_text().split())
LIVE_KG = RECORDINGS / "kg-experiment"  # amendment A-4: Wikidata answers read live by a run, replayed first by the next
CODE = ["backend/app/reference_planner/refinement.py", "backend/app/reference_planner/contextual.py", "backend/app/reference_planner/compilation.py",
        "backend/app/reference_planner/interpretations.py", "backend/app/reference_planner/compiler.py", "backend/app/reference_planner/intent.py",
        "backend/app/api/reference_planner.py", "backend/app/core/config.py", "backend/scripts/eurovis/final_eval/experiment.py", "backend/scripts/eurovis/final_study/api_system.py",
        "backend/scripts/eurovis/final_study/infer_fs.py", "backend/scripts/eurovis/final_study/oracle_sim.py",
        "backend/scripts/eurovis/final_study/replay_fs.py", "backend/scripts/eurovis/final_eval/splitcases.py",
        "backend/scripts/eurovis/final_eval/infer.py", "backend/scripts/eurovis/final_eval/fe.py"]


# ---- references (the author's sheets through the predeclared policy) ------------------------------------------------

def references() -> dict[str, dict[str, Judgment]] | None:
    policy = PROTOCOL.get("reference_policy", {})
    if not str(policy.get("_status", "")).startswith("FINAL"):
        return None
    out: dict[str, dict[str, Judgment]] = {}
    # Amendment A-3: the protocol names the reference sheets (default: the author's). Their kind is reported with every result.
    sheets = (PROTOCOL.get("references") or {}).get("sheets") or {"mewsli9-en-governor-eval": "R_governor.csv", "mammotab-liberal-eval": "R_liberal.csv"}
    for case_id, sheet in sheets.items():
        with (STUDY / "references" / sheet).open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        if any(not r["category"] for r in rows):
            return None
        mapping = policy[case_id]
        answers = {}
        for r in rows:
            rule = mapping[r["category"]]  # "referent" | "concept:Q.." | "nil" | "withhold" | "not_applicable" | "undecidable"
            reason = " ".join(x for x in (r.get("reason_code", ""), r.get("author_reason", "")) if x).strip()
            if rule == "referent":
                answers[r["occurrence_id"]] = Judgment(f"entity:{r['referent_qid']}", reason, "entity")
            elif rule.startswith("concept:"):
                answers[r["occurrence_id"]] = Judgment(f"entity:{rule.removeprefix('concept:')}", reason, "entity")
            elif rule == "nil":
                answers[r["occurrence_id"]] = Judgment("nil:", reason, "nil")
            elif rule in ("withhold", "not_applicable"):
                answers[r["occurrence_id"]] = Judgment(f"{rule}:", reason, rule)  # resolved to the existing annotation in simulate()
            elif rule == "undecidable":
                answers[r["occurrence_id"]] = Judgment("undecidable", reason, "undecidable")
            else:
                raise SystemExit(f"reference_policy maps {r['category']!r} to an unknown outcome {rule!r}")
        out[case_id] = answers
    return out


def reference_kind() -> str:
    """How the references were produced (A-3): reported with every result so AI references are never presented as human."""
    return (PROTOCOL.get("references") or {}).get("kind", "human (the first author)")


def split_of(case_id: str, occurrence: dict) -> str:
    return SPLITS[case_id]["assignment"][occurrence["document_id"]]


def held_out(case_id: str, occurrence: dict) -> bool:
    return occurrence["predictions"][0]["provenance"].get("target_id") not in EXPOSED


# ---- the system under test (the real HTTP API, final-eval recordings) ------------------------------------------------

def systems():
    import api_system  # noqa: PLC0415  (imports fs_common.RECORDINGS as rebound by fe)

    from app.core.config import get_settings  # noqa: PLC0415
    from app.reference_planner import refinement  # noqa: PLC0415

    api_system.API_DIR = RECORDINGS / "api"
    os.environ["REFERENCE_CONTEXTUAL_REPLAY"] = str(api_system.API_DIR)
    get_settings.cache_clear()
    API = api_system.API  # noqa: N806
    import splitcases  # noqa: PLC0415

    splitcases.install()  # derivation-only and test-only views, this process only
    for case_id in fe.CASES:  # the views read the same frozen reading, recorded answers and Wikidata snapshot as the case
        for view in (derivation(case_id), test_view(case_id)):
            for sub in ("readings", "contextual", "kg"):
                source, target = RECORDINGS / sub / f"{case_id}.json", RECORDINGS / sub / f"{view}.json"
                if source.is_file() and not target.is_file():
                    target.write_bytes(source.read_bytes())
    # Amendment A-4: the Wikidata answers this run reads beyond the recorded snapshot are kept (flush_live_kg) and replayed
    # first on a later run, so a recorded run replays without the network. The planner's own preview pinning is unchanged.
    from app.reference_planner.kg import ChainKG, RecordingKG, ReplayKG, WikidataKG  # noqa: PLC0415

    for case_id in fe.CASES:
        for view in (case_id, derivation(case_id), test_view(case_id)):
            pinned, earlier = RECORDINGS / "kg" / f"{view}.json", LIVE_KG / f"{view}.json"
            if view in api_system._KG or not pinned.is_file():
                continue
            live = RecordingKG(ChainKG(ReplayKG.from_file(earlier), WikidataKG()) if earlier.is_file() else WikidataKG())
            api_system._KG[view] = (ChainKG(ReplayKG.from_file(pinned), live), live)

    class ConVera(api_system.ApiSystem):
        """S5 (and S4, unguarded): P3 whenever agent_revision is among the routed actions (EX-1 rule, predeclared here); the full option logged."""

        unguarded = False

        def challenge(self, case_id: str, oid: str, answer: Answer, with_reason: bool) -> dict[str, Any]:
            if self.unguarded:
                original = refinement.diagnose
                refinement.diagnose = lambda *a, **k: {**original(*a, **k), "p3_warranted": True}  # S4 only, this process only
                try:
                    out = self._challenge(case_id, oid, answer, with_reason, force=True)
                finally:
                    refinement.diagnose = original
                return out
            return self._challenge(case_id, oid, answer, with_reason, force=False)

        def _record(self, case_id: str, oid: str, answer: Answer, with_reason: bool) -> dict[str, Any]:
            """A withholding is challenged as "withhold"; a non-applicability as outside the convention, keeping the current
            annotation (amendment A-1); every other judgment as the final study's wrong-target challenge."""
            kind = getattr(answer, "kind", "entity")
            if kind not in ("withhold", "not_applicable"):
                return super().challenge(case_id, oid, answer, with_reason)
            c = self._case(case_id)
            payload = {"withhold": {"kind": "wrong_target", "expected_action": "withhold"},
                       "not_applicable": {"kind": "outside_scope", "expected_action": "keep_existing"}}[kind]
            made = self.client.post(f"{API}/interpretations/{c['interpretation']}/challenges", json={
                **payload, "occurrence_ids": [oid], "feedback": answer.reason if with_reason else "", "compilation_id": c["compiled"]["id"]})
            if made.status_code != 201:
                return {"error": f"challenge {made.status_code}: {made.text[:300]}"}
            challenge = made.json()
            diagnosis = self.client.get(f"{API}/challenges/{challenge['id']}/suggestions").json().get("diagnosis") or {}
            return {"challenge_id": challenge["id"], "source": diagnosis.get("source"), "route": diagnosis.get("route"),
                    "routed_actions": diagnosis.get("actions"), "p3_called": False}

        def correct(self, case_id: str, oid: str, answer: Answer) -> None:
            """The one-occurrence decision: withhold -> defer; not applicable -> confirm the current annotation; otherwise the
            final study's exact label."""
            kind = getattr(answer, "kind", "entity")
            if kind not in ("withhold", "not_applicable"):
                return super().correct(case_id, oid, answer)
            c = self._case(case_id)
            response = self.client.post(f"{API}/cases/{case_id}/decisions", json={
                "kind": "defer" if kind == "withhold" else "confirm_current", "scope": {"kind": "annotation", "occurrence_ids": [oid]},
                "rationale": f"final evaluation: the reference says {kind.replace('_', ' ')} for this occurrence", "actor": "oracle (simulation)"})
            assert response.status_code == 201, response.text
            c["decisions"][oid] = answer.reference

        def _challenge(self, case_id: str, oid: str, answer: Answer, with_reason: bool, force: bool) -> dict[str, Any]:
            out = self._record(case_id, oid, answer, with_reason)
            if out.get("error") or out.get("p3_called"):
                return self._log(out)
            if not force and "agent_revision" not in (out.get("routed_actions") or []):
                return out
            c = self._case(case_id)
            reply = self.client.post(f"{API}/challenges/{out['challenge_id']}/agent-revision", json={"contextual": True})
            out.update({"p3_called": True, "p3_http": reply.status_code})
            if reply.status_code != 200:
                out["error"] = reply.text[:300]
                return out
            option = reply.json()
            out.update({k: option.get(k) for k in ("kind", "expectation", "extra", "distinction", "description", "failure")})
            out["p3_kind"] = option.get("kind")
            if option.get("kind") == "agent_revision":
                out["after_labels"] = {d["occurrence_id"]: (c["decisions"].get(d["occurrence_id"]) or api_system.resulting(d["after"]))
                                       for d in option["preview"].get("diffs", [])}
                out["_option"] = option
            return self._log(out)

        @staticmethod
        def _log(out: dict[str, Any]) -> dict[str, Any]:
            option = out.get("_option") or {}
            preview = option.get("preview") or {}
            out["preview_log"] = {"complete": preview.get("complete"), "reason": preview.get("reason"), "contextual": preview.get("contextual"),
                                  "by_cause": (preview.get("summary") or {}).get("by_cause"), "partition": preview.get("partition"),
                                  "diffs": [{"occurrence_id": d["occurrence_id"], "changes": d["changes"], "cause": d.get("cause"),
                                             "before": d["before"].get("planner_status"), "after": d["after"].get("planner_status")}
                                            for d in preview.get("diffs", [])]} if option else None
            return out

        def _case(self, case_id: str) -> dict[str, Any]:
            c = super()._case(case_id)
            c.setdefault("compiled_ids", {a["occurrence_id"] for a in c["compiled"]["assessments"]})
            return c

        def apply_to_test(self, case_id: str) -> dict[str, Any]:
            """The derivation view's CURRENT (frozen, authorized) interpretation, compiled with contextual inference on the
            test-only view: the first time any test occurrence's context is read. Returns occurrence -> (annotation, status,
            semantic decision)."""
            d = self._case(derivation(case_id))
            body = self.client.get(f"{API}/conventions/{d['convention']}/interpretations").json()[0]["body"]
            # an exact exception names a derivation occurrence; it cannot (and need not) carry over to unseen ones
            body = {**body, "exceptions": [e for e in body.get("exceptions", []) if e.get("occurrence_id") not in d["compiled_ids"]]}
            # Amendment A-4: ONE convention on the test view per run. The first application authorizes it; every later
            # one revises that same interpretation (as the derivation view is revised). Authorizing a second convention
            # made every test occurrence an unresolved convention overlap, which the planner withholds.
            held = self.__dict__.setdefault("_test_interpretation", {})
            if case_id not in held:
                reading = json.loads((RECORDINGS / "readings" / f"{case_id}.json").read_text())
                made = self.client.post(f"{API}/cases/{test_view(case_id)}/convention-drafts/authorize", json={
                    "convention": reading["convention"], "body": body, "examples": [],
                    "reason": "final evaluation: the frozen revised interpretation applied to unseen occurrences"}).json()
                interpretation = made["interpretation"]
                held[case_id] = (made["convention"]["id"], interpretation["id"])
            else:
                convention_id, interpretation_id = held[case_id]
                current = next(i for i in self.client.get(f"{API}/conventions/{convention_id}/interpretations").json() if i["id"] == interpretation_id)
                revised = self.client.patch(f"{API}/interpretations/{interpretation_id}", json={
                    "expected_version": current["version"], "body": body,
                    "reason": "final evaluation: the next frozen revised interpretation applied to unseen occurrences"})
                assert revised.status_code == 200, revised.text[:300]
                interpretation = revised.json()
            self.client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": interpretation["version"], "reason": "final evaluation"})
            compiled = self.client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={"contextual": True}).json()
            overlaps = [a["occurrence_id"] for a in compiled["assessments"] for x in a.get("conflicts") or []
                        if x.get("kind") == "convention_overlap" and x.get("resolution") != "consistent"]
            assert not overlaps, f"the test view has a competing convention (A-4): {overlaps[:3]}"
            out: dict[str, Any] = {a["occurrence_id"]: (api_system.resulting(a), (a.get("contextual") or {}).get("status"),
                                                        decision_of(a.get("action"), api_system.resulting(a))) for a in compiled["assessments"]}
            out["_contextual"] = (compiled.get("contextual") or {}).get("status")
            return out

        def authorize(self, case_id: str, attempt: dict[str, Any]) -> dict[str, str | None]:
            before = {a["occurrence_id"]: a for a in self._case(case_id)["compiled"]["assessments"]}
            labels = super().authorize(case_id, attempt)
            after = {a["occurrence_id"]: a for a in self._case(case_id)["compiled"]["assessments"]}
            attempt["recompile_causes"] = {o: cause(before[o], after[o]) for o in after if before.get(o) != after[o]}
            attempt["decisions"] = {o: decision_of(after[o].get("action"), labels.get(o)) for o in after}  # A-2
            attempt["applicability_only"] = [o for o in after if labels.get(o) == api_system.resulting(before[o])
                                             and (before[o].get("applicability") or {}).get("status") != (after[o].get("applicability") or {}).get("status")]
            return labels

    return ConVera.factory()


def cause(before: dict, after: dict) -> str:
    """refinement.change_cause over compiled assessments (JSON)."""
    b, a = before.get("contextual"), after.get("contextual")
    if not b or not a:
        return "planner"
    if a.get("status") != b.get("status"):
        return "added_requirement" if a.get("checks") and a.get("key") == b.get("key") else "reread"
    if (a.get("selection"), a.get("selected")) != (b.get("selection"), b.get("selected")):
        return "reselection"
    return "planner"


# ---- one run ---------------------------------------------------------------------------------------------------------

class Run:
    def __init__(self, condition: str, seed: int, case_id: str, state: dict, baseline: dict, split: dict, decisions: dict | None = None) -> None:
        self.condition, self.seed, self.case_id = condition, seed, case_id
        self.state, self.initial, self.baseline, self.split = dict(state), dict(state), baseline, split
        # A-2: the semantic decision behind each current annotation (initially B2's planner action)
        self.decision: dict[str, str] = dict(decisions or {o: decision_of(None, label) for o, label in state.items()})
        self.initial_decision = dict(self.decision)
        self.order = [o for o in sorted(state) if split[o] == "derivation"]
        random.Random(seed).shuffle(self.order)
        self.reviewed: dict[str, Answer] = {}
        self.steps: list[dict] = []
        self.applicability_only: set[str] = set()
        self.test_status: dict[str, str | None] = {}  # contextual status of each test occurrence under the current interpretation

    def spent(self) -> int:
        return len(self.reviewed)

    def set(self, oid: str, label: str | None, why: str, record: dict, cause_: str = "oracle", decision: str | None = None) -> None:
        if not same(self.state[oid], label):
            record["changes"].append({"occurrence_id": oid, "from": self.state[oid], "to": label, "why": why, "cause": cause_, "split": self.split[oid],
                                      "decision_from": self.decision.get(oid), "decision_to": decision or self.decision.get(oid)})
            self.state[oid] = label
        elif decision is not None and decision != self.decision.get(oid):  # same annotation, different reasoning (A-2)
            record.setdefault("decision_changes", []).append({"occurrence_id": oid, "from": self.decision.get(oid), "to": decision, "why": why,
                                                              "split": self.split[oid]})
        if decision is not None:
            self.decision[oid] = decision


def instance(run: Run, oid: str, answer: Answer, record: dict) -> None:
    run.set(oid, answer.reference if answer.decidable else run.baseline[oid], "instance", record,
            decision=answer_decision(answer) if answer.decidable else None)


def verify(run: Run, oracle: Oracle, affected: list[str], budget: int) -> list[dict]:
    out = []
    for other in [o for o in run.order if o in affected and o not in run.reviewed][:V]:
        if run.spent() >= budget:
            break
        checked = oracle.ask(other)
        run.reviewed[other] = checked
        out.append({"occurrence_id": other, "answer": checked.reference})
    return out


def contradicts(run: Run, oid: str, label: str | None) -> bool:
    """Policy (b): a refinement would give a reviewed occurrence something other than its known answer (undecidable: its state)."""
    answer = run.reviewed[oid]
    return not same(label, answer.reference) if answer.decidable else not same(label, run.state[oid])


def step(run: Run, oracle: Oracle, oid: str, system: Any, budget: int) -> dict:
    answer = oracle.ask(oid)
    run.reviewed[oid] = answer
    record: dict[str, Any] = {"queried": oid, "answer": answer.reference, "answer_kind": getattr(answer, "kind", "entity"), "changes": []}
    old = run.state[oid]
    right = (answer.decidable and same(old, answer.reference)) or (not answer.decidable and same(old, run.baseline[oid]))
    if right:
        record["kind"] = "confirmed"
        return record
    c = run.condition
    if c in ("S2", "S3") and answer.decidable:
        affected = [o for o in run.state if o != oid and o not in run.reviewed and same(run.state[o], old)]
        accept = True
        if c == "S3" and affected:
            checks = verify(run, oracle, [o for o in affected if run.split[o] == "derivation"], budget)
            record["verification"] = checks
            accept = all(run.reviewed[v["occurrence_id"]].decidable and same(target_for(run, answer, v["occurrence_id"]), run.reviewed[v["occurrence_id"]].reference)
                         for v in checks)
            for v in checks:  # every judged occurrence ends at its answer
                checked = run.reviewed[v["occurrence_id"]]
                run.set(v["occurrence_id"], checked.reference if checked.decidable else run.baseline[v["occurrence_id"]], "verified", record,
                        decision=answer_decision(checked) if checked.decidable else None)
        record["propagation"] = {"affected": len(affected), "accepted": accept}
        if accept:
            for o in affected:
                if o not in run.reviewed:
                    run.set(o, target_for(run, answer, o), "propagated", record, "propagation", decision=answer_decision(answer))
        instance(run, oid, answer, record)
        record["kind"] = "propagation" if accept and affected else "instance"
        return record
    if c in ("S4", "S5"):
        view = derivation(run.case_id)  # refinement generation, preview and acceptance never read a test occurrence
        attempt = system.challenge(view, oid, answer, with_reason=True)
        record["challenge"] = {k: attempt.get(k) for k in ("challenge_id", "source", "route", "routed_actions", "p3_called", "p3_kind", "failure",
                                                             "expectation", "extra", "error", "preview_log", "distinction")}
        accepted, why = False, []
        if attempt.get("p3_kind") == "agent_revision":
            after = attempt.get("after_labels") or {}
            if c == "S5":
                if (attempt.get("expectation") or {}).get("status") != "achieves":
                    why.append("a")
                if any(contradicts(run, o, lbl) for o, lbl in after.items() if o != oid and o in run.reviewed):
                    why.append("b")
                if not why:
                    pending = [o for o in after if o not in run.reviewed and o != oid and run.split[o] == "derivation" and not same(after[o], run.state[o])]
                    checks = verify(run, oracle, pending, budget)
                    record["verification"] = [v | {"proposed": after[v["occurrence_id"]]} for v in checks]
                    if any(not (Answer(v["answer"]).decidable and same(after[v["occurrence_id"]], v["answer"])) for v in checks):
                        why.append("c")
            accepted = not why
            if accepted:
                labels = system.authorize(view, attempt)
                causes, decisions = attempt.get("recompile_causes", {}), attempt.get("decisions", {})
                for o, lbl in labels.items():
                    if o in run.reviewed and o != oid:
                        continue  # a reviewed occurrence keeps its human decision (planner precedence)
                    run.set(o, lbl, "refinement", record, causes.get(o, "planner"), decision=decisions.get(o))
                # the interpretation is now frozen: only now are the unseen (test) occurrences read, under it
                applied = system.apply_to_test(run.case_id)
                record["test_application"] = {"occurrences": len(applied), "contextual": applied.pop("_contextual", None)}
                for o, (lbl, status, decision) in applied.items():
                    if same(lbl, run.state[o]) and status != run.test_status.get(o):
                        run.applicability_only.add(o)
                    run.set(o, lbl, "refinement_frozen", record, "frozen_interpretation", decision=decision)
                    run.test_status[o] = status
        record["authorization"] = {"accepted": accepted, "rejected_because": why} if attempt.get("p3_kind") == "agent_revision" else None
        if not accepted:
            system.correct(view, oid, answer)
            instance(run, oid, answer, record)
        for v in record.get("verification", []):
            checked = run.reviewed[v["occurrence_id"]]
            if checked.decidable:
                system.correct(view, v["occurrence_id"], checked)
            run.set(v["occurrence_id"], checked.reference if checked.decidable else run.baseline[v["occurrence_id"]], "verified", record,
                    decision=answer_decision(checked) if checked.decidable else None)
        record["kind"] = "refinement_authorized" if accepted else ("instance_fallback" if attempt.get("p3_called") else "instance_route")
        return record
    instance(run, oid, answer, record)
    record["kind"] = "instance"
    return record


def resolve(refs: dict[str, Judgment], baseline: dict[str, str | None]) -> dict[str, Judgment]:
    """withhold / not_applicable -> the occurrence's existing annotation as the correct final state, kind kept."""
    return {o: (Judgment(baseline.get(o) or "nil:", j.reason, j.kind) if j.kind in ("withhold", "not_applicable") else j) for o, j in refs.items()}


def target_for(run: Run, answer: Answer, other: str) -> str | None:
    """What a propagation of `answer` gives another occurrence: the same label, or, for a withholding or a
    non-applicability, that occurrence's own existing annotation (it is withheld or excluded in turn)."""
    return run.baseline[other] if getattr(answer, "kind", "entity") in ("withhold", "not_applicable") else answer.reference


def simulate(condition: str, seed: int, case_id: str, b2: dict, refs: dict[str, Judgment], factory: Any) -> Run:
    occ = {o["id"]: o for o in json.loads((fe.fs_common.BACKEND / "app" / "reference_planner" / "fixtures" / f"{case_id}.json").read_text())["occurrences"]}
    split = {o: split_of(case_id, occ[o]) for o in occ}
    run = Run(condition, seed, case_id, {o: b2[o]["resulting"] for o in occ}, {o: b2[o]["baseline"] for o in occ}, split,
              {o: decision_of(b2[o].get("action"), b2[o]["resulting"]) for o in occ})
    run.test_status = {o: (b2[o].get("contextual") or {}).get("status") for o in occ if split[o] == "test"}
    refs = resolve(refs, run.baseline)
    oracle = Oracle({o: refs[o] for o in run.order})  # the oracle holds DERIVATION answers only: a test reference cannot be asked
    system = factory() if condition in ("S4", "S5") else None
    if system is not None:
        system.unguarded = condition == "S4"
    budget = len(run.order)
    while run.spent() < budget:
        oid = next((o for o in run.order if o not in run.reviewed), None)
        if oid is None:
            break
        record = step(run, oracle, oid, system, budget)
        record.update({"condition": condition, "seed": seed, "case": case_id, "judgments_after": run.spent()})
        run.steps.append(record)
    assert all(split[o] == "derivation" for o in run.reviewed), "a test occurrence was queried"
    return run


# ---- scoring (the only reader of TEST references) ------------------------------------------------------------------

def classify(before: str | None, after: str | None, ref: Answer, applicability_only: bool) -> str:
    """beneficial | harmful | lateral | unresolved (changed, reference undecidable) | preserved (right, unchanged) |
    unchanged_wrong | unchanged_undecidable | applicability_only (annotation unchanged, its reading changed)."""
    if same(before, after):
        if applicability_only:
            return "applicability_only"
        if not ref.decidable:
            return "unchanged_undecidable"
        return "preserved" if same(before, ref.reference) else "unchanged_wrong"
    if not ref.decidable:
        return "unresolved"
    if same(after, ref.reference):
        return "beneficial"
    return "harmful" if same(before, ref.reference) else "lateral"


def score(runs: list[Run], refs: dict[str, dict[str, Answer]]) -> dict:
    out: dict[str, Any] = defaultdict(dict)
    for (condition, case_id), items in _group(runs).items():
        occ = {o["id"]: o for o in json.loads((fe.fs_common.BACKEND / "app" / "reference_planner" / "fixtures" / f"{case_id}.json").read_text())["occurrences"]}
        test = [o for o in occ if split_of(case_id, occ[o]) == "test" and held_out(case_id, occ[o])]
        refs_case = resolve(refs[case_id], {o: items[0].baseline[o] for o in occ})
        derivation = [o for o in occ if split_of(case_id, occ[o]) == "derivation" and held_out(case_id, occ[o])]
        classes = Counter()
        for r in items:
            for o in test:
                classes[classify(r.initial[o], r.state[o], refs_case[o], o in r.applicability_only)] += 1
        agreement = agreement_of(items, test, refs_case)
        decidable_d = [o for o in derivation if refs_case[o].decidable]
        acc = [sum(same(r.state[o], refs_case[o].reference) for o in decidable_d) / max(1, len(decidable_d)) for r in items]
        steps = [s for r in items for s in r.steps]
        chal = [s for s in steps if "challenge" in s]
        out[case_id][condition] = {
            "seeds": len(items), "test_held_out": len(test), "test_outcomes_summed_over_seeds": dict(classes),
            "test_outcomes_per_seed_mean": {k: v / len(items) for k, v in classes.items()},
            "derivation_accuracy_final_mean": sum(acc) / len(acc), "judgments_mean": sum(r.spent() for r in items) / len(items),
            "propagations": sum(1 for s in steps if s.get("kind") == "propagation"),
            "test_reference_kinds": dict(Counter(refs_case[o].kind for o in test)),
            "test_agreement": agreement,
            "counterexamples": sum(1 for s in steps if s.get("kind") != "confirmed" and s["queried"] in derivation),
            "resolved_by": dict(Counter(s.get("kind") for s in steps if s.get("kind") != "confirmed")),
            "verification_judgments": sum(len(s.get("verification", [])) for s in steps),
            "challenges": len(chal), "diagnosed": dict(Counter(s["challenge"].get("source") for s in chal)),
            "p3_called": sum(1 for s in chal if s["challenge"].get("p3_called")),
            "p3_outcomes": dict(Counter(f"{s['challenge'].get('p3_kind')}/{s['challenge'].get('failure')}" for s in chal if s["challenge"].get("p3_called"))),
            "preview_incomplete": sum(1 for s in chal if (s["challenge"].get("preview_log") or {}).get("complete") is False),
            "preview_incomplete_reasons": dict(Counter(((s["challenge"].get("preview_log") or {}).get("reason") or "")[:120]
                                                       for s in chal if (s["challenge"].get("preview_log") or {}).get("complete") is False)),
            "rejected_by_clause": dict(Counter(w for s in steps for w in ((s.get("authorization") or {}).get("rejected_because") or []))),
            "authorized": sum(1 for s in steps if s.get("kind") == "refinement_authorized"),
            "change_causes": dict(Counter(ch["cause"] for s in steps for ch in s["changes"] if ch["why"] in ("refinement", "propagated"))),
            "note": "counts summed over seeds; a refinement recorded once is replayed in every seed that reaches it",
        }
    return out


def agreement_of(items: list[Run], test: list[str], refs_case: dict[str, Answer]) -> dict:
    """Amendment A-2. On decidable held-out TEST occurrences, per reference kind and overall, mean per seed and at the
    start (B2): annotation outcome agreement (the final annotation equals the reference's correct final state), semantic
    decision agreement (the decision behind it equals the reference's kind: link / nil / withhold / outside), both, and
    outcome without decision (the right annotation for a different reason, e.g. preserved but not recognized as
    outside the convention). Counts, so populations can be pooled by summing."""
    def tally(state: dict, decision: dict) -> dict:
        out: dict[str, dict[str, int]] = defaultdict(lambda: {"n": 0, "outcome": 0, "decision": 0, "both": 0, "outcome_without_decision": 0})
        for o in test:
            ref = refs_case[o]
            if not ref.decidable or ref.kind not in DECISION_OF_KIND:
                continue
            outcome, dec = same(state[o], ref.reference), decision.get(o) == DECISION_OF_KIND[ref.kind]
            for key in (ref.kind, "all"):
                t = out[key]
                t["n"] += 1
                t["outcome"] += outcome
                t["decision"] += dec
                t["both"] += outcome and dec
                t["outcome_without_decision"] += outcome and not dec
        return out

    final = [tally(r.state, r.decision) for r in items]
    keys = sorted({k for t in final for k in t})
    mean = {k: {m: sum(t[k][m] for t in final if k in t) / len(final) for m in ("n", "outcome", "decision", "both", "outcome_without_decision")} for k in keys}
    start = tally(items[0].initial, items[0].initial_decision)
    return {"final_per_seed_mean": mean, "initial_B2": {k: dict(v) for k, v in start.items()},
            "note": "counts on decidable held-out test occurrences; rates = count / n; withhold and not_applicable outcomes are right when the existing annotation stays"}


def _group(runs: list[Run]) -> dict[tuple[str, str], list[Run]]:
    g: dict[tuple[str, str], list[Run]] = defaultdict(list)
    for r in runs:
        g[(r.condition, r.case_id)].append(r)
    return g


# ---- commands ----------------------------------------------------------------------------------------------------------

def b2_rows() -> dict[str, dict]:
    path = STUDY / "raw" / "predictions_B2.jsonl"
    if not path.is_file():
        return {}
    return {r["occurrence_id"]: r for r in read_jsonl(path)}


def status() -> dict:
    refs = references()
    readings = {c: (RECORDINGS / "readings" / f"{c}.json").is_file() for c in fe.CASES}
    return {"conventions_final": (STUDY / "conventions.json").is_file(), "code_frozen": bool(PROTOCOL.get("code_frozen_at")),
            "protocol_frozen": bool(PROTOCOL.get("frozen_at")),
            "reference_policy_final": str(PROTOCOL.get("reference_policy", {}).get("_status", "")).startswith("FINAL"),
            "references_complete": refs is not None, "readings_recorded": readings, "b2_predictions": bool(b2_rows()),
            "blocked": [x for x, ok in (("conventions (author policy)", (STUDY / "conventions.json").is_file()), ("protocol freeze", bool(PROTOCOL.get("frozen_at"))),
                                        ("references (author sheets + policy)", refs is not None), ("B2 inference", bool(b2_rows()))) if not ok]}


def freeze_code() -> dict:
    """Freeze the implementation: code digests and time into protocol.json (once). Possible before the author's policy."""
    path = STUDY / "protocol.json"
    protocol = json.loads(path.read_text())
    if protocol.get("code_frozen_at"):
        raise SystemExit("the implementation is already frozen")
    root = fe.fs_common.ROOT
    protocol["code_digests"] = {p: hashlib.sha256((root / p).read_bytes()).hexdigest()[:16] for p in CODE}
    protocol["code_frozen_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    path.write_text(json.dumps(protocol, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"code_frozen_at": protocol["code_frozen_at"], "digests": protocol["code_digests"]}


def freeze() -> dict:
    """Freeze the protocol (once): only with the implementation frozen and the author's conventions and reference policy
    FINAL. Inference (infer.py, fe.py) refuses before this."""
    path = STUDY / "protocol.json"
    protocol = json.loads(path.read_text())
    if protocol.get("frozen_at"):
        raise SystemExit("protocol.json is already frozen")
    missing = [x for x, ok in (("code freeze", bool(protocol.get("code_frozen_at"))), ("conventions FINAL", (STUDY / "conventions.json").is_file()),
                               ("reference_policy FINAL", str(protocol.get("reference_policy", {}).get("_status", "")).startswith("FINAL"))) if not ok]
    if missing:
        raise SystemExit(f"BLOCKED: {missing}")
    check_digests()
    protocol["frozen_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    path.write_text(json.dumps(protocol, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"frozen_at": protocol["frozen_at"]}


def check_digests() -> None:
    root = fe.fs_common.ROOT
    drift = [p for p, d in PROTOCOL.get("code_digests", {}).items() if hashlib.sha256((root / p).read_bytes()).hexdigest()[:16] != d]
    if drift:
        raise SystemExit(f"the frozen implementation changed: {drift}")


def run_all() -> dict:
    blocked = status()["blocked"]
    if blocked:
        (STUDY / "summary").mkdir(parents=True, exist_ok=True)
        (STUDY / "summary" / "status.json").write_text(json.dumps({"status": "BLOCKED", "missing": blocked}, indent=1) + "\n")
        raise SystemExit(f"BLOCKED: {blocked}")
    check_digests()
    refs, b2 = references(), b2_rows()
    factory = systems()
    try:
        runs = [simulate(c, s, case_id, b2, refs[case_id], factory) for case_id in fe.CASES for c in PROTOCOL["conditions"]["order"] for s in SEEDS]
    finally:
        flush_live_kg()
    write_jsonl(STUDY / "raw" / "steps.jsonl", [st for r in runs for st in r.steps])
    summary = score(runs, refs)
    (STUDY / "summary" / "experiment.json").write_text(json.dumps({"run_at": datetime.now(UTC).isoformat(), "references": reference_kind(),
                                                                   "conditions": summary}, indent=1) + "\n")
    return summary


def flush_live_kg() -> dict[str, int]:
    """Amendment A-4: keep every Wikidata answer this process read beyond the pinned snapshots (merged with earlier runs')."""
    import api_system  # noqa: PLC0415

    kept = {}
    for view, (_, live) in api_system._KG.items():
        snap = live.snapshot()
        if not (snap["selects"] or snap["searches"] or snap["facts"]):
            continue
        path = LIVE_KG / f"{view}.json"
        old = json.loads(path.read_text()) if path.is_file() else {}
        merged = {"source": "Wikidata, read live by experiment.py runs (amendment A-4)",
                  "selects": {**old.get("selects", {}), **snap["selects"]}, "searches": {**old.get("searches", {}), **snap["searches"]},
                  "facts": {**old.get("facts", {}), **snap["facts"]},
                  "fetched": {e: sorted(set(old.get("fetched", {}).get(e, [])) | set(snap["fetched"].get(e, [])))
                              for e in set(old.get("fetched", {})) | set(snap["fetched"])}}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(merged, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        kept[view] = len(merged["facts"])
    return kept


def control() -> dict:
    """Unchanged-reading re-inference: recompile each case with the frozen reading and a salted dependency key, so every
    contextual question is asked again (recorded under recordings/control-<k>/); outcome changes against B2 measure the
    variability that a refinement's re-read or re-selection could carry."""
    check_digests()
    b2, out = b2_rows(), {}
    for k in range(1, PROTOCOL["re_inference_control"]["replicates"] + 1):
        os.environ["REFERENCE_CONTEXTUAL_SALT"] = f"final-eval-control-{k}"
        import api_system  # noqa: PLC0415

        from app.core.config import get_settings  # noqa: PLC0415

        get_settings.cache_clear()
        api_system.API_DIR = RECORDINGS / f"control-{k}"
        os.environ["REFERENCE_CONTEXTUAL_REPLAY"] = str(api_system.API_DIR)
        get_settings.cache_clear()
        system = api_system.ApiSystem.factory()()
        for case_id in fe.CASES:
            compiled = system._case(case_id)["compiled"]
            changed = [a["occurrence_id"] for a in compiled["assessments"] if not same(api_system.resulting(a), b2[a["occurrence_id"]]["resulting"])]
            out.setdefault(case_id, []).append({"replicate": k, "occurrences": len(compiled["assessments"]), "outcome_changed": len(changed),
                                                "changed": changed, "by_cause": dict(Counter(_b2_cause(b2[o], a) for a in compiled["assessments"]
                                                                                              if (o := a["occurrence_id"]) in changed))})
    os.environ.pop("REFERENCE_CONTEXTUAL_SALT", None)
    (STUDY / "summary" / "control.json").write_text(json.dumps(out, indent=1) + "\n")
    return {c: [r["outcome_changed"] for r in rs] for c, rs in out.items()}


def _b2_cause(row: dict, after: dict) -> str:
    ctx = row.get("contextual") or {}
    return cause({"contextual": ctx}, after)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "status":
        print(json.dumps(status(), indent=1))
    elif command == "freeze-code":
        print(json.dumps(freeze_code(), indent=1))
    elif command == "freeze":
        print(json.dumps(freeze(), indent=1))
    elif command == "run":
        print(json.dumps(run_all(), indent=1)[:4000])
    elif command == "control":
        print(json.dumps(control(), indent=1))
    else:
        raise SystemExit(__doc__)
    assert "app.evaluation.reference_gold" not in sys.modules, "benchmark gold was imported"
