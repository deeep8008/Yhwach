"""Isolated pytest evaluation harness with anti-cheat test restoration."""

import argparse
from pathlib import Path
import shutil
import tempfile
import time
from typing import Callable

from rich.console import Console

from evals.metrics import BenchmarkReport, FixtureEvalResult, aggregate_results, render_report
from yhwach.agent import CodingAgent
from yhwach.router.client import OpenRouterClient
from yhwach.sandbox.base import ExecutionBackend
from yhwach.sandbox.local_backend import LocalRestrictedBackend
from yhwach.state import AgentConfig
from yhwach.tools.runner import select_backend

DEFAULT_FIXTURES_DIR = Path(__file__).parent / "fixtures"


def discover_fixtures(fixtures_dir: Path = DEFAULT_FIXTURES_DIR) -> list[Path]:
    """Return sorted bug fixture directories containing problem.md, src/, and tests/."""
    if not fixtures_dir.exists():
        return []
    return sorted(
        d
        for d in fixtures_dir.iterdir()
        if d.is_dir() and (d / "problem.md").exists() and (d / "tests").is_dir()
    )


def verify_fixture_tests(repo_dir: Path, backend: ExecutionBackend) -> bool:
    """Run pytest independently in `repo_dir` and return True iff exit_code == 0."""
    res = backend.run("python -m pytest -q", repo_root=repo_dir, timeout=20.0)
    return (not res.timed_out) and (res.exit_code == 0)


def evaluate_fixture(
    fixture_dir: Path,
    agent_factory: Callable[[], CodingAgent],
    backend: ExecutionBackend,
) -> FixtureEvalResult:
    """Copy `fixture_dir` to a clean temp workspace, run agent, and verify tests independently.

    Restores the original `tests/` folder before final grading so an agent
    cannot pass by deleting or weakening assertions.
    """
    problem = (fixture_dir / "problem.md").read_text(encoding="utf-8").strip()
    start_time = time.monotonic()

    with tempfile.TemporaryDirectory(prefix=f"yhwach_eval_{fixture_dir.name}_") as tmp_str:
        work_dir = Path(tmp_str) / fixture_dir.name
        shutil.copytree(fixture_dir, work_dir)

        agent = agent_factory()
        run_res = agent.run(work_dir, problem)

        # Anti-cheat: restore original untouched tests before final grading.
        shutil.rmtree(work_dir / "tests")
        shutil.copytree(fixture_dir / "tests", work_dir / "tests")

        passed = verify_fixture_tests(work_dir, backend)

    elapsed = round(time.monotonic() - start_time, 2)
    return FixtureEvalResult(
        fixture_id=fixture_dir.name,
        passed=passed,
        turns_used=run_res.turns_used,
        cost_usd=run_res.total_cost_usd,
        duration_sec=elapsed,
        stop_reason=run_res.stop_reason,
    )


def run_benchmark(
    fixtures_dir: Path = DEFAULT_FIXTURES_DIR,
    limit: int | None = None,
    free_only: bool = False,
    local_only: bool = False,
    max_turns: int = 10,
    max_cost_per_bug: float = 0.05,
    agent_factory: Callable[[], CodingAgent] | None = None,
) -> BenchmarkReport:
    """Run all discovered bug fixtures and return aggregated benchmark metrics."""
    fixtures = discover_fixtures(fixtures_dir)
    if limit is not None:
        fixtures = fixtures[:limit]

    backend: ExecutionBackend = (
        LocalRestrictedBackend() if local_only else select_backend()
    )

    def _default_factory() -> CodingAgent:
        client = OpenRouterClient()
        cfg = AgentConfig(
            max_turns=max_turns,
            max_cost_usd=max_cost_per_bug,
            free_only=free_only,
        )
        return CodingAgent(client=client, config=cfg, backend=backend)

    factory = agent_factory or _default_factory
    results: list[FixtureEvalResult] = []
    console = Console()

    for idx, fixture in enumerate(fixtures, start=1):
        console.print(f"[dim][{idx}/{len(fixtures)}] Running {fixture.name}...[/dim]")
        res = evaluate_fixture(fixture, agent_factory=factory, backend=backend)
        badge = "[green]PASS[/green]" if res.passed else "[red]FAIL[/red]"
        console.print(f"  -> {badge} ({res.turns_used} turns, ${res.cost_usd:.5f})")
        results.append(res)

    return aggregate_results(results)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run yhwach benchmark across Python bug fixtures.")
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N fixtures.")
    parser.add_argument("--free-only", action="store_true", help="Use only :free OpenRouter models.")
    parser.add_argument("--local", action="store_true", help="Force LocalRestrictedBackend.")
    parser.add_argument("--max-turns", type=int, default=10, help="Max turns per bug.")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")
    args = parser.parse_args()

    report = run_benchmark(
        limit=args.limit,
        free_only=args.free_only,
        local_only=args.local,
        max_turns=args.max_turns,
    )
    render_report(report)

    if args.out is not None:
        args.out.write_text(report.model_dump_json(indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
