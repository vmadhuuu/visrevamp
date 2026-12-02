"""Appendix B: the exact prompts, rendered as LaTeX boxes.

    python make_prompt_appendix.py snapshot   # once: copy the prompt constants out of the FROZEN sources into prompts/
    python make_prompt_appendix.py render     # write appendix_prompts.tex (+ appendix_prompts_preamble.tex)

`snapshot` reads each module the evaluation ran with, refuses it unless its sha256 prefix equals the digest frozen in
protocol.json, and writes every system prompt verbatim to prompts/<name>.txt with a manifest. `render` only reads
prompts/ and llm-judge/prompts/, so the appendix cannot drift from the code that produced the results.

Rendering changes layout only: hard line wraps from the source code are re-flowed into logical lines (numbered), long
lines wrap with a hanging indent, and colour marks emphasis. Every character of every prompt is printed. The judge
prompts are shown with three local paths replaced by placeholders (listed in the appendix text).
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROMPTS = HERE / "prompts"
JUDGE = HERE / "llm-judge" / "prompts"
PAPER = HERE / "paper"  # copy paper/figs/* into the paper's figs/ folder
OUT = PAPER / "appendix_prompts.tex"
FIGS = PAPER / "figs"

# Frozen sources. contextual.py and refinement.py changed after the run (outside the prompt strings), so the copies
# whose digests match protocol.json are used. intent.py and compiler.py are unchanged in the working tree.
SOURCES = {
    "intent": ROOT / "backend/app/reference_planner/intent.py",
    "compiler": ROOT / "backend/app/reference_planner/compiler.py",
    "contextual": ROOT / "evaluation/eurovis/final-corrections/before_code/backend/reference_planner/contextual.py",
    "refinement": PROMPTS / "frozen_sources" / "refinement.py",
}
CONSTANTS = [  # (file name, module, constant, prompt version as recorded)
    ("intent", "intent", "INTENT_SYSTEM", "intent-map-v3"),
    ("fidelity", "intent", "FIDELITY_SYSTEM", "intent-fidelity-v1"),
    ("p1_system", "compiler", "SYSTEM", "convention-compiler-v6"),
    ("p1_intent", "compiler", "INTENT", "intent-v2"),
    ("p1_examples", "compiler", "EXAMPLES", "convention-compiler-v6"),
    ("p1_revision", "compiler", "REVISION", "convention-compiler-v6"),
    ("p2a_assess", "contextual", "ASSESS_SYSTEM", "contextual-assess-v2"),
    ("p2b_select", "contextual", "SELECT_SYSTEM", "contextual-select-v2"),
    ("p2_check", "contextual", "CHECK_SYSTEM", "contextual-requirement-v1"),
    ("p3_refine", "refinement", "REFINE_SYSTEM", "counterexample-refinement-v1"),
]

# The compiler's automatic retry messages (compiler.py: _attempt, _feedback, _intent_feedback, _relation_feedback).
# «...» marks a value filled in at run time. `snapshot` checks that every fixed fragment is in the frozen source.
FEEDBACK = [
    ("Schema validation failed",
     ("Your interpretation was rejected by the validator: «field: error; ...». Return a corrected, complete "
     "interpretation.")),
    ("Clause not verbatim",
     ("These clauses are not verbatim in the convention: «element»: “«clause»”; .... Quote the convention exactly, or "
     "move the element to assumptions with an empty clause.")),
    ("Field not in population",
     "These predicates read fields this population does not have: «predicate; ...»."),
    ("Intent usages left out",
     ("Your conditions leave out «n» of the «m» occurrences the reviewer's intent covers (e.g. «up to three "
     "examples»). Widen applies_when / outside_scope so every usage in reviewer_intent is in scope.")),
    ("Usages need different targets",
     ("The usages in reviewer_intent need different targets, so the target must be CONTEXTUAL (target.contextual = "
     "true, no named entity or constraints; state what the target is under semantic_requirements only if the intent "
     "does not).")),
    ("Relation not in Wikidata",
     ("These target relations do not hold, or do not single out one entity, in Wikidata: «element»: «detail»; .... "
     "Use a property that actually links entities of the target type to the value (the alternatives listed come from "
     "Wikidata itself). If none of them expresses the convention, keep your constraint and add an assumption that says "
     "the relation is unsupported; never invent a property.")),
]

JUDGE_PATHS = [  # local paths in the judge prompts -> placeholders
    (re.compile(r"/private/tmp/[^\s]*?/scratchpad/llm_judge/out/(batch_\d_R\d\.json)"), r"«output dir»/\1"),
    (re.compile(r"/private/tmp/[^\s]*?/scratchpad/llm_judge/"), "«batch dir»/"),
    (re.compile(r"/Users/[^\s)]*?/visrevamp"), "«repository»"),
]


# --------------------------------------------------------------------------- snapshot

def _protocol_digests() -> dict[str, str]:
    proto = json.loads((HERE / "protocol.json").read_text())
    found: dict[str, str] = {}

    def walk(d):
        if isinstance(d, dict):
            for k, v in d.items():
                if isinstance(v, str) and k.endswith(".py"):
                    found[k] = v
                else:
                    walk(v)
    walk(proto)
    return found


def snapshot() -> None:
    digests = _protocol_digests()
    texts: dict[str, str] = {}
    manifest = {"note": "System prompts copied verbatim from the frozen sources of the final-study run.", "prompts": []}
    for mod, path in SOURCES.items():
        data = path.read_bytes()
        want = digests[f"backend/app/reference_planner/{mod}.py"]
        got = hashlib.sha256(data).hexdigest()[:16]
        if got != want:
            sys.exit(f"{path}: sha256 {got} != frozen {want}; refusing to snapshot a different version")
        texts[mod] = data.decode()
    PROMPTS.mkdir(exist_ok=True)
    for name, mod, const, version in CONSTANTS:
        value = next(n.value.value for n in ast.parse(texts[mod]).body
                     if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", None) == const)
        (PROMPTS / f"{name}.txt").write_text(value)
        manifest["prompts"].append({"file": f"{name}.txt", "source": f"reference_planner/{mod}.py", "constant": const,
                                    "prompt_version": version, "source_sha256_16": digests[f"backend/app/reference_planner/{mod}.py"]})
    # Adjacent string literals are merged by the parser, so compare with the source's literals, not its raw text.
    literals = [n.value for n in ast.walk(ast.parse(texts["compiler"])) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    for _, template in FEEDBACK:
        for fragment in re.split(r"«[^»]*»|\.\.\.|\. |\(e\.g\. ", template):  # literals may be split at sentences
            fragment = fragment.strip(" ;.“”()")
            if len(fragment) > 2 and not any(fragment in lit for lit in literals):
                sys.exit(f"feedback fragment not in frozen compiler.py: {fragment!r}")
    (PROMPTS / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"snapshot: {len(CONSTANTS)} prompts, {len(FEEDBACK)} feedback templates verified -> {PROMPTS}")


# --------------------------------------------------------------------------- rendering

ACRONYMS = {"QID", "QIDS", "ISO", "JSON", "LLM", "NIL", "OLS", "API", "URL"}
TOKEN = re.compile(
    r"(?P<ph>«[^»]*»)"                       # run-time placeholder
    r"|(?P<code>`[^`]+`)"                    # `field`
    r"|(?P<snake>\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b)"   # snake_case identifier
    r"|(?P<caps>\b[A-Z][A-Z\-]{2,}\b)"       # EMPHASIS
)
BULLET = re.compile(r"^(\s*)([-*•]|\(\d+\)|\d+[.)])\s+")


def esc(s: str) -> str:
    out = []
    for ch in s:
        out.append({
            "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%",
            "_": r"\_\allowbreak{}", "^": r"\^{}", "~": r"\textasciitilde{}", '"': r"\textquotedbl{}",
            "'": r"\textquotesingle{}", "`": r"\textasciigrave{}", "<": r"\textless{}", ">": r"\textgreater{}",
            "|": r"\textbar{}\allowbreak{}", "/": r"/\allowbreak{}", ",": r",\allowbreak{}", "→": r"\ensuremath{\rightarrow}",
            "…": r"\ldots{}", "“": r"\textquotedblleft{}", "”": r"\textquotedblright{}", "-": r"-{}",
        }.get(ch, ch))
    return "".join(out)


def highlight(s: str) -> str:
    out, pos = [], 0
    for m in TOKEN.finditer(s):
        out.append(esc(s[pos:m.start()]))
        tok = m.group(0)
        if m.group("ph"):
            out.append(r"\promptph{" + esc(tok[1:-1]) + "}")
        elif m.group("code") or m.group("snake"):
            out.append(r"\promptkey{" + esc(tok) + "}")
        elif tok.replace("-", "") in ACRONYMS:
            out.append(esc(tok))
        else:
            out.append(r"\promptemph{" + esc(tok) + "}")
        pos = m.end()
    out.append(esc(s[pos:]))
    return "".join(out)


def logical_lines(text: str) -> list[str]:
    """Re-flow source-code hard wraps: a line continues the previous one when that line was wrapped (long) and this
    one starts no bullet or new sentence. Blank lines are kept."""
    lines: list[str] = []
    for raw in text.strip("\n").split("\n"):
        prev = lines[-1] if lines else ""
        cont = (prev.strip() and raw.strip() and len(prev.split("\n")[-1]) >= 88 and not BULLET.match(raw)
                and not (prev.rstrip().endswith((".", ":")) and raw.strip()[:1].isupper()))
        if cont:
            lines[-1] = prev + "\n" + raw
        else:
            lines.append(raw)
    return [" ".join(part.strip() if i else part.rstrip() for i, part in enumerate(line.split("\n"))) for line in lines]


LIST_OPTS = "[leftmargin=1.4em,itemsep=0.5pt,topsep=1.5pt,parsep=0pt]"


def is_heading(line: str) -> bool:
    b = line.strip()
    return bool(re.fullmatch(r"[A-Z][A-Z ]+", b)) or (b.endswith(":") and len(b) <= 60 and not BULLET.match(line))


def box_body(text: str, color: str) -> str:
    """Prompt text -> tcolorbox body: headings, (nested) lists for "- " lines, paragraphs otherwise."""
    out: list[str] = []
    depth = 0

    def close_to(d: int) -> None:
        nonlocal depth
        while depth > d:
            out.append(r"\end{itemize}")
            depth -= 1

    for line in logical_lines(text):
        if not line.strip():
            close_to(0)
            out.append(r"\smallskip")
            continue
        lead = len(line) - len(line.lstrip(" "))
        m = BULLET.match(line)
        if m:
            level = min(1 + lead // 2, depth + 1)
            close_to(level)
            while depth < level:
                out.append(r"\begin{itemize}" + LIST_OPTS)
                depth += 1
            body = line[m.end():]
            fm = re.match(r"^([a-z][a-z_]*)(:\s)", body)  # "- name: ..." field label
            out.append(r"\item " + (r"\promptfield{" + esc(fm.group(1)) + "}" + esc(fm.group(2)) + highlight(body[fm.end():])
                                    if fm else highlight(body)))
        elif is_heading(line):
            close_to(0)
            out.append(r"\promptheading{" + color + "}{" + esc(line.strip()) + "}")
        elif lead and depth:  # an indented continuation inside the current item
            out.append(r"\par\hspace*{" + f"{lead / 2:g}" + "em}" + highlight(line.strip()))
        else:
            close_to(0)
            out.append(highlight(line.strip()) + r"\par")
    close_to(0)
    return "\n".join(out)


def judge_text(batch: int) -> str:
    t = (JUDGE / f"judge_batch_{batch}.txt").read_text()
    for rx, rep in JUDGE_PATHS:
        t = rx.sub(rep, t)
    if re.search(r"/Users/|/private/tmp/", t):
        sys.exit(f"judge batch {batch}: an unreplaced local path remains")
    return t


STYLE_TEX = r"""% Prompt boxes for Appendix B. Generated by make_prompt_appendix.py; edit the generator, not this file.
% Needs in the preamble: \usepackage[most]{tcolorbox}, \usepackage{xcolor}, \usepackage{enumitem}.
\definecolor{promptblue}{HTML}{315C9B}
\definecolor{promptpurple}{HTML}{6950A1}
\definecolor{promptteal}{HTML}{137C78}
\definecolor{promptorange}{HTML}{B86414}
\definecolor{promptred}{HTML}{A53A43}
\definecolor{promptgray}{HTML}{5F6872}
\newcommand{\promptheading}[2]{\par\smallskip\noindent\colorbox{#1!16}{\textcolor{#1}{\bfseries\strut #2}}\par\smallskip}
\newcommand{\promptemph}[1]{\textcolor{promptorange}{\bfseries #1}}
\newcommand{\promptkey}[1]{\textcolor{promptteal}{#1}}
\newcommand{\promptfield}[1]{\textcolor{promptteal}{\bfseries #1}}
\newcommand{\promptph}[1]{\textcolor{promptred}{\ensuremath{\langle}\textit{#1}\ensuremath{\rangle}}}
% \begin{promptbox}[colour]{title}
\newtcolorbox{promptbox}[2][promptblue]{enhanced, breakable, colback=#1!5, colframe=#1, colbacktitle=#1!14,
  coltitle=black, title={\textbf{#2}}, fonttitle=\small, boxrule=0.8pt, arc=1.5mm, left=2.5mm, right=2.5mm,
  top=2mm, bottom=2mm, before skip=6pt, after skip=8pt, fontupper=\footnotesize\ttfamily\raggedright}
"""


def render() -> None:
    man = json.loads((PROMPTS / "manifest.json").read_text())
    ver = {p["file"][:-4]: p["prompt_version"] for p in man["prompts"]}
    P = lambda name: (PROMPTS / f"{name}.txt").read_text()
    v = lambda name: r"\texttt{" + esc(ver[name]) + "}"
    FIGS.mkdir(parents=True, exist_ok=True)
    (FIGS / "prompt_style.tex").write_text(STYLE_TEX)

    def fig(name: str, title: str, text: str, color: str = "promptblue") -> str:
        (FIGS / f"prompt_{name}.tex").write_text(
            f"% {title}. Generated by make_prompt_appendix.py from the frozen prompt text; do not edit by hand.\n"
            f"\\begin{{promptbox}}[{color}]{{{title}}}\n{box_body(text, color)}\n\\end{{promptbox}}\n")
        return f"\\input{{figs/prompt_{name}}}\n"

    import difflib
    diffs = []
    for base, other, label in [(1, 2, "R1 batch 2 vs. batch 1"), (1, 3, "R1 batch 3 vs. batch 1"),
                               (1, 6, "Mewsli-9 (R3, batch 6) vs. R1 batch 1"), (4, 5, "R2 batch 5 vs. batch 4")]:
        a, b = judge_text(base).splitlines(), judge_text(other).splitlines()
        changed = [ln for ln in difflib.unified_diff(a, b, lineterm="", n=0)
                   if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
        same_sheet = base != 1 or other != 6
        changed = [ln for ln in changed if not re.search(r"batch_\d_R\d\.json", ln)
                   and not (same_sheet and '"item": "' in ln)]
        diffs.append(f"{label}:")
        diffs += [("- removed: " if ln[0] == "-" else "- added: ") + ln[1:] for ln in changed] or ["- (file names only)"]
        diffs.append("")

    parts = [r"""% Appendix B. Generated by evaluation/eurovis/final-study/make_prompt_appendix.py render; do not edit by hand.
% Each prompt box is its own file in figs/ (prompt_*.tex); figs/prompt_style.tex defines the box style.
\input{figs/prompt_style}

\section{Prompts}
\label{app:prompts}

This appendix reproduces every prompt used in the evaluation. The pipeline prompts are copied from the frozen sources
of the evaluation runs, whose file digests are recorded in the study protocol. Only the layout differs from the
source: hard line wraps are re-flowed, lines starting with a dash are set as list items, and colour marks emphasis
(\promptemph{CAPITALS}), field names (\promptkey{field\_name}) and values filled in at run time (\promptph{value}).

\textbf{How the pipeline prompts are sent.} Each call sends one system message, the prompt shown, and one user message
containing a JSON request built from the case. The request is label-blind: it contains no benchmark label, reference
or plan. Structured output constrains every answer to a schema, named below each step. All calls use
\texttt{gpt-5.6-sol} with low reasoning effort (Appendix~\ref{app:models}).

""",
             r"\subsection{Intent Recovery (" + v("intent") + r")}" + "\n"
             "Input: the convention text and the population's occurrences (id and source context). "
             r"Output schema: \texttt{IntentAnswer}." + "\n\n" + fig("intent", "Intent recovery: system prompt", P("intent")),
             r"\subsection{Fidelity Check (" + v("fidelity") + r")}" + "\n"
             "Input: the convention text and the numbered statements of the recovered intent; no data. "
             r"Output schema: \texttt{FidelityBatch}." + "\n\n" + fig("fidelity", "Fidelity check: system prompt", P("fidelity")),
             r"\subsection{Convention Interpretation, P1 (" + v("p1_system") + r")}" + "\n"
             "Input: the convention text and a label-free profile of the population (medium, context fields and "
             r"values, a few contexts). Output schema: \texttt{InterpretationBody}. The system message is the base "
             r"prompt followed by addenda: the intent addendum (" + v("p1_intent") + ") whenever an intent map is "
             "given, as in every evaluation run; the examples addendum when the reviewer has marked example "
             "occurrences; and the revision addendum when a challenge is answered by re-interpretation. The automatic "
             "runs had no reviewer examples or revisions, so they used the base prompt and the intent addendum. "
             "If the answer fails validation or grounding, the compiler sends one retry with the feedback messages "
             r"of Sec.~\ref{app:prompts-feedback}." + "\n\n"
             + fig("p1_system", "P1: system prompt (base)", P("p1_system"))
             + fig("p1_intent", "P1: intent addendum", P("p1_intent"), "promptpurple")
             + fig("p1_examples", "P1: examples addendum (not used in the automatic runs)", P("p1_examples"), "promptgray")
             + fig("p1_revision", "P1: revision addendum (not used in the automatic runs)", P("p1_revision"), "promptgray"),
             r"\subsection{P1 Retry Feedback}" + "\n" + r"\label{app:prompts-feedback}" + "\n"
             "When an answer fails a check, the applicable messages below are joined into one user message and the "
             "model answers once more. A second invalid answer is reported, never repaired.\n\n"
             + fig("p1_feedback", "P1: automatic feedback messages", "\n\n".join(f"{t}:\n- {m}" for t, m in FEEDBACK),
                   "promptorange"),
             r"\subsection{Contextual Assessment, P2a (" + v("p2a_assess") + r")}" + "\n"
             "Input, batched: the convention, its structured reading (binding requirements and the agent "
             "interpretation, kept apart), and each in-scope occurrence's native context (text passage or table "
             r"row). Output schema: \texttt{ReadingBatch}." + "\n\n" + fig("p2a_assess", "P2a: system prompt", P("p2a_assess")),
             r"\subsection{Candidate Selection, P2b (" + v("p2b_select") + r")}" + "\n"
             "Input, batched: each occurrence's assessment and its finite candidate set, every candidate verified on "
             r"Wikidata with its label, description and checked statements. Output schema: \texttt{ChoiceBatch}."
             + "\n\n" + fig("p2b_select", "P2b: system prompt", P("p2b_select")),
             r"\subsection{Requirement Check (" + v("p2_check") + r")}" + "\n"
             "Re-checks a requirement added by a refinement on the occurrences that depend on it. "
             r"Output schema: \texttt{CheckBatch}. No evaluation run invoked it (Appendix~\ref{app:models})."
             + "\n\n" + fig("p2_check", "P2 check: system prompt (not invoked in the evaluation)", P("p2_check"), "promptgray"),
             r"\subsection{Interpretation Refinement, P3 (" + v("p3_refine") + r")}" + "\n"
             "Input: the current interpretation, the challenged occurrence with its source context, current link and "
             r"proposal, the reviewer's expected outcome and reason, and accepted examples. Output schema: "
             r"\texttt{RefinementProposal}. Used only in the post hoc variant of Sec.~\ref{sec:refinement-evaluation}."
             + "\n\n" + fig("p3_refine", "P3: system prompt", P("p3_refine")),
             r"""\subsection{LLM Judge}
\label{app:prompts-judge}

Each of the six judge agents (Claude Opus~5.5, \texttt{claude-opus-5-5}) received one task prompt, shown below. A
batch file held the items, and a Wikidata command-line helper was the only tool. Three local paths are replaced by
\promptph{batch dir}, \promptph{output dir} and \promptph{repository}. The three Reddit EL batches share the R1 prompt
and the two MammoTab batches share the R2 prompt, apart from their file names and first item id; the last box lists
every other difference. The judges' instructions condense reviewer rules originally written for human reviewers.

""" + fig("judge_r1", "LLM judge: Reddit EL (R1, batch 1)", judge_text(1), "promptteal")
             + fig("judge_r2", "LLM judge: MammoTab tables (R2, batch 4)", judge_text(4), "promptteal")
             + fig("judge_diffs", "LLM judge: differences in the other batches", "\n".join(diffs), "promptgray"),
             ]
    OUT.write_text("\n".join(parts))
    print("wrote", OUT, "and", len(list(FIGS.glob("prompt_*.tex"))), "files in", FIGS)


if __name__ == "__main__":
    {"snapshot": snapshot, "render": render}[sys.argv[1] if len(sys.argv) > 1 else "render"]()
