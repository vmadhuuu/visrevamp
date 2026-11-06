"""A no-human baseline for RQ1/RQ3: the draft, then automatic exceptions for every group the
verification pool asks about where the AI's own current links are coherent (>= 80% one link) and
differ from the draft's target. Zero questions; label-blind (uses only the AI's links)."""

import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from app.reference_planner.experimental.verification import (
    verification_questions,
)
from simulate import (
    MIN_GOLD,
    amend,
    decide,
    initial_draft,
    load_populations,
    outcome_of,
    score,
)

out = {}
for draft_kind in ("gold_intent", "ai_majority"):
    totals = Counter()
    for p in load_populations():
        if len(p.gold) < MIN_GOLD:
            continue
        start = initial_draft(p, draft_kind)
        if not start:
            continue
        draft, anchor = start
        target = draft.label.key()
        for q in verification_questions(p.case, [], draft, anchor, limit=1000)["questions"]:
            if q["kind"] != "exception":
                continue
            links = Counter(p.case.current(o).key() for o in p.case.occurrences if o.id in set(q["affected"]))
            top, n = links.most_common(1)[0]
            if n / len(q["affected"]) >= 0.8 and top != target:
                answer = next(a for a in q["answers"] if a["amendment"])
                draft = amend(p, draft, anchor, answer["amendment"])
        s = score(p, outcome_of(p, decide(draft, [])))
        totals[f"{p.medium}|net"] += s["net"]
        totals[f"{p.medium}|repairs"] += s["repairs"]
        totals[f"{p.medium}|damage"] += s["damage"]
    out[draft_kind] = dict(totals)
print(json.dumps(out, indent=1))
(HERE / "outputs" / "automation.json").write_text(json.dumps(out, indent=1))
