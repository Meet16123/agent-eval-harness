"""Grader for easy/01_count_lines.

Runs the agent's solution.sh and checks that:
  - it exists and is executable as `bash /workspace/solution.sh`
  - stdout, stripped, equals "6"
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

EXPECTED = "6"
SOLUTION = Path("/workspace/solution.sh")


def main() -> int:
    if not SOLUTION.exists():
        print(f"FAIL: {SOLUTION} not found", file=sys.stderr)
        return 1

    proc = subprocess.run(
        ["bash", str(SOLUTION)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        print(f"FAIL: solution exited {proc.returncode}\nstderr: {proc.stderr}", file=sys.stderr)
        return 1

    got = proc.stdout.strip()
    if got != EXPECTED:
        print(f"FAIL: expected {EXPECTED!r}, got {got!r}", file=sys.stderr)
        return 1

    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
