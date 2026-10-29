#!/usr/bin/env python3
"""Run one GRASP pilot condition with a per-record wall-clock guard. Standard library only.

GRASP's file mode resumes by position: on restart it skips every input that already has an
output line. When a record runs longer than --guard-minutes without finishing, this script
kills GRASP, appends a marker line for that record ({"aborted_by_guard": true, empty
annotations, no error, no messages: GRASP treats it as complete and never retries it}), and
restarts. The scorer reports marked records as not run; they are never scored as NIL.

After the first pass, --retry-passes passes always run with --retry-failed. GRASP itself decides
what to re-run (is_invalid_model_output): records with a GRASP error (API failure, timeout, loop,
empty response) and records whose tool results contain an endpoint failure (502/503/403 or a
connection timeout; kg_proxy.py turns persistent upstream failures into 502). Records still
failing are left as they are and reported.

Usage:
  python run_lab.py --condition baseline_rerun --input inputs/pilot_baseline_rerun.jsonl \
      --config runs/config.json --runs runs [--take 10] [--guard-minutes 45]
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def complete_lines(path: Path) -> list[str]:
    """Output lines that parse as JSON (GRASP rewrites the file after each record, so a read
    can catch a partially written last line)."""
    if not path.exists():
        return []
    lines = []
    for line in path.read_text().splitlines():
        try:
            json.loads(line)
        except ValueError:
            continue
        lines.append(line)
    return lines


def stop(process: subprocess.Popen) -> None:
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=60)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def marker(record_id: str, guard_seconds: float) -> dict:
    return {
        "type": "output",
        "task": "cea",
        "id": record_id,
        "output": {"formatted": "", "annotations": []},
        "error": None,
        "messages": [],
        "known": [],
        "elapsed": guard_seconds,
        "aborted_by_guard": True,
    }


def watch(process: subprocess.Popen, output: Path, args: argparse.Namespace) -> bool:
    """Wait for GRASP; return True if it was killed by the guard."""
    seen = len(complete_lines(output))
    last_progress = time.time()
    allowance = args.startup_minutes * 60  # KG index loading before the first record
    while process.poll() is None:
        time.sleep(args.poll_seconds)
        now = len(complete_lines(output))
        if now != seen:
            seen, last_progress, allowance = now, time.time(), 0
        if time.time() - last_progress > args.guard_minutes * 60 + allowance:
            stop(process)
            return True
    return False


def run_pass(args: argparse.Namespace, output: Path, log, retry: bool, expected: int) -> None:
    restarts = 0
    while True:
        if not retry and len(complete_lines(output)) >= expected:
            return
        command = [
            "grasp", "file", str(args.config), "--task", "cea",
            "--input-file", str(args.input), "--output-file", str(output),
        ]
        if args.take:
            command += ["--take", str(args.take)]
        if retry:
            command.append("--retry-failed")
        log.write(f"\n[{time.ctime()}] start: {' '.join(command)}\n")
        log.flush()
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        if watch(process, output, args):
            # Keep only complete lines (the kill may interrupt a rewrite).
            lines = complete_lines(output)
            if retry:
                # The stuck record keeps its earlier error output; stop retrying.
                output.write_text("".join(line + "\n" for line in lines))
                log.write(f"[{time.ctime()}] guard during retry; remaining errors left as is\n")
                return
            lines.append(json.dumps(marker(str(len(lines)), args.guard_minutes * 60)))
            output.write_text("".join(line + "\n" for line in lines))
            log.write(f"[{time.ctime()}] guard: record {len(lines) - 1} exceeded "
                      f"{args.guard_minutes} min; marked aborted_by_guard\n")
            log.flush()
            continue
        if retry:
            return
        if len(complete_lines(output)) < expected:
            restarts += 1
            log.write(f"[{time.ctime()}] grasp exited {process.returncode}; restart {restarts}\n")
            log.flush()
            if restarts > 3:
                sys.exit(f"GRASP failed repeatedly; see {log.name}")
            time.sleep(min(60, args.poll_seconds * 2))


# Mirrors grasp.utils.is_server_error at b5695c8.
SERVER_ERROR_PHRASES = ("503 server error", "502 server error", "(read timeout=6)", "(connect timeout=6)", "403 client error")


def endpoint_failure(row: dict) -> bool:
    for message in row.get("messages") or []:
        content = message.get("content")
        calls = content.get("tool_calls") or [] if isinstance(content, dict) else []
        if any(any(p in str(c.get("result") or "").lower() for p in SERVER_ERROR_PHRASES) for c in calls):
            return True
    return False


def summarize(output: Path) -> dict:
    rows = [json.loads(line) for line in complete_lines(output)]
    return {
        "records": len(rows),
        "aborted_by_guard": [r["id"] for r in rows if r.get("aborted_by_guard")],
        "with_error": [r["id"] for r in rows if r.get("error") is not None],
        "with_endpoint_failure": [r["id"] for r in rows if endpoint_failure(r)],
        "prompt_tokens": sum(
            int(((m.get("content") or {}).get("usage") or {}).get("prompt_tokens") or 0)
            for r in rows for m in r.get("messages") or [] if isinstance(m.get("content"), dict)
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--condition", required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    parser.add_argument("--take", type=int)
    parser.add_argument("--guard-minutes", type=float, default=45)
    parser.add_argument("--startup-minutes", type=float, default=60)
    parser.add_argument("--retry-passes", type=int, default=2)
    parser.add_argument("--poll-seconds", type=float, default=30)
    args = parser.parse_args()
    args.runs.mkdir(parents=True, exist_ok=True)
    output = args.runs / f"{args.condition}.jsonl"
    total = sum(1 for line in args.input.open() if line.strip())
    expected = min(args.take, total) if args.take else total
    with (args.runs / f"{args.condition}.log").open("a") as log:
        run_pass(args, output, log, retry=False, expected=expected)
        for _ in range(args.retry_passes):
            state = summarize(output)
            if not state["with_error"] and not state["with_endpoint_failure"]:
                break
            run_pass(args, output, log, retry=True, expected=expected)
    summary = summarize(output) | {"condition": args.condition, "expected": expected}
    (args.runs / f"{args.condition}.summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
