# yhwach

**Autonomous CLI Coding Agent, Task-Aware Model Router, and FastMCP Server.**

`yhwach` finds bugs in your codebase, edits or creates files safely, runs tests in a sandbox to verify its own fixes, and works out of the box via PyPI (`uvx yhwach`) or inside Cursor / Claude Desktop via MCP.

---

## Quickstart (Zero Setup)

Requires Python (`uv`) and an [OpenRouter](https://openrouter.ai/) API key. Works with **`$0.00` free models** (`--free-only`) or paid models (`deepseek`, `openai`, `gemini`, `claude`, `sonar`).

```powershell
# 1. Open your project folder
cd path\to\your-project

# 2. Run a one-off autonomous fix (prompts once for your OpenRouter key & saves to ~/.yhwach/.env)
uvx yhwach fix "Fix all failing tests"

# Free ($0.00) mode:
uvx yhwach fix "Fix all failing tests" --free-only

# Or pick a specific model (-m deepseek, openai, hydrogen, carbon, claude, nemotron):
uvx yhwach fix "Fix all failing tests" -m deepseek

# View or change your saved API key anytime:
uvx yhwach key
```

### Interactive Chat (`chat`)
```powershell
uvx yhwach chat
```
* Pick a model on startup (`0` = auto, `1` = free nemotron, `3` = deepseek, `4` = openai, `5` = online web search, `6` = perplexity sonar, `9` = gemini hydrogen, `10` = carbon, or any OpenRouter model ID).
* Ask questions, request bug fixes, or create new files—replies render as clean terminal Markdown with live cost tracking.
* Chat commands: `/model` (switch model mid-chat), `/key` (change API key), `/cost`, `/clear`, and `exit` (return to terminal).

> **Prefer installing once?** Run `uv tool install yhwach` (or `pip install yhwach`), then use `yhwach fix "..."`, `yhwach chat`, `yhwach check`, and `yhwach mcp` directly.

*(Docker Desktop is used automatically when running; otherwise `yhwach` automatically falls back to a restricted local subprocess. Pass `--local` anytime to skip Docker.)*

---

## Benchmark Results (50 Backend & Algorithms Bug Fixtures)

Measured live via `uv run python -m evals.harness --workers 4 --local --out evals/results.json` (original `tests/` are restored before final grading so the agent cannot cheat by modifying tests):

### 50-Bug Benchmark (`auto` routing: `:free` explore -> `deepseek/deepseek-chat` patch)

| Metric | Observed Result |
| :--- | :--- |
| **Bugs Resolved** | **45 / 50 (90.0%)** |
| **Average Turns per Fix** | **4.48 turns** |
| **Average Cost per Fix** | **$0.00382** |
| **Total Spend (50 bugs)** | **$0.19098** |

### Cost vs. Accuracy Comparison (15 Core Bug Fixtures)

| Routing Mode | Bugs Resolved | Avg Turns | Avg Cost / Fix | Total Cost |
| :--- | :--- | :--- | :--- | :--- |
| `--free-only` (`nemotron:free`) | **12 / 15 (80.0%)** | 8.87 turns | **$0.00000** | **$0.00000** |
| `auto` (`nemotron:free` -> `deepseek`) | **15 / 15 (100.0%)** | 4.53 turns | $0.00443 | $0.06638 |

Full per-fixture telemetry is saved in [`evals/results.json`](evals/results.json) (50-bug `auto` run) and [`evals/results_free_15.json`](evals/results_free_15.json) (15-bug `--free-only` run).

---

## How It Works (Architecture)

```text
                ┌──────────────────────────────────────┐
                │   Typer + Rich CLI  │  FastMCP Server │
                └──────────────────┬───────────────────┘
                                   │
                                   ▼
                ┌──────────────────────────────────────┐
                │      CodingAgent State Machine       │
                │  (5 Tools, Loop Guard, Anti-Bailout) │
                └──────────────────┬───────────────────┘
                                   │
         ┌─────────────────────────┼─────────────────────────┐
         ▼                         ▼                         ▼
┌──────────────────┐     ┌───────────────────┐     ┌───────────────────┐
│ OpenRouterRouter │     │ Context Compactor │     │ Execution Sandbox │
│ • :free explore  │     │ • Preserves last  │     │ • Docker (--net   │
│ • Smart patch    │     │   2 turns raw     │     │   none, 256m RAM) │
│ • 18 RPM bucket  │     │ • Keeps tool IDs  │     │ • LocalRestricted │
│ • Jitter + skip  │     │ • 1-line pruning  │     │   fallback+psutil │
└──────────────────┘     └───────────────────┘     └───────────────────┘
```

### Core Engineering Highlights

1. **Safe File Editing & Creation (`apply_patch`, `write_file`)**:
   - Applies atomic Search/Replace blocks (preserving `CRLF`/`LF` line endings) or creates new files cleanly.
   - Blocks directory escapes (`resolve_safe_path`), rejects ambiguous matches, and validates Python syntax with `ast.parse()` before writing to disk.
2. **Sandboxed Test Execution (`run_command`)**:
   - Runs tests/linters inside Docker (`--network none`, `--memory 256m`, `--pids-limit 64`) or falls back to a restricted subprocess with `shell=False`, command allowlists, stripped secrets (`OPENROUTER_API_KEY` hidden), and `psutil` process-tree cleanup on timeout.
3. **Cost-Aware Routing & Resilience**:
   - Automatically uses `:free` models for initial exploration and escalates to stronger coding models for patching—or pins any user-chosen model (`--model` / `/model`).
   - Built-in `TokenBucketRateLimiter` (18 RPM), Full Jitter retries, session dead-model memory (skips failing models on later turns), and automatic toolless fallback for search-only models like `perplexity/sonar`.
4. **Tool-Safe Context & Loop Protection**:
   - Compacts verbose older tool outputs past `12,000` tokens while keeping recent turns and `tool_call_id` pairings valid.
   - Hashes tool calls per turn to break infinite loops and nudges against unverified early stops.
5. **FastMCP Integration (`yhwach mcp`)**:
   - Exposes all 5 sandboxed tools (`search_code`, `read_file`, `apply_patch`, `write_file`, `run_command`) over stdio for Cursor and Claude Desktop.
6. **Anti-Cheat Eval Harness (`evals/`)**:
   - Benchmarks pass rate, turns, and cost across 50 backend & algorithmic bug fixtures while restoring untouched `tests/` before grading.

---

## Local Development & Tests

```bash
git clone https://github.com/deeep8008/Yhwach-Autonomous-CLI-Coding-Agent-Docker-Sandbox.git
cd Yhwach-Autonomous-CLI-Coding-Agent-Docker-Sandbox
uv sync

# Run unit & integration test suite (73 tests)
uv run pytest -v

# Run live 50-bug benchmark (requires OPENROUTER_API_KEY)
uv run python -m evals.harness --workers 4 --local --out evals/results.json
```

---

## Project Structure

```text
Yhwach/
├── .github/workflows/ci.yml       # Automated pytest CI via uv
├── docker/Dockerfile.sandbox      # Minimal non-root Python 3.12 + pytest sandbox
├── evals/
│   ├── fixtures/                  # 50 realistic backend & systems bug fixtures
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
