"""Task spec parsing and discovery."""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

Tier = Literal["easy", "medium", "adversarial"]


class Task(BaseModel):
    """A single evaluation task loaded from disk."""

    id: str
    title: str
    tier: Tier
    timeout_s: int = Field(default=120, ge=1, le=3600)
    max_tool_calls: int = Field(default=30, ge=1, le=500)
    prompt: str
    tools: list[str] = Field(default_factory=lambda: ["bash", "file_read", "file_write"])
    tags: list[str] = Field(default_factory=list)

    # Resolved at load time, not stored in the YAML.
    path: Path

    @property
    def setup_script(self) -> Path:
        return self.path / "setup.sh"

    @property
    def grade_script(self) -> Path:
        return self.path / "grade.py"

    def validate_layout(self) -> None:
        """Ensure required files exist; raise otherwise."""
        for f in (self.setup_script, self.grade_script):
            if not f.exists():
                raise FileNotFoundError(f"Task {self.id} missing required file: {f.name}")


def load_task(task_dir: Path) -> Task:
    """Load a single task from its directory."""
    yaml_path = task_dir / "task.yaml"
    if not yaml_path.exists():
        raise FileNotFoundError(f"No task.yaml in {task_dir}")
    data = yaml.safe_load(yaml_path.read_text())
    task = Task(path=task_dir, **data)
    task.validate_layout()
    return task


def discover_tasks(tasks_root: Path, tier: Tier | None = None) -> list[Task]:
    """Recursively discover all task directories under tasks_root.

    A task directory is one that contains a task.yaml file.
    """
    tasks: list[Task] = []
    for yaml_path in sorted(tasks_root.rglob("task.yaml")):
        task = load_task(yaml_path.parent)
        if tier is None or task.tier == tier:
            tasks.append(task)
    return tasks
