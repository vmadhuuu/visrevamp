# Task: run the GRASP header pilot on vialab-gpu2

You are running a controlled experiment on a shared lab GPU server. Work step by step, verify
each gate before moving on, and stop and ask me whenever a gate fails or a step would need a
change this prompt does not allow. Keep a running log in `NOTES.md` in the work directory: every
command that changed state, every deviation, and every version number.

## What this experiment is

GRASP (github.com/ad-freiburg/grasp) is an LLM agent that links table cells to Wikidata entities.
Its authors ran it on the SemTab 2025 MammoTab benchmark with the model
`Qwen/Qwen3-Next-80B-A3B-Instruct` and gave it every column header as the word `unknown`. We want
to know how much real column headers change its answers.

The bundle contains 280 GRASP input records in three conditions:

| Condition | Input file | Runs |
|---|---|---|
| `baseline_rerun` (B) | `inputs/pilot_baseline_rerun.jsonl`, the published inputs, byte-identical | once |
| `headers` (H) | `inputs/pilot_headers.jsonl`, the same records with only `table.header` changed to verified real headers | once |
| `baseline_rerun_2` (B2) | `inputs/pilot_baseline_rerun.jsonl` again | once, to measure run-to-run noise (GRASP samples at temperature 0.4) |

Scoring happens on my laptop. **This server never sees answer labels, and you must not try to
obtain or infer them.**

## Hard rules

- Do not edit the input files, `config/published_config.json`, or any GRASP source code.
- Use GRASP commit `b5695c8` and the model `Qwen/Qwen3-Next-80B-A3B-Instruct` (BF16).
  - The only allowed fallbacks are in step 2. Any fallback must apply to **all three**
    conditions and be logged in `NOTES.md`.
- Never pass `--shuffle`, `--overwrite`, or `--skip` to GRASP. Run every condition through
  `run_lab.py`.
