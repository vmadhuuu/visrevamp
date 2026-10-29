# Baseline 1: full-context entity linking (AI only)

This is an **initial-linking baseline**, not a corpus-repair result. The agent links each sampled
occurrence independently and never sees the existing link.

## Setup

- **Model.** `gpt-6-astra` (OpenAI Responses API; `resolved_model` logged per call), reasoning
  effort medium. Prompt: [prompts/link_v1.txt](prompts/link_v1.txt), frozen. Dev was used only to
  calibrate the harness, not to tune prompts.
- **Tools.** `search_wikidata` (label and full-text search) and `inspect_entity` (key
  properties), live Wikidata, at most 8 tool calls. The agent must `link`, `nil` or `defer`. A
  linked QID must have been returned by a tool, otherwise the answer is invalid and scored wrong.
- **Context.**
  - Tables: the row (with real or recovered headers where available, else the anonymized ones,
    flagged), 2 neighbouring rows each side, 12 other values in the column, and the source title
    when recovered.
  - Text: headline, desk topic, the marked sentence, previous and next sentences, a 3,000-char
    document excerpt, and the other mention surfaces in the document.
- **Sample.** 40 random held-out occurrences per dataset, uniform with at most 3 per container
  (family-grouped split). For AIDA, 16 of the 40 are label-blind replacements: the original draws
  fell in documents the REL server never returned (HTTP 502 on 2026-10-26). One run per item.
- **Scoring.** Correct iff the QID is in the gold answer set after resolving Wikidata redirects on
  both sides; NIL is correct iff gold allows NIL. Deferrals count as wrong in accuracy and
  are excluded from precision.

## Results (held-out, n = 40 per dataset)

| | 2T | BioDivTab | AIDA |
|---|---|---|---|
| Accuracy (defer = wrong) | **0.975** | **0.550** | **0.675** |
| Answered / precision on answered | 39 / 1.000 | 38 / 0.579 | 39 / 0.692 |
| SemTab-style F1 | 0.987 | 0.564 | 0.684 |
| Gold-linked: n / accuracy | 39 / 1.000 | 40 / 0.550 | 32 / 0.781 |
| Gold-NIL: n / accuracy | 1 / 0.0 (deferred) | 0 / — | 8 / 0.250 |
| Gold QID retrieved by a tool (linked items) | 1.000 | 0.700 | 0.938 |
| Error categories | defer 1 | NIL-for-linked 7, wrong entity 9, defer 2 | linked-for-NIL 5, wrong entity 7, defer 1 |
| Initial linker on the same items | 0.550 (lookup) | 0.475 (lookup) | **0.725 (REL)** |
| Replace initial link by agent (B2a) | +18 fixed, 0 broken | +4 / −1 | **+3 / −4 (net −1)** |
| "High" confidence: right / wrong | 39 / 1 | 22 / 18 | 27 / 11 |
| Cost: total / per item | $1.20 / $0.030 | $1.52 / $0.038 | $1.49 / $0.037 |
| Tool calls per item; latency | 1.55; 7.5 s | 1.35; 7.3 s | 1.57; 8.1 s |
| Tokens in / out | 127k / 5k | 196k / 6k | 210k / 5k |

Small samples: a 95% interval on 40 items is roughly ±15 points near 0.6.

## What the errors are

All 32 errors were adjudicated by hand ([outputs/eval/adjudication.csv](outputs/eval/adjudication.csv)).
These are single-annotator, unblinded judgments by the experimenter, not gold.

- **2T (1 error).** The agent deferred on "Feo grig", a corrupted bank name whose gold is NIL. It
  correctly linked all 24 sampled cells whose headers were anonymized, using the row alone. **The
  anonymized-header concern does not explain AI weakness on 2T: there is no weakness to explain.**
- **BioDivTab (18).**
  - 11 are *unstated annotation conventions*. The gold links the head concept of compound cells
    ("Neutered Male Dog" → *dog*), splits "1999/July" into {July, 1999}, and uses the river where
    the column is a hydrologic-unit name (the agent picks the drainage basin).
  - 5 look like **gold errors**: "Isoleucine" → *L-methionine*, "Threonine" → *L-asparagine*,
    "Intact Female" → *male*, and the "BUSINESS" aviation category → *Business Air*.
  - 2 are KG synonym/specificity drift.
  - We judged every one of the 18 a defensible reading under some explicit policy.
- **AIDA (13).**
  - 5 are KB-time NIL drift or gold omissions, where the agent found a real, matching item:
    *Ian Lang*, *EU*, *Connecticut*, *Ülkerspor*, *Gong Zhichao* (a misspelt badminton player).
  - 5 are conventions: metonymy (*Downing Street* → *10 Downing Street*; *Kinshasa* meaning the
    government), granularity (*Carlsberg* beer vs company), country vs national team in line-ups,
    and historical *Zaire* vs *DR Congo*.
  - 1 is questionable gold (*Internet* → *World Wide Web*), and 1 was deferred correctly
    (*Simec*).
  - **1 is a genuine disambiguation error**: *Dan Crowley* in a rugby line-up, where the agent
    kept REL's wrong namesake.

## Interpretation

- With authentic context and tools, the agent rarely makes **reasoning** errors. 1 of 32 errors
  is clearly the agent's fault.
- What remains is disagreement with **benchmark-specific conventions and NIL definitions** that
  appear nowhere in the source. This repeats the earlier MammoTab pilot's finding (NIL cells
  with real Wikidata items; granularity breaks).
- On AIDA, a published contextual linker (REL, trained on AIDA's own conventions) is *more
  accurate against AIDA gold* than the frontier agent. Relinking everything with the agent would
  be net-harmful (−1).
- Self-reported confidence doesn't separate right from wrong on BioDivTab (22/18) or AIDA (27/11).
