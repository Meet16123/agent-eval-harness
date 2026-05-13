#!/usr/bin/env bash
# Deterministic environment for easy/01_count_lines.
# Creates /workspace/logs with three .log files containing a known mix of
# empty and non-empty lines. Total non-empty lines == 6.

set -euo pipefail

mkdir -p /workspace/logs

cat > /workspace/logs/app.log <<'EOF'
2026-01-01 INFO startup
2026-01-01 INFO ready

2026-01-01 WARN slow query
EOF

cat > /workspace/logs/access.log <<'EOF'
GET / 200

GET /health 200
GET /metrics 200
EOF

cat > /workspace/logs/error.log <<'EOF'


EOF
