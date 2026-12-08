"""Isolated pytest evaluation harness with anti-cheat test restoration."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import shutil
import tempfile
import threading
import time
from typing import Callable

from rich.console import Console

from evals.metrics import BenchmarkReport, FixtureEvalResult, aggregate_results, render_report
from yhwach.agent import CodingAgent
from yhwach.router.client import OpenRouterClient
from yhwach.router.rate_limiter import TokenBucketRateLimiter
from yhwach.router.router import ModelRouter, resolve_model_choice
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
    model: str | None = None,
    workers: int = 1,
    out_path: Path | None = None,
    agent_factory: Callable[[], CodingAgent] | None = None,
) -> BenchmarkReport:
    """Run all discovered bug fixtures and return aggregated benchmark metrics."""
    fixtures = discover_fixtures(fixtures_dir)
    if limit is not None:
        fixtures = fixtures[:limit]

    backend: ExecutionBackend = (
        LocalRestrictedBackend() if local_only else select_backend()
    )
    pinned_model = resolve_model_choice(model) if model is not None else None
    shared_dead_models: set[str] = set()
    shared_free_limiter = TokenBucketRateLimiter()
    io_lock = threading.Lock()

    def _default_factory() -> CodingAgent:
        client = OpenRouterClient(
            router=ModelRouter(pinned_model=pinned_model),
            free_rate_limiter=shared_free_limiter,
        )
        client._dead_models = shared_dead_models
        cfg = AgentConfig(
            max_turns=max_turns,
            max_cost_usd=max_cost_per_bug,
            free_only=free_only,
        )
        return CodingAgent(client=client, config=cfg, backend=backend)

    factory = agent_factory or _default_factory
    results_by_id: dict[str, FixtureEvalResult] = {}
    console = Console()

    def _run_one(idx: int, fixture: Path) -> FixtureEvalResult:
        try:
            res = evaluate_fixture(fixture, agent_factory=factory, backend=backend)
        except Exception as exc:
            res = FixtureEvalResult(
                fixture_id=fixture.name,
                passed=False,
                turns_used=0,
                cost_usd=0.0,
                duration_sec=0.0,
                stop_reason=f"error: {type(exc).__name__}",
            )
        with io_lock:
            results_by_id[fixture.name] = res
            badge = "[green]PASS[/green]" if res.passed else "[red]FAIL[/red]"
            console.print(
                f"[{len(results_by_id)}/{len(fixtures)}] {fixture.name} -> {badge} "
                f"({res.turns_used} turns, ${res.cost_usd:.5f}, {res.duration_sec:.1f}s)"
            )
            if out_path is not None:
                ordered = [results_by_id[f.name] for f in fixtures if f.name in results_by_id]
                out_path.write_text(aggregate_results(ordered).model_dump_json(indent=2), encoding="utf-8")
        return res

    pool_size = max(1, workers)
    if pool_size == 1:
        for idx, fixture in enumerate(fixtures, start=1):
            _run_one(idx, fixture)
    else:
        with ThreadPoolExecutor(max_workers=pool_size) as pool:
            futures = [pool.submit(_run_one, idx, fx) for idx, fx in enumerate(fixtures, start=1)]
            for fut in as_completed(futures):
                fut.result()

    ordered_results = [results_by_id[f.name] for f in fixtures]
    return aggregate_results(ordered_results)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run yhwach benchmark across Python bug fixtures.")
    parser.add_argument("--limit", type=int, default=None, help="Run only the first N fixtures.")
    parser.add_argument("--free-only", action="store_true", help="Use only :free OpenRouter models.")
    parser.add_argument("--model", "-m", type=str, default=None, help="Optional model alias or ID.")
    parser.add_argument("--workers", "-w", type=int, default=1, help="Parallel worker threads.")
    parser.add_argument("--local", action="store_true", help="Force LocalRestrictedBackend.")
    parser.add_argument("--max-turns", type=int, default=10, help="Max turns per bug.")
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")
    args = parser.parse_args()

    report = run_benchmark(
        limit=args.limit,
        free_only=args.free_only,
        local_only=args.local,
        max_turns=args.max_turns,
        model=args.model,
        workers=args.workers,
        out_path=args.out,
    )
    render_report(report)

    if args.out is not None:
        args.out.write_text(report.model_dump_json(indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
