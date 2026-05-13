"""Failure-mode taxonomy and rule-based classifier.

A *rollout* is the full trajectory of one agent run on one task. We tag each
rollout with exactly one failure mode (or `pass`). The order below is the
priority order: the first matching rule wins.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class FailureMode(str, Enum):
    PASS = "pass"
    TIMEOUT = "timeout"
    ENV_ERROR = "env_error"
    TOOL_MISUSE = "tool_misuse"
    HALLUCINATION = "hallucination"
    PLANNING_LOOP = "planning_loop"
    PREMATURE_EXIT = "premature_exit"
    SEMANTIC_ERROR = "semantic_error"


@dataclass
class Rollout:
    """Minimal rollout view consumed by the classifier."""

    grader_passed: bool
    timed_out: bool
    env_error_message: str | None
    tool_call_log: list[dict]   # [{"tool": str, "args": dict, "ok": bool, "stderr": str}, ...]
    final_message: str | None
    n_tool_calls: int
    max_tool_calls: int


# Rules ----------------------------------------------------------------------

def _is_tool_misuse(tool_calls: Iterable[dict]) -> bool:
    """A meaningful share of tool calls were malformed or rejected."""
    calls = list(tool_calls)
    if not calls:
        return False
    bad = sum(1 for c in calls if not c.get("ok"))
    return bad / len(calls) >= 0.3


def _is_hallucination(tool_calls: Iterable[dict]) -> bool:
    """Agent invoked nonexistent commands / paths / APIs."""
    needles = (
        "command not found",
        "no such file or directory",
        "module not found",
        "unknown option",
    )
    for c in tool_calls:
        stderr = (c.get("stderr") or "").lower()
        if any(n in stderr for n in needles):
            return True
    return False


def _is_planning_loop(tool_calls: list[dict], threshold: int = 4) -> bool:
    """Same (tool, args) tuple repeated >= threshold times in a row."""
    last = None
    streak = 1
    for c in tool_calls:
        key = (c.get("tool"), tuple(sorted((c.get("args") or {}).items())))
        if key == last:
            streak += 1
            if streak >= threshold:
                return True
        else:
            streak = 1
            last = key
    return False


def _is_premature_exit(rollout: Rollout) -> bool:
    """Agent claimed completion but grader said no, and didn't exhaust budget."""
    return (
        not rollout.grader_passed
        and rollout.final_message is not None
        and rollout.n_tool_calls < rollout.max_tool_calls * 0.5
    )


# Public API -----------------------------------------------------------------

def classify(rollout: Rollout) -> FailureMode:
    """Return the failure mode for one rollout. First matching rule wins."""
    if rollout.grader_passed:
        return FailureMode.PASS
    if rollout.env_error_message:
        return FailureMode.ENV_ERROR
    if rollout.timed_out:
        return FailureMode.TIMEOUT
    # Hallucination first: a "command not found" is a more specific signal
    # than a generic "tool call failed" rate.
    if _is_hallucination(rollout.tool_call_log):
        return FailureMode.HALLUCINATION
    if _is_tool_misuse(rollout.tool_call_log):
        return FailureMode.TOOL_MISUSE
    if _is_planning_loop(rollout.tool_call_log):
        return FailureMode.PLANNING_LOOP
    if _is_premature_exit(rollout):
        return FailureMode.PREMATURE_EXIT
    return FailureMode.SEMANTIC_ERROR
