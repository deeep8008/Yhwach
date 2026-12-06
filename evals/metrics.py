"""Benchmark metrics calculation and Rich scoreboard rendering."""

from pydantic import BaseModel
from rich.console import Console
from rich.table import Table


class FixtureEvalResult(BaseModel):
    """Benchmark outcome for one bug fixture."""

    fixture_id: str
    passed: bool
    turns_used: int
    cost_usd: float
    duration_sec: float
    stop_reason: str


class BenchmarkReport(BaseModel):
    """Aggregated evaluation summary across all benchmarked fixtures."""

    total_fixtures: int
    passed_count: int
    pass_rate_pct: float
    avg_turns: float
    avg_cost_usd: float
    total_cost_usd: float
    results: list[FixtureEvalResult]


def aggregate_results(results: list[FixtureEvalResult]) -> BenchmarkReport:
    """Compute pass rate, average turns, and average/total cost across fixtures."""
    total = len(results)
    if total == 0:
        return BenchmarkReport(
            total_fixtures=0,
            passed_count=0,
            pass_rate_pct=0.0,
            avg_turns=0.0,
            avg_cost_usd=0.0,
            total_cost_usd=0.0,
            results=[],
        )

    passed_count = sum(1 for r in results if r.passed)
    total_turns = sum(r.turns_used for r in results)
    total_cost = sum(r.cost_usd for r in results)

    return BenchmarkReport(
        total_fixtures=total,
        passed_count=passed_count,
        pass_rate_pct=round((passed_count / total) * 100.0, 2),
        avg_turns=round(total_turns / total, 2),
        avg_cost_usd=round(total_cost / total, 6),
        total_cost_usd=round(total_cost, 6),
        results=results,
    )


def render_report(report: BenchmarkReport, console: Console | None = None) -> None:
    """Print a Rich scoreboard table of benchmark results."""
    out = console or Console()
    table = Table(title="yhwach Evaluation Benchmark")
    table.add_column("Fixture", style="bold cyan")
    table.add_column("Status")
    table.add_column("Turns", justify="right")
    table.add_column("Cost ($)", justify="right")
    table.add_column("Time (s)", justify="right")
    table.add_column("Stop Reason")

    for r in report.results:
        status = "[green]PASS[/green]" if r.passed else "[red]FAIL[/red]"
        table.add_row(
            r.fixture_id,
            status,
            str(r.turns_used),
            f"${r.cost_usd:.5f}",
            f"{r.duration_sec:.2f}",
            r.stop_reason,
        )

    out.print(table)
    out.print(
        f"[bold]Summary:[/bold] {report.passed_count}/{report.total_fixtures} passed "
        f"([cyan]{report.pass_rate_pct:.1f}%[/cyan]) | "
        f"Avg Turns: {report.avg_turns:.2f} | "
        f"Avg Cost: ${report.avg_cost_usd:.5f} | "
        f"Total Cost: ${report.total_cost_usd:.5f}"
    )
