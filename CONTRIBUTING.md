# Contributing

Thanks for considering a contribution. The most useful thing you can add
is a new task — ideally an adversarial one that breaks at least one
frontier agent.

## Adding a task

Tasks live under `tasks/<tier>/<id>/` and need exactly three files:

```
tasks/<tier>/<id>/
├── task.yaml      # metadata + the prompt the agent will see
├── setup.sh       # deterministic environment construction
└── grade.py       # hidden test suite, run AFTER the agent finishes
```

### `task.yaml`

```yaml
id: <tier>/<id>           # must match directory path
title: "Short human-readable title"
tier: easy | medium | adversarial
timeout_s: 120            # wall-clock budget
max_tool_calls: 30        # tool-call budget
prompt: |
  Multi-line prompt the agent receives. Be specific about:
    - where input data lives (/workspace/...)
    - exactly what artifact the agent should produce and where
    - any output format constraints
tools: [bash, file_read, file_write]
tags: [filesystem, parsing, ...]
```

### `setup.sh`

Must be **deterministic** — same inputs every run. Seed any randomness.
Write all task data under `/workspace/`. If the grader needs ground
truth, persist it to `/tmp/truth.txt` (the agent cannot see `/tmp`
artifacts created before its session because the sandbox starts clean).

### `grade.py`

Runs after the agent's session. Exit `0` means pass, non-zero means
fail. Keep the logic in here; do not rely on heuristics from the prompt
text. Avoid LLM-as-judge unless absolutely needed.

## Failure-mode taxonomy

When adding adversarial tasks, think about which failure mode they're
designed to surface:

- **timeout** — task requires careful planning to finish in budget
- **tool_misuse** — task tempts the agent to call tools with bad args
- **hallucination** — task is in a domain where the agent often invents
  APIs, flags, or file paths
- **planning_loop** — task has a subtle dead-end that requires backtracking
- **premature_exit** — task has a "looks done" intermediate state
- **semantic_error** — task has a plausible-but-wrong answer

A good adversarial task targets one of these explicitly. Note your
intended failure mode in the `tags` field.

## Local development

```bash
pip install -e ".[dev,dashboard]"
PYTHONPATH=src pytest tests/
ruff check src tests
```

## Pull requests

- One task per PR keeps review easy.
- Include the expected pass rate range you measured against at least one
  frontier model in the PR description (e.g. "claude-sonnet-4-6: 2/10
  passes").
- CI will validate your `task.yaml` against the schema.
