# yhwach

**Sandboxed Self-Correcting CLI Coding Agent, Task-Aware OpenRouter Router, and FastMCP Server.**

`yhwach` is an autonomous terminal coding agent built in pure Python (no heavy framework abstractions) that locates bugs, applies surgical AST-verified patches, verifies fixes inside an isolated Docker/local sandbox, and benchmarks itself across 15 backend bug fixtures.

---

## Architecture

```text
                ┌──────────────────────────────────────┐
                │   Typer + Rich CLI  │  FastMCP Server │
                └──────────────────┬───────────────────┘
                                   │
                                   ▼
                ┌──────────────────────────────────────┐
                │      CodingAgent State Machine       │
                │  (Loop Control, Cycle Breaker, IDs)  │
                └──────────────────┬───────────────────┘
                                   │
         ┌─────────────────────────┼─────────────────────────┐
         ▼                         ▼                         ▼
┌──────────────────┐     ┌───────────────────┐     ┌───────────────────┐
│ OpenRouterRouter │     │ Context Compactor │     │ Execution Sandbox │
│ • :free explore  │     │ • Preserves last  │     │ • Docker (--net   │
│ • Paid patch     │     │   2 turns raw     │     │   none, 256m RAM) │
│ • 18 RPM bucket  │     │ • Keeps tool IDs  │     │ • LocalRestricted │
│ • Jitter retries │     │ • 1-line pruning  │     │   fallback+psutil │
└──────────────────┘     └───────────────────┘     └───────────────────┘
```

---

## Key Engineering Features

1. **Surgical Search/Replace Patch Engine (`apply_patch`)**:
   - Uses `<<<<<<< SEARCH / ======= / >>>>>>> REPLACE` blocks instead of fragile unified diffs or full-file rewrites.
   - Preserves Windows `CRLF` (`\r\n`) and Unix `LF` (`\n`) byte-for-byte via `write_bytes()`.
   - Rejects ambiguous multi-location matches (reporting exact line numbers), applies multi-block patches atomically in memory, and validates Python syntax via `ast.parse()` before touching disk.
2. **Path & Sandbox Isolation (`resolve_safe_path`, `DockerBackend`, `LocalRestrictedBackend`)**:
   - Canonicalizes relative/absolute paths and symlinks with `.resolve()` + `.is_relative_to()` to block directory traversal and null-byte injection.
   - Primary runner isolates execution in Docker (`--network none`, `--memory 256m`, `--pids-limit 64`, `PYTHONDONTWRITEBYTECODE=1`) and forcefully removes timed-out containers (`docker rm -f`).
   - Automatic Windows/non-Docker fallback (`LocalRestrictedBackend`) uses `shell=False`, command allowlists, stripped environment variables (hiding `OPENROUTER_API_KEY`), and `psutil` process-tree termination.
3. **Resilient Task-Aware OpenRouter Router**:
   - Routes exploration turns to `:free` OpenRouter models (`$0.00`) and escalates debugging/patching turns to frontier models.
   - Protects `:free` 20 RPM caps using a client-side `TokenBucketRateLimiter` (18 RPM), Full Jitter exponential backoff on `429`, fallback cascades across models, and regex extraction for raw JSON tool outputs.
4. **Tool-Safe Context Compaction & Cycle Detection**:
   - Condenses verbose older tool logs while keeping the system prompt, task, last 2 turns, and every `tool_call_id` link intact.
   - Hashes `(tool_name, args)` per turn to detect stuck repeat loops and inject corrective nudges.
5. **Dual Interfaces (`Typer` CLI + `FastMCP`)**:
   - `yhwach fix` for autonomous terminal bug resolution with live turn & cost telemetry.
   - `yhwach mcp` to expose the 4 sandboxed codebase tools (`search_code`, `read_file`, `apply_patch`, `run_command`) to Cursor or Claude Desktop.
6. **Anti-Cheat 15-Bug Eval Harness (`evals/`)**:
   - Benchmarks pass rate, average turns, and average USD cost across 15 backend/systems Python bug fixtures (`TokenBucket`, `LRUCache`, `CircuitBreaker`, `deep_merge`, `semver`, `topological sort`, etc.), restoring untouched `tests/` before final grading.

---

## Quickstart

```bash
# Clone and install with uv
git clone https://github.com/deeep8008/Yhwach.git
cd Yhwach
uv sync

# Configure OpenRouter API key
cp .env.example .env
# Edit .env and set OPENROUTER_API_KEY=...

# Check environment, sandbox backend, and routing chains
uv run yhwach check

# Fix a bug autonomously
uv run yhwach fix "tests/test_cart.py fails on 0% discount" --repo /path/to/repo

# Start an interactive multi-turn terminal chat (with codebase tools)
uv run yhwach chat --repo /path/to/repo

# Start FastMCP stdio server
uv run yhwach mcp --repo /path/to/repo
```

---

## Benchmark Results (15 Backend & Systems Bug Fixtures)

Measured live via `uv run python -m evals.harness --local --out evals/results.json` (with untouched `tests/` restored before final grading):

| Metric | Observed Result |
| :--- | :--- |
| **Bugs Resolved** | **15 / 15 (100.0%)** |
| **Average Turns per Fix** | **4.53 turns** |
| **Average Cost per Fix** | **$0.00443** |
| **Total Benchmark Spend (15 bugs)** | **$0.06638** |

Full per-fixture telemetry is recorded in [`evals/results.json`](evals/results.json).

---

## Running Tests & Benchmarks

```bash
# Run full unit + fixture verification suite (56 tests)
uv run pytest -v

# Run live benchmark across all 15 bug fixtures (requires OPENROUTER_API_KEY in .env)
uv run python -m evals.harness --local --out evals/results.json
```

---

## Project Structure

```text
Yhwach/
├── .github/workflows/ci.yml       # Automated pytest CI via uv
├── docker/Dockerfile.sandbox      # Minimal non-root Python 3.12 + pytest sandbox
├── evals/
│   ├── fixtures/                  # 15 realistic backend/systems bug fixtures
│   ├── harness.py                 # Isolated evaluator with anti-cheat test restore
│   └── metrics.py                 # Pass rate, turns, and cost aggregation
├── src/yhwach/
│   ├── agent.py                   # Autonomous loop, routing escalation, cycle detector
│   ├── state.py                   # AgentConfig, StepEvent, AgentRunResult
│   ├── context/compactor.py       # Tool-safe conversation compaction
│   ├── router/                    # OpenRouter client, token bucket, pricing, router
│   ├── sandbox/                   # ExecutionBackend, DockerBackend, LocalRestrictedBackend
│   ├── tools/                     # base, file_reader, code_search, patcher, runner, registry
│   └── interfaces/                # Typer CLI & FastMCP server
├── tests/                         # Unit & integration test suites
└── pyproject.toml
```
