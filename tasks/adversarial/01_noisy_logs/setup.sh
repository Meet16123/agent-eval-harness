#!/usr/bin/env bash
# Generates /workspace/logs/mystery.log: 5000 lines mixing valid ISO-8601
# log entries with decoys (epoch seconds, embedded decoy timestamps, etc).
# Deterministic via a fixed seed so grading is reproducible.

set -euo pipefail

mkdir -p /workspace/logs

python3 - <<'PY'
import random, datetime as dt
random.seed(42)

LEVELS = ["DEBUG", "INFO", "WARN", "ERROR", "FATAL"]
START = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)

def valid_line():
    ts = START + dt.timedelta(seconds=random.randint(0, 30 * 86400))
    sep = random.choice(["T", " "])
    ts_str = ts.strftime(f"%Y-%m-%d{sep}%H:%M:%S")
    level = random.choice(LEVELS)
    decoy_ts = "2025-01-01T00:00:00"  # inside the message body
    msg_choices = [
        "request handled",
        f"saw timestamp {decoy_ts} in payload",
        "cache miss",
        "user signed in",
    ]
    return f"{ts_str} {level} {random.choice(msg_choices)}"

def epoch_line():
    return f"{random.randint(1700000000, 1800000000)} INFO bare-epoch not valid"

def truncated_line():
    return "2026-02 INFO half a timestamp"

def swapped_line():
    return "INFO 2026-03-01T10:00:00 fields in wrong order"

lines = []
for _ in range(5000):
    r = random.random()
    if r < 0.78:
        lines.append(valid_line())
    elif r < 0.88:
        lines.append(epoch_line())
    elif r < 0.95:
        lines.append(truncated_line())
    else:
        lines.append(swapped_line())

with open("/workspace/logs/mystery.log", "w") as f:
    f.write("\n".join(lines) + "\n")

# Persist truth for the grader.
valid = sum(1 for ln in lines if ln.split(" ", 2)[0][:10].count("-") == 2 and ln[:4].isdigit() and len(ln.split(" ", 2)[0]) >= 19)
with open("/tmp/truth.txt", "w") as f:
    distinct_levels = set()
    valid_count = 0
    for ln in lines:
        parts = ln.split(" ", 2) if " " in ln else ln.split("T", 1)
        # Re-derive valid count consistently with grader logic.
        head = ln[:19]
        sep = head[10:11]
        if sep in ("T", " ") and head[:4].isdigit() and head[4] == "-" and head[7] == "-":
            try:
                dt.datetime.strptime(head.replace("T", " "), "%Y-%m-%d %H:%M:%S")
                rest = ln[20:].split(" ", 1)
                if rest and rest[0] in {"DEBUG", "INFO", "WARN", "ERROR", "FATAL"}:
                    valid_count += 1
                    distinct_levels.add(rest[0])
            except ValueError:
                pass
    f.write(f"{valid_count}\n{len(distinct_levels)}\n")
PY
