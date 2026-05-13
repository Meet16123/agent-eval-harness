"""`agent-eval` CLI."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from .models import ModelClient
from .runner import persist, run_task
from .storage import ResultsStore
from .tasks import discover_tasks, load_task

console = Console()
DEFAULT_TASKS_DIR = Path("tasks")
DEFAULT_RESULTS_DIR = Path("results")


@click.group()
def main() -> None:
    """LLM agent evaluation harness."""


@main.command("run")
@click.option("--model", required=True, help="LiteLLM model string, e.g. anthropic/claude-sonnet-4-6")
@click.option("--tier", type=click.Choice(["easy", "medium", "adversarial"]), default=None)
@click.option("--task", "task_path", default=None, help="Run a single task by path under tasks/")
@click.option("--tasks-dir", type=click.Path(path_type=Path), default=DEFAULT_TASKS_DIR)
@click.option("--results-dir", type=click.Path(path_type=Path), default=DEFAULT_RESULTS_DIR)
def run_cmd(model: str, tier: str | None, task_path: str | None, tasks_dir: Path, results_dir: Path) -> None:
    """Run evaluation against a model."""
    results_dir.mkdir(parents=True, exist_ok=True)
    store = ResultsStore(results_dir / "results.db")
    client = ModelClient(model=model)
    run_id = uuid.uuid4().hex[:10]

    if task_path:
        tasks = [load_task(tasks_dir / task_path)]
    else:
        tasks = discover_tasks(tasks_dir, tier=tier)  # type: ignore[arg-type]

    if not tasks:
        console.print("[yellow]No tasks found.[/yellow]")
        sys.exit(1)

    console.print(f"[bold]Run {run_id}[/bold]  model={model}  tasks={len(tasks)}")

    table = Table(title=f"Results — run {run_id}")
    table.add_column("Task")
    table.add_column("Pass")
    table.add_column("Failure mode")
    table.add_column("Tool calls", justify="right")
    table.add_column("Wall (s)", justify="right")

    for task in tasks:
        console.print(f"  → {task.id}")
        r = run_task(task=task, model=client, run_id=run_id, results_dir=results_dir)
        persist(store, run_id, model, task, r)
        table.add_row(
            task.id,
            "✓" if r.passed else "✗",
            r.failure_mode.value,
            str(r.n_tool_calls),
            f"{r.wall_time_s:.1f}",
        )

    console.print(table)
    console.print(f"\n[dim]DB: {results_dir / 'results.db'}[/dim]")


@main.command("compare")
@click.option("--models", required=True, multiple=True, help="Two or more model strings.")
@click.option("--tier", type=click.Choice(["easy", "medium", "adversarial"]), default=None)
@click.option("--tasks-dir", type=click.Path(path_type=Path), default=DEFAULT_TASKS_DIR)
@click.option("--results-dir", type=click.Path(path_type=Path), default=DEFAULT_RESULTS_DIR)
def compare_cmd(models: tuple[str, ...], tier: str | None, tasks_dir: Path, results_dir: Path) -> None:
    """Run the same task set against multiple models."""
    if len(models) < 2:
        raise click.UsageError("Pass --models at least twice.")
    for m in models:
        console.rule(f"[bold]{m}[/bold]")
        ctx = click.get_current_context()
        ctx.invoke(
            run_cmd,
            model=m,
            tier=tier,
            task_path=None,
            tasks_dir=tasks_dir,
            results_dir=results_dir,
        )


if __name__ == "__main__":
    main()
