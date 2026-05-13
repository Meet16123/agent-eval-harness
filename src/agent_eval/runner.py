"""Runner: orchestrates the Docker sandbox, the agent loop, and grading.

This is intentionally minimal. The agent loop is a basic
"observe → think → act" cycle. Replace with your favourite framework
(LangGraph, custom planner, etc.) by subclassing AgentLoop.
"""
from __future__ import annotations

import json
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .failure_modes import FailureMode, Rollout, classify
from .models import ModelClient
from .storage import ResultsStore, RolloutRecord, now_iso
from .tasks import Task

BASE_IMAGE = "agent-eval-base:latest"

SYSTEM_PROMPT = """You are an autonomous coding agent operating inside an
isolated Linux sandbox. You have access to a few tools (bash, file_read,
file_write). Plan briefly, then take actions. When the task is complete,
respond with a final message starting with `DONE:`.
""".strip()


@dataclass
class RolloutResult:
    task_id: str
    passed: bool
    failure_mode: FailureMode
    n_tool_calls: int
    wall_time_s: float
    trajectory_path: Path
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    env_error: str | None = None


@dataclass
class SandboxedTask:
    """A task instantiated in a fresh Docker container."""
    container_name: str
    task: Task
    trajectory: list[dict] = field(default_factory=list)

    def _docker(self, *args: str, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
        cmd = ["docker"] + list(args)
        return subprocess.run(cmd, check=check, capture_output=capture, text=True)

    def setup(self) -> None:
        self._docker(
            "run", "-d", "--rm",
            "--name", self.container_name,
            "--network", "none",                       # no outbound for the agent
            "--read-only", "--tmpfs", "/tmp",
            "--memory", "1g", "--cpus", "1.0",
            BASE_IMAGE,
            "sleep", str(self.task.timeout_s + 60),
        )
        # Copy task setup.sh into sandbox and run it.
        self._docker("cp", str(self.task.setup_script), f"{self.container_name}:/workspace/setup.sh")
        self._docker("exec", self.container_name, "bash", "/workspace/setup.sh")

    def exec_bash(self, command: str) -> dict:
        """Run a bash command inside the sandbox. Returns a tool-call log entry."""
        proc = self._docker(
            "exec", self.container_name, "bash", "-lc", command,
            check=False,
        )
        entry = {
            "tool": "bash",
            "args": {"command": command},
            "ok": proc.returncode == 0,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-2000:],
            "exit_code": proc.returncode,
        }
        self.trajectory.append(entry)
        return entry

    def grade(self) -> bool:
        """Copy grade.py in, run it. Exit code 0 == pass."""
        self._docker("cp", str(self.task.grade_script), f"{self.container_name}:/tmp/grade.py")
        proc = self._docker(
            "exec", self.container_name, "python", "/tmp/grade.py",
            check=False,
        )
        self.trajectory.append({
            "tool": "_grader",
            "stdout": proc.stdout[-2000:],
            "stderr": proc.stderr[-1000:],
            "exit_code": proc.returncode,
        })
        return proc.returncode == 0

    def teardown(self) -> None:
        self._docker("kill", self.container_name, check=False)


class AgentLoop:
    """Plain observe-act loop. Subclass to plug in a smarter planner."""

    def __init__(self, model: ModelClient, sandbox: SandboxedTask):
        self.model = model
        self.sandbox = sandbox
        self.messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": sandbox.task.prompt},
        ]
        self.n_tool_calls = 0
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.final_message: str | None = None

    def step(self) -> bool:
        """Take one step. Return True to continue, False if done."""
        reply = self.model.chat(self.messages)
        self.total_prompt_tokens += reply.prompt_tokens or 0
        self.total_completion_tokens += reply.completion_tokens or 0
        self.messages.append({"role": "assistant", "content": reply.content})

        content = (reply.content or "").strip()
        if content.startswith("DONE:") or "```" not in content:
            self.final_message = content
            return False

        # Extract the first fenced bash block as the action.
        cmd = _extract_bash_block(content)
        if not cmd:
            self.final_message = content
            return False

        result = self.sandbox.exec_bash(cmd)
        self.n_tool_calls += 1
        self.messages.append({
            "role": "user",
            "content": (
                f"[tool: bash exit={result['exit_code']}]\n"
                f"stdout:\n{result['stdout']}\n"
                f"stderr:\n{result['stderr']}"
            ),
        })
        return True


def _extract_bash_block(content: str) -> str | None:
    """Pull the first ```bash ... ``` block out of an assistant message."""
    parts = content.split("```")
    for i, part in enumerate(parts):
        if i % 2 == 1:  # inside a fence
            stripped = part.strip()
            if stripped.startswith(("bash", "sh")):
                return stripped.split("\n", 1)[1] if "\n" in stripped else ""
    return None


def run_task(
    task: Task,
    model: ModelClient,
    *,
    run_id: str,
    results_dir: Path,
) -> RolloutResult:
    """Execute one rollout end-to-end."""
    container_name = f"agent-eval-{uuid.uuid4().hex[:10]}"
    sandbox = SandboxedTask(container_name=container_name, task=task)
    trajectory_path = results_dir / "trajectories" / f"{run_id}_{task.id.replace('/', '_')}.jsonl"
    trajectory_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    env_error: str | None = None
    timed_out = False
    passed = False
    loop: AgentLoop | None = None

    try:
        sandbox.setup()
        loop = AgentLoop(model=model, sandbox=sandbox)
        budget = task.max_tool_calls
        deadline = t0 + task.timeout_s
        while loop.n_tool_calls < budget and time.perf_counter() < deadline:
            if not loop.step():
                break
        timed_out = time.perf_counter() >= deadline
        passed = sandbox.grade()
    except subprocess.CalledProcessError as e:
        env_error = f"docker error: {e.stderr or e.stdout or e}"
    finally:
        sandbox.teardown()

    wall = time.perf_counter() - t0

    # Persist trajectory.
    with trajectory_path.open("w") as f:
        for entry in sandbox.trajectory:
            f.write(json.dumps(entry) + "\n")

    rollout = Rollout(
        grader_passed=passed,
        timed_out=timed_out,
        env_error_message=env_error,
        tool_call_log=[e for e in sandbox.trajectory if e.get("tool") != "_grader"],
        final_message=loop.final_message if loop else None,
        n_tool_calls=loop.n_tool_calls if loop else 0,
        max_tool_calls=task.max_tool_calls,
    )
    failure_mode = classify(rollout)

    return RolloutResult(
        task_id=task.id,
        passed=passed,
        failure_mode=failure_mode,
        n_tool_calls=loop.n_tool_calls if loop else 0,
        wall_time_s=wall,
        trajectory_path=trajectory_path,
        prompt_tokens=loop.total_prompt_tokens if loop else None,
        completion_tokens=loop.total_completion_tokens if loop else None,
        env_error=env_error,
    )


def persist(store: ResultsStore, run_id: str, model: str, task: Task, r: RolloutResult) -> None:
    record = RolloutRecord(
        run_id=run_id,
        task_id=task.id,
        model=model,
        tier=task.tier,
        failure_mode=r.failure_mode.value,
        passed=r.passed,
        n_tool_calls=r.n_tool_calls,
        wall_time_s=r.wall_time_s,
        prompt_tokens=r.prompt_tokens,
        completion_tokens=r.completion_tokens,
        trajectory_path=str(r.trajectory_path),
        created_at=now_iso(),
    )
    store.insert(record, extra={"env_error": r.env_error} if r.env_error else None)
