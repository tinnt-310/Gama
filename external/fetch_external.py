#!/usr/bin/env python3
"""Reproducibly fetch and verify pinned third-party benchmark repositories listed in external/MANIFEST.json."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "MANIFEST.json"


def main() -> int:
    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ok = True
    for key, spec in doc["repositories"].items():
        target = HERE / key
        expected = spec["commit"]
        if not (target / ".git").exists():
            print(f"[clone] {key} <- {spec['url']}", flush=True)
            subprocess.run(["git", "clone", spec["url"], str(target)], check=True)
        head = subprocess.check_output(["git", "-C", str(target), "rev-parse", "HEAD"], text=True).strip()
        if head != expected:
            print(f"[checkout] {key} -> {expected[:12]}", flush=True)
            subprocess.run(["git", "-C", str(target), "fetch", "--all", "--tags"], check=False)
            subprocess.run(["git", "-C", str(target), "checkout", "--detach", expected], check=True)
            head = subprocess.check_output(["git", "-C", str(target), "rev-parse", "HEAD"], text=True).strip()
        matched = head == expected
        print(f"[{'PASS' if matched else 'FAIL'}] {key:14s} commit={head[:12]} expected={expected[:12]}", flush=True)
        ok = ok and matched
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
