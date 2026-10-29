"""One-time, explicit download. Runtime encoding never accesses the network."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import httpx

REPOSITORY = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "a6ee86b5ffddbfd5bfb2cc7f96f357d8cd094cde"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/models/boundary-minilm"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    hashes = {}
    with httpx.Client(follow_redirects=True, timeout=180) as client:
        for source, destination in [
            ("onnx/model.onnx", "model.onnx"),
            ("tokenizer.json", "tokenizer.json"),
            ("README.md", "MODEL_CARD.md"),
        ]:
            path = args.output / destination
            if path.exists():
                hashes[destination] = hashlib.sha256(path.read_bytes()).hexdigest()
                continue
            temporary = path.with_suffix(path.suffix + ".download")
            with client.stream(
                "GET", f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{source}"
            ) as response:
                response.raise_for_status()
                with temporary.open("wb") as output:
                    for block in response.iter_bytes():
                        output.write(block)
            temporary.replace(path)
            hashes[destination] = hashlib.sha256(path.read_bytes()).hexdigest()
            print(f"Downloaded {destination}: {path.stat().st_size:,} bytes")
    (args.output / "manifest.json").write_text(
        json.dumps({"repository": REPOSITORY, "revision": REVISION, "sha256": hashes}, indent=2)
        + "\n"
    )


if __name__ == "__main__":
    main()
