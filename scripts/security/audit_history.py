"""Audit every blob reachable from any ref, plus the index, for licensed text, answer keys and secrets.

Licensed text is detected by word 8-gram overlap with the real mention contexts of the local
corpora (AIDA = Reuters, CWEB = ClueWeb), not by keywords. 8-grams that also occur in the open
corpora (WNED-Wiki, S2abEL) or have fewer than five alphabetic tokens (score tables, digit runs)
are ignored. Secret values are never printed: only the file, the pattern name and a 6-char prefix.

Usage (from the repository root; the corpora are local and git-ignored):
  backend/.venv/bin/python -I scripts/security/audit_history.py . \
      experiments/annotation_repair_feasibility/data/corpus audit.json
Writes a JSON list of flagged files; prints a summary to stderr.
"""

import json
import re
import subprocess
import sys
from collections import defaultdict

import duckdb

N = 8
WORD = re.compile(r"[a-z0-9]+")
# Wikidata aliases quoted in table-linking payloads; not text from either licensed corpus.
ALLOW = ("the town of our lady the queen of the angels",)
SECRETS = {
    "openai_key": re.compile(r"sk-(?:proj-)?[A-Za-z0-9_\-]{20,}"),
    "anthropic_key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "aws_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "github_token": re.compile(r"(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    "slack_token": re.compile(r"xox[abprs]-[A-Za-z0-9\-]{10,}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "hf_token": re.compile(r"hf_[A-Za-z0-9]{30,}"),
    "assigned_secret": re.compile(
        r"(?i)(?:api[_-]?key|secret|password|token)[\"']?[ \t]*[:=][ \t]*[\"'][A-Za-z0-9_\-/+]{16,}[\"']"
    ),
    "env_assignment": re.compile(r"(?m)^(?:OPENAI|OPEN|ANTHROPIC|HF|GITHUB)_[A-Z_]*KEY[ \t]*=[ \t]*\S{8,}"),
}
ANSWER_KEY = re.compile(r"(?i)do_not_show|answer[_-]?key|reviewer[_-]?key")


def grams(text):
    toks = WORD.findall(text.lower())
    out = set()
    for i in range(len(toks) - N + 1):
        g = tuple(toks[i:i + N])
        if sum(any(c.isalpha() for c in w) for w in g) >= 5:
            out.add(g)
    return out


def corpus_grams(corpus_dir, name):
    rows = duckdb.sql(
        "select coalesce(doc_title, ''), coalesce(left_context, ''), mention, "
        f"coalesce(right_context, '') from '{corpus_dir}/{name}/mentions.parquet'"
    ).fetchall()
    out = set()
    for title, left, mention, right in rows:
        out |= grams(f"{left} {mention} {right}") | grams(title)
    return out


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True).stdout


def blobs(repo):
    """blob sha -> {(where, path)} over every commit of every ref, and the index."""
    found = defaultdict(set)
    commits = set()
    for ref in git(repo, "for-each-ref", "--format=%(objectname)", "refs/").decode().split():
        commits |= set(git(repo, "rev-list", ref).decode().split())
    for commit in sorted(commits):
        for line in git(repo, "ls-tree", "-r", "-z", commit).decode().split("\0"):
            if line:
                meta, path = line.split("\t", 1)
                found[meta.split()[2]].add((f"commit:{commit[:7]}", path))
    for line in git(repo, "ls-files", "-s", "-z").decode().split("\0"):
        if line:
            meta, path = line.split("\t", 1)
            found[meta.split()[1]].add(("index", path))
    return found


def main():
    repo, corpus_dir, out_path = sys.argv[1:4]
    index = {name: corpus_grams(corpus_dir, name) for name in ("aida", "cweb", "wnedwiki", "s2abel")}
    open_text = index["wnedwiki"] | index["s2abel"]
    licensed = {"reuters_aida": index["aida"] - open_text, "clueweb": index["cweb"] - open_text}

    flagged = []
    found = blobs(repo)
    for blob, places in found.items():
        data = git(repo, "cat-file", "blob", blob)
        paths = sorted({p for _, p in places})
        rec = {"paths": paths, "where": sorted({w for w, _ in places}), "bytes": len(data), "kind": []}
        if any(ANSWER_KEY.search(p) for p in paths):
            rec["kind"].append("answer_key")
        if any(re.search(r"(^|/)\.env($|\.)", p) and not p.endswith(".env.example") for p in paths):
            rec["kind"].append("env_file")
        if b"\0" not in data[:8000]:
            text = data.decode("utf-8", "replace")
            for name, pattern in SECRETS.items():
                hits = pattern.findall(text)
                if hits:
                    rec.setdefault("secrets", {})[name] = [h[:6] + "…" for h in hits[:3]]
            g = {x for x in grams(text) if not any(" ".join(x) in a for a in ALLOW)}
            for name, s in licensed.items():
                overlap = len(g & s)
                if overlap >= 2:
                    rec["kind"].append(name)
                    rec[f"{name}_8grams"] = overlap
        if rec["kind"] or "secrets" in rec:
            flagged.append(rec)

    flagged.sort(key=lambda r: r["paths"][0])
    with open(out_path, "w") as fh:
        json.dump(flagged, fh, indent=1)
    kinds = defaultdict(int)
    for r in flagged:
        for k in r["kind"] or ["secret_pattern"]:
            kinds[k] += 1
    print(f"{len(found)} blobs scanned; flagged: {dict(kinds)}", file=sys.stderr)


if __name__ == "__main__":
    main()
