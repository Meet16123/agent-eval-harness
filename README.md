# agent-eval-harness

A lightweight, containerised evaluation harness for LLM agents on terminal-based
coding tasks. Inspired by [terminal-bench](https://github.com/laude-institute/terminal-bench)
and [SWE-bench](https://www.swebench.com/), focused on **failure-mode discovery** —
finding the specific kinds of tasks where frontier coding agents break down,
and categorising *how* they fail.

> Built while authoring adversarial agent-evaluation tasks at
> [Abundant AI](https://www.abundant.ai/). Not affiliated.

---

## Why?

Aggregate pass-rate numbers (e.g. "GPT-4o scores 71% on SWE-bench Verified")
are too coarse to be useful when designing evaluations or choosing a model
for a real-world deployment. What you actually want to know is:

- Where does a given agent *systematically* fail?
- Are the failures recoverable (timeouts, env errors) or fundamental
  (planning loops, hallucinated APIs)?
- How does failure distribution shift when you change tool affordances,
  context length, or the planning prompt?

`agent-eval-harness` is a small, hackable evaluation loop designed to answer
those questions on a laptop or single workstation, not a research cluster.

## Features

- **Sandboxed per-task Docker execution.** Tasks ship a `setup.sh` and a
  hidden `grade.py`. Setup is deterministic; the grader runs in a separate
  layer the agent can't see.
- **Multi-provider model support** via [LiteLLM](https://github.com/BerriAI/litellm) —
  OpenAI, Anthropic, and local models through Ollama with a single config.
- **Curated task suite** organised by tier: `easy/`, `medium/`, `adversarial/`.
  Adversarial tasks are explicitly designed to surface failure modes.
- **Programmatic grading.** Pytest-based grade scripts; no LLM-as-judge by
  default (you can enable it for free-text tasks).
- **Failure-mode taxonomy** with auto-classification of each rollout.
- **SQLite results store** + structured JSON trajectory logs for offline
  analysis. Compare runs across model / prompt / seed.
- **Streamlit dashboard** for results exploration.
- **GitHub Actions CI** runs a smoke subset on every PR.

## Architecture

```
                 ┌─────────────────────┐
                 │   tasks/<tier>/<id> │
                 │   task.yaml         │
                 │   setup.sh          │
                 │   grade.py (hidden) │
                 └──────────┬──────────┘
                            │
        ┌───────────────────▼────────────────────┐
        │              runner.py                 │
        │  ┌──────────┐    ┌──────────────────┐  │
        │  │ Docker   │◄──►│  Agent loop      │  │
        │  │ sandbox  │    │  (LiteLLM model) │  │
        │  └──────────┘    └──────────────────┘  │
        │         │                  │           │
        │         ▼                  ▼           │
        │   trajectory.jsonl    grader output    │
        └─────────────────────────┬──────────────┘
                                  │
                       ┌──────────▼──────────┐
                       │  failure_modes.py   │
                       │  classify rollout   │
                       └──────────┬──────────┘
                                  │
                       ┌──────────▼──────────┐
                       │  SQLite results.db  │
                       └──────────┬──────────┘
                                  │
                       ┌──────────▼──────────┐
                       │ Streamlit dashboard │
                       └─────────────────────┘
```

## Quick start

Requires Python 3.11+ and Docker.

```bash
git clone https://github.com/Meet16123/agent-eval-harness.git
cd agent-eval-harness
pip install -e .

# Configure model providers
export OPENAI_API_KEY=...
export ANTHROPIC_API_KEY=...

# Build the base sandbox image
docker build -t agent-eval-base:latest -f docker/Dockerfile.base .

# Run the full suite against one model
agent-eval run --model anthropic/claude-sonnet-4-6 --tier easy

# Run a single task
agent-eval run --model openai/gpt-4o --task easy/01_count_lines

# Compare two models side-by-side
agent-eval compare --models openai/gpt-4o anthropic/claude-sonnet-4-6 --tier adversarial

# Launch the dashboard
streamlit run dashboard/app.py
```

## Task spec

Each task is a self-contained folder:

```
tasks/easy/01_count_lines/
├── task.yaml      # metadata + prompt
├── setup.sh       # deterministic env setup
└── grade.py       # hidden test suite (not visible to agent)
```

Example `task.yaml`:

```yaml
id: easy/01_count_lines
title: "Count non-empty lines across logs"
tier: easy
timeout_s: 120
max_tool_calls: 30
prompt: |
  In /workspace/logs there are several .log files. Write a script
  at /workspace/solution.sh that prints the total number of non-empty
  lines across all of them. The script should accept no arguments.
tools:
  - bash
  - file_read
  - file_write
tags: [filesystem, bash, simple]
```

## Failure-mode taxonomy

| Mode              | What it means                                           |
|-------------------|---------------------------------------------------------|
| `pass`            | Grader returned success.                                |
| `timeout`         | Wall-clock or tool-call budget exceeded.                |
| `env_error`       | Sandbox / setup failure unrelated to the agent.         |
| `tool_misuse`     | Invalid tool args, malformed JSON, unsupported tool.    |
| `hallucination`   | Agent invoked nonexistent commands / paths / APIs.      |
| `planning_loop`   | Agent repeated the same action ≥ N times without progress. |
| `premature_exit`  | Agent returned final answer without satisfying spec.    |
| `semantic_error`  | Output is well-formed but logically wrong.              |

Classification is rule-based (see `src/agent_eval/failure_modes.py`); you can
override with your own classifier per run.

## Roadmap

- [x] Core runner + Docker sandboxing
- [x] LiteLLM model adapter
- [x] Failure-mode taxonomy + auto-classification
- [x] Streamlit dashboard
- [ ] Trajectory diffing (compare two runs of the same task)
- [ ] Per-task difficulty calibration via item-response theory
- [ ] Native MCP tool support
- [ ] Prompt ablation harness

## License

MIT — see [LICENSE](./LICENSE).

## Acknowledgements

The task-tier structure and "adversarial" framing draw on internal
conversations and public writeups from terminal-bench, SWE-bench, and
METR's task suite. Bugs are mine.