- B and H must use the same vLLM server, the same flags, and the same KG setup.
- This is a shared server.
  - Before starting vLLM, check `nvidia-smi` and tell me if any GPU is in use.
  - Put large files in `/data0/revamp` (the project's shared folder), never in your home
    directory. Home is on the shared system disk, which has only about 124 GB free.
  - Others in the lab may use `/data0/revamp` too. Create only `grasp-headers/` inside it, and
    don't touch anything else there.
  - Use `tmux` for long-running processes.

## Machine

`vialab-gpu2`:

- 4× RTX 6000 Ada, 48 GB each, connected over PCIe (no NVLink);
- 2× EPYC 7763 CPUs, 1 TB RAM;
- `/data0` is a 15 TB NVMe scratch disk;
- conda is installed, and the system CUDA is 12.9.

Work in `/data0/revamp/grasp-headers` (call it `$W`).

First run `ls -ld /data0/revamp && touch /data0/revamp/.write_test && rm /data0/revamp/.write_test`.
If that fails, tell me: I may need to log out and back in for the folder's group access to apply. The bundle extracts to
`$W/grasp_lab_bundle/`. Run every command from that directory unless a step says otherwise.

## Steps

### 0. Unpack and verify
1. Copy `grasp_lab_bundle.tar.gz` to `$W` and extract it.
2. `cd grasp_lab_bundle && sha256sum -c SHA256SUMS`. All checks must pass.
3. `mkdir -p runs`.

Bundle layout:

- `inputs/`: the three pilot inputs and the prompt check;
- `config/published_config.json`: the authors' run configuration, unchanged;
- `reference/`: one published trace;
- `tools/`: `run_lab.py` and `kg_proxy.py`, standard library only.

### 1. Two conda environments
GRASP and vLLM have conflicting dependencies, so give each its own environment:

```bash
conda create -y -p $W/envs/vllm python=3.12 && conda activate $W/envs/vllm && pip install vllm
conda create -y -p $W/envs/grasp python=3.12
```

vLLM ships its own CUDA runtime, so the system CUDA version does not matter. vLLM must be
≥ 0.10.2, the first version that supports Qwen3-Next. Record `vllm --version` in `NOTES.md`.

### 2. Serve the model (in tmux session `vllm`)
```bash
export HF_HOME=$W/hf
vllm serve Qwen/Qwen3-Next-80B-A3B-Instruct --tensor-parallel-size 4 \
  --enable-auto-tool-choice --tool-call-parser hermes \
  --max-model-len 131072 --gpu-memory-utilization 0.92 --port 8336
```

Port 8336 is the port in the published config. The weights are about 160 GB.

**Gate.** All of the following must hold:

- `curl localhost:8336/v1/models` lists the model;
- a chat completion that offers one tool returns a structured `tool_calls` field, not tool-call
  text inside `content`.

**If it runs out of memory**, apply these fallbacks in order and log each one:

1. `--max-model-len 65536`;
2. Qwen's FP8 checkpoint (`Qwen/Qwen3-Next-80B-A3B-Instruct-FP8`). First confirm it exists on
   Hugging Face. These GPUs support FP8.

**If `hermes` does not produce structured tool calls**, read the model card's recommended vLLM
command. Ask me before switching the parser.

### 3. Install GRASP (env `$W/envs/grasp`)
```bash
git clone https://github.com/ad-freiburg/grasp.git $W/grasp
conda activate $W/envs/grasp && cd $W/grasp && git checkout b5695c8 && pip install -e .
```

Record `git rev-parse HEAD`.

### 4. Knowledge-graph index
1. Download `https://ad-publications.cs.uni-freiburg.de/grasp/kg-index/wikidata.tar.gz`
   (5.0 GB) into `$W/index-download/`.
2. Record its `sha256sum`.
3. List the archive before extracting it.
4. Extract it so that its contents (`entities/`, `properties/`, and any other files) end up in
   `$W/index/wikidata-semtab2025-multilingual/`. The directory must have that exact name: GRASP
   finds the index by the KG name in the config, and the name also appears in the prompt.
5. `export GRASP_INDEX_DIR=$W/index`.

This index is GRASP's public 2026 Wikidata index. The published run used a private SemTab 2025
snapshot. That is an accepted, documented deviation: both conditions share it.

### 5. SPARQL endpoint proxy (in tmux session `kg`)
`python tools/kg_proxy.py` serves `http://localhost:7002`, which is the endpoint in the published
config, and forwards to `https://qlever.dev/api/wikidata`.

**Gate:**

```bash
curl -s -X POST -H 'Accept: application/sparql-results+json' --data-urlencode \
  'query=PREFIX wd: <http://www.wikidata.org/entity/> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> SELECT ?l WHERE { wd:Q42 rdfs:label ?l } LIMIT 1' \
  http://localhost:7002
```

This must return SPARQL JSON results containing a label.

### 6. Prompt identity check
Every shell that runs GRASP, including each tmux session in step 8, needs
`conda activate $W/envs/grasp && export GRASP_INDEX_DIR=$W/index`.

GRASP builds its system prompt from the config, the index and `prefixes.json`.
`reference/published_trace_record_7654.json` is a real trace from the published run, and
`inputs/prompt_check.jsonl` is that record's input.

1. Run:
   ```bash
   cp config/published_config.json runs/config.json
   grasp file runs/config.json --task cea --input-file inputs/prompt_check.jsonl \
     --output-file runs/prompt_check.jsonl
   ```
2. Compare the `system` message and the first `user` message with the reference.

**Gate:** the user message must be identical. The system message must be identical except for
known, explained differences.

- If only the "SPARQL prefixes" list differs, write
  `$W/index/wikidata-semtab2025-multilingual/prefixes.json` so that it reproduces the reference
  list exactly (GRASP reads that file if it exists), then re-check.
- Show me any other difference before continuing.

The assistant turns will differ because sampling is random; that is expected.

### 7. Smoke test
```bash
python tools/run_lab.py --condition smoke --input inputs/pilot_baseline_rerun.jsonl \
  --config runs/config.json --runs runs --take 10
```

Report the following:

- seconds per record;
- the number of records with `aborted_by_guard` or with an error;
- whether the traces contain `annotate` tool calls (structured, not as text);
- peak GPU memory.

Then **stop and wait for my go-ahead.**

### 8. Full runs (after my go-ahead)
Run B and H **at the same time** in two tmux sessions, so they see the same server conditions.
Start B2 after both have finished.

```bash
python tools/run_lab.py --condition baseline_rerun   --input inputs/pilot_baseline_rerun.jsonl --config runs/config.json --runs runs
python tools/run_lab.py --condition headers          --input inputs/pilot_headers.jsonl        --config runs/config.json --runs runs
python tools/run_lab.py --condition baseline_rerun_2 --input inputs/pilot_baseline_rerun.jsonl --config runs/config.json --runs runs
```

How `run_lab.py` behaves:

- It resumes after crashes.
- It aborts any single record that makes no progress for 45 minutes and marks it
  `aborted_by_guard`. A published record once looped for 1,024 steps.
- It runs two retry passes with GRASP's `--retry-failed`. GRASP re-runs records that ended in an
  error, and records whose tool results show an endpoint failure. `kg_proxy.py` turns outages that
  outlast its 25 s budget into a 502 so GRASP can recognise them.

Do not hand-edit the output files.

### 9. Package results
Create `results.tar.gz` containing:

- `runs/*.jsonl`, `runs/*.summary.json`, `runs/*.config.json` and `runs/*.log`;
- `NOTES.md`;
- a `versions.txt` with: the vLLM version, the GRASP commit, the model ID and revision (from
  `$HF_HOME`), the index archive's sha256, `nvidia-smi` output, and start and end times.

Tell me the path, and then **stop**.

## What to report back to me

1. Each gate's result.
2. Every deviation from this prompt.
3. Per condition:
   - records completed, aborted and errored;
   - total prompt tokens;
   - wall-clock time.
4. Anything that looked wrong in the traces: unparsed tool calls, empty outputs, or repeated
   endpoint failures.
