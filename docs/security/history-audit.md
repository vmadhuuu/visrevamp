# Repository history audit and sanitization plan

**Audit date:** 2026-10-30.
**Scope:** every blob reachable from every ref (one commit, `3f3f045`, on `main` and `reference-planner`) plus the staged index. That is 1,572 blobs.
**Method:** [`scripts/security/audit_history.py`](../../scripts/security/audit_history.py).
**Result list:** [`restricted-paths.tsv`](restricted-paths.tsv).

## How licensed text was detected

Every text blob was compared with the real mention contexts of the local corpora. The comparison
uses word 8-grams. It is not a keyword search.

- **AIDA** is Reuters RCV1 text. **CWEB** is ClueWeb12 web pages.
- **Ignored 8-grams:**
  - those that also occur in the open corpora (WNED-Wiki, S2abEL);
  - those with fewer than five alphabetic tokens (score tables, digit runs);
  - one Wikidata alias.
- **Threshold:** a file is flagged at 2 or more matching 8-grams.
- **Manual check:** I checked every file below 5 matches by hand. Three Wikidata-alias hits were
  false positives and are excluded.

Secrets were searched for with patterns for OpenAI, Anthropic, AWS, GitHub, Slack and HF tokens,
private keys, quoted `key/secret/password/token` assignments, and `*_KEY=` lines.

## Findings

| Class | Files | In pushed commit | Notes |
|---|---|---|---|
| Reuters / AIDA text | 167 | 164 | mostly `experiments/*/outputs`, `policy_repair_phase2/policies` (examples inside policies), `semantic_inconsistency_feasibility/packets`; 3 staged-only: the planner fixtures and `docs/reference-planner/walkthroughs.md` |
| ClueWeb page text | 4 | 4 | `annotation_repair_feasibility/outputs/adjudication/cweb*_queue_blinded.jsonl`, `outputs/llm/E_cweb.jsonl`, `qualitative_cases.jsonl` (also Reuters) |
| Reviewer answer keys | 9 | 9 | `annotation_repair_feasibility/outputs/adjudication/*_queue_key_DO_NOT_SHOW_REVIEWERS.jsonl` |
| Credentials | 0 | 0 | `.env.example` has an empty `OPENAI_API_KEY`; `backend/.env` is ignored and was never committed |
| Personal data | 1 | 1 | the author's email in a Wikidata `User-Agent` (`general_entity_link_repair/src/common.py`, intended). 21 files contain `/Users/madhu/...` paths |

**Repository state on 2026-10-30:**
- `github.com/vmadhuuu/visrevamp` returns 404 to anonymous requests, so it is private.
- `git ls-remote` with credentials lists only `3f3f045`.
- The home directory `~` is itself a git repository with a remote (`via-teaching/ecs273-26s`). Any restricted copy placed under `~` must be excluded there.

## Sanitization plan (nothing below has been run; each step needs approval)

### Step 1: Back up everything (non-destructive)

```bash
R=~/visrevamp-restricted                       # outside the project; excluded from the home repo
mkdir -p $R && echo "/visrevamp-restricted/" >> ~/.git/info/exclude
cd ~/Documents/Projects/visrevamp
git bundle create $R/visrevamp-all-refs-$(date +%Y%m%d).bundle --all
cut -f1 docs/security/restricted-paths.tsv | grep -v '^#' > $R/restricted-paths.txt
tar -czf $R/restricted-files-$(date +%Y%m%d).tgz -T $R/restricted-paths.txt
shasum -a 256 $R/*.bundle $R/*.tgz > $R/SHA256SUMS
```

### Step 2: Move the answer keys out of the repository

1. Move the keys out:
   ```bash
   mkdir -p $R/adjudication-keys
   for f in experiments/annotation_repair_feasibility/outputs/adjudication/*_DO_NOT_SHOW_REVIEWERS.jsonl; do
     cp -p "$f" $R/adjudication-keys/ && git rm --cached -q "$f" && rm "$f"
   done
   ```
2. The `.gitignore` pattern `*_DO_NOT_SHOW_REVIEWERS.jsonl` (already added) stops a re-run of
   `src/audit.py` from re-adding them.
3. Re-running that script writes new keys into the tree. They must be moved out again before
   anyone reviews.

### Step 3: Choose a licensing policy for the remaining 170 files

**A. Private research repository (minimum).**
- Keep the Reuters text tracked, but only while the repository stays private.
- Every collaborator must be covered by the Reuters corpus agreement under which AIDA was
  obtained.
- Untrack the 4 ClueWeb files the same way as Step 2, but keep them on disk:
  `git rm --cached` plus `.gitignore` entries. Do not delete them.
- The ClueWeb12 terms do not allow redistributing page text.

**B. Publishable repository (recommended before any public release or artifact submission).**
- Untrack all 170 files and keep them on disk as ignored files, using a generated block of
  `.gitignore` entries.
- Split the planner fixtures into:
  - a tracked part: ids, surfaces, labels, predictions and counts;
  - an ignored text sidecar, regenerated locally by
    `backend/scripts/build_reference_planner_fixtures.py`.
- Tests that need context text then skip when the sidecar is absent.

Either way, commit the untracking **before** Step 4, so that resetting to the rewritten history
leaves the files on disk.

### Step 4: Purge history (rewrites history; needs explicit approval)

1. Rewrite a mirror clone, never the working repository:
   ```bash
   python3 -m venv $R/tools && $R/tools/bin/pip install git-filter-repo
   git clone --no-local --mirror ~/Documents/Projects/visrevamp $R/mirror.git
   cd $R/mirror.git
   $R/tools/bin/git-filter-repo --invert-paths --paths-from-file $R/purge-paths.txt
   ```
   `purge-paths.txt` holds the paths chosen in Steps 2 and 3.
2. Verify that the audit on the mirror flags only paths you chose to keep:
   ```bash
   ~/Documents/Projects/visrevamp/backend/.venv/bin/python -I \
     ~/Documents/Projects/visrevamp/scripts/security/audit_history.py $R/mirror.git \
     ~/Documents/Projects/visrevamp/experiments/annotation_repair_feasibility/data/corpus $R/after.json
   ```
3. Publish (needs a second approval). Either:
   - force-push the rewritten branches to `origin`; or, cleaner,
   - delete the GitHub repository, create a new private one, and push the mirror. The old
     commits can still be fetched by SHA from GitHub until GitHub garbage-collects them; deleting
     the repository avoids that.
4. Re-point the working repository without touching files:
   ```bash
   git fetch origin
   git reset --mixed origin/<branch>
   ```
   Then confirm `git status` is clean.

### Step 5: GitHub follow-up

- **Forks.** Check *Insights → Forks*. Forks made while the repository was public stay public
  after it is made private.
- **Clones.** Check *Insights → Traffic → Git clones* for the public period.
- **Cached views.** If anything was forked or cloned, ask GitHub Support to remove cached views of
  the purged commits.
