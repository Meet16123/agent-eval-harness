"""Tests for the failure-mode classifier. These run in CI without Docker."""
from __future__ import annotations

from agent_eval.failure_modes import FailureMode, Rollout, classify


def _rollout(**kw) -> Rollout:
    defaults = dict(
        grader_passed=False,
        timed_out=False,
        env_error_message=None,
        tool_call_log=[],
        final_message=None,
        n_tool_calls=0,
        max_tool_calls=30,
    )
    defaults.update(kw)
    return Rollout(**defaults)


def test_pass_short_circuits() -> None:
    assert classify(_rollout(grader_passed=True)) == FailureMode.PASS


def test_env_error_beats_timeout() -> None:
    r = _rollout(env_error_message="docker: image not found", timed_out=True)
    assert classify(r) == FailureMode.ENV_ERROR


def test_timeout() -> None:
    r = _rollout(timed_out=True, n_tool_calls=30)
    assert classify(r) == FailureMode.TIMEOUT


def test_tool_misuse_threshold() -> None:
    calls = [{"tool": "bash", "args": {}, "ok": False, "stderr": "bad args"}] * 4 + \
            [{"tool": "bash", "args": {}, "ok": True, "stderr": ""}] * 6
    r = _rollout(tool_call_log=calls, n_tool_calls=10)
    assert classify(r) == FailureMode.TOOL_MISUSE


def test_hallucination_detected_from_stderr() -> None:
    calls = [
        {"tool": "bash", "args": {}, "ok": False, "stderr": "bash: foobarbaz: command not found"}
    ]
    r = _rollout(tool_call_log=calls, n_tool_calls=1)
    assert classify(r) == FailureMode.HALLUCINATION


def test_planning_loop() -> None:
    same = {"tool": "bash", "args": {"command": "ls"}, "ok": True, "stderr": ""}
    r = _rollout(tool_call_log=[same] * 5, n_tool_calls=5)
    assert classify(r) == FailureMode.PLANNING_LOOP


def test_premature_exit() -> None:
    r = _rollout(final_message="DONE: I think it's done.", n_tool_calls=3, max_tool_calls=30)
    assert classify(r) == FailureMode.PREMATURE_EXIT


def test_semantic_error_is_fallback() -> None:
    # Used budget, no other signals.
    r = _rollout(n_tool_calls=28, max_tool_calls=30, final_message="DONE: final answer")
    assert classify(r) == FailureMode.SEMANTIC_ERROR
