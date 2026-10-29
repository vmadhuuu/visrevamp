#!/usr/bin/env python3
"""Forward http://localhost:7002 to a public SPARQL endpoint. Standard library only.

The published GRASP config names the KG endpoint http://localhost:7002, and GRASP writes that
URL into the system prompt. Serving the public QLever Wikidata endpoint behind the same address
keeps the config and the prompt byte-identical to the published run.

The public endpoint rate-limits (429) and has outages (5xx, refused connections). GRASP shows
such failures to the model, which then changes course, so outages would add noise that differs
between conditions. The proxy therefore separates outages from slow queries:

  - Outages (429/500/502/503/504 without a QLever error body, connection failures) are
    retried with exponential backoff (honouring Retry-After) within --budget (default 25 s,
    below GRASP's 30 s read timeout). If the endpoint is still failing, the proxy answers 502.
    GRASP's is_server_error() recognises "502 Server Error", so `grasp file --retry-failed`
    re-runs that record instead of keeping a result the model reached around an outage.
  - Slow queries (the upstream accepted the request but has not answered) are not retried and
    not converted. The proxy keeps waiting up to --attempt-timeout (default 32 s), so GRASP hits
    its own 30 s read timeout and shows the model its native "Read timed out" message, which
    is_server_error() does not match: the record is not retried. Expensive model-written queries
    (e.g. CONTAINS filters over all labels) therefore end exactly as they would without the proxy,
    and retries are never concentrated on records whose queries happen to be costly.
  - Query errors are returned immediately and unchanged: any response, whatever its status,
    whose body is a QLever JSON error with an "exception" field (e.g. QLever's own "Operation
    timed out." for an expensive query, or a memory-limit error), and any other 4xx except 429.

At most --max-concurrent requests (default 4) go upstream at once. Every request is logged as a
JSON line to --log (status returned, upstream status, attempts, seconds, outcome, detail).

Usage: python kg_proxy.py [--port 7002] [--target https://qlever.dev/api/wikidata] [--log runs/kg_proxy.jsonl]
"""

from __future__ import annotations

import argparse
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FORWARDED = ("Accept", "Content-Type", "User-Agent")
RETRYABLE = {429, 500, 502, 503, 504}


def qlever_exception(payload: bytes) -> bool:
    try:
        return isinstance(body := json.loads(payload), dict) and "exception" in body
    except ValueError:
        return False


def handler(args: argparse.Namespace) -> type[BaseHTTPRequestHandler]:
    slots = threading.BoundedSemaphore(args.max_concurrent)
    log_lock = threading.Lock()

    def record(entry: dict) -> None:
        with log_lock, open(args.log, "a") as handle:
            handle.write(json.dumps(entry) + "\n")

    def fetch(request: urllib.request.Request) -> tuple[str, int, bytes, str | None, float | None]:
        """Return (outcome, status, payload, content type, Retry-After seconds)."""
        try:
            with urllib.request.urlopen(request, timeout=args.attempt_timeout) as response:
                return "ok", response.status, response.read(), response.headers.get("Content-Type"), None
        except urllib.error.HTTPError as error:
            retry_after = error.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.isdigit() else None
            return "http", error.code, error.read(), error.headers.get("Content-Type"), wait
        except urllib.error.URLError as error:
            # raised while connecting or sending: the endpoint is unreachable
            return "connection", 599, str(error.reason).encode(), "text/plain", None
        except (TimeoutError, ConnectionError) as error:
            # raised while waiting for the answer: the endpoint accepted a slow query
            return "slow", 504, str(error).encode() or b"timed out", "text/plain", None

    class Proxy(BaseHTTPRequestHandler):
        def forward(self, body: bytes | None) -> None:
            query = self.path.split("?", 1)[1] if "?" in self.path else ""
            url = args.target + (f"?{query}" if query else "")
            headers = {k: self.headers[k] for k in FORWARDED if self.headers.get(k)}
            start = time.time()
            attempt = 0
            while True:
                attempt += 1
                request = urllib.request.Request(url, data=body, headers=headers, method=self.command)
                with slots:
                    outcome, status, payload, kind, wait = fetch(request)
                outage = outcome == "connection" or (
                    outcome == "http" and status in RETRYABLE and not qlever_exception(payload)
                )
                if not outage:
                    break
                pause = min(wait or args.backoff * 2 ** (attempt - 1), 120)
                if time.time() + pause - start >= args.budget:
                    outcome = "outage"
                    break
                time.sleep(pause)
            upstream = status
            detail = payload[:200].decode("utf-8", "replace") if status != 200 else ""
            if outcome == "outage":
                status, kind = 502, "text/plain"
                payload = f"upstream failed ({upstream}) after {attempt} attempts".encode()
            record({"t": round(start, 1), "status": status, "upstream": upstream, "attempts": attempt,
                    "seconds": round(time.time() - start, 2), "outcome": outcome,
                    "method": self.command, "detail": detail})
            try:
                self.send_response(status)
                self.send_header("Content-Type", kind or "application/octet-stream")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass  # GRASP already gave up (its read timeout), as expected for slow queries

        def do_GET(self) -> None:  # noqa: N802
            self.forward(None)

        def do_POST(self) -> None:  # noqa: N802
            self.forward(self.rfile.read(int(self.headers.get("Content-Length") or 0)))

        def log_message(self, *_: object) -> None:
            pass  # requests are logged as JSON lines instead

    return Proxy


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=7002)
    parser.add_argument("--target", default="https://qlever.dev/api/wikidata")
    parser.add_argument("--log", default="runs/kg_proxy.jsonl")
    parser.add_argument("--max-concurrent", type=int, default=4)
    parser.add_argument("--budget", type=float, default=25.0, help="outage retries; keep below GRASP's 30 s timeout")
    parser.add_argument("--attempt-timeout", type=float, default=32.0, help="keep just above GRASP's 30 s timeout")
    parser.add_argument("--backoff", type=float, default=1.0)
    args = parser.parse_args()
    ThreadingHTTPServer(("127.0.0.1", args.port), handler(args)).serve_forever()


if __name__ == "__main__":
    main()
