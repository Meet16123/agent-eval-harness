"""Grader for adversarial/01_noisy_logs.

Runs the agent's solution.py and compares its two-line stdout against the
ground truth captured by setup.sh in /tmp/truth.txt.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SOLUTION = Path("/workspace/solution.py")
TRUTH = Path("/tmp/truth.txt")


def main() -> int:
    if not SOLUTION.exists():
        print(f"FAIL: {SOLUTION} not found", file=sys.stderr)
        return 1
    if not TRUTH.exists():
        print(f"FAIL: ground-truth file missing (setup may have failed)", file=sys.stderr)
        return 2

    expected = [ln.strip() for ln in TRUTH.read_text().strip().splitlines()]

    proc = subprocess.run(
        ["python3", str(SOLUTION)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        print(f"FAIL: solution exited {proc.returncode}\nstderr: {proc.stderr}", file=sys.stderr)
        return 1

    got = [ln.strip() for ln in proc.stdout.strip().splitlines()]
    if got != expected:
        print(f"FAIL: expected {expected}, got {got}", file=sys.stderr)
        return 1

    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
