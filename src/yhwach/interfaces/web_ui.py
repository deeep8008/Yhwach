"""Local Starlette Web Studio server for `yhwach ui`."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import queue
import threading
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, StreamingResponse
from starlette.routing import Route

from yhwach import __version__
from yhwach.agent import CodingAgent, _list_repo_files
from yhwach.router.client import (
    ENV_KEY_NAME,
    OpenRouterClient,
    load_api_keys,
    mask_api_key,
    save_api_key,
)
from yhwach.router.router import MODEL_PRESETS, resolve_model_choice
from yhwach.sandbox.docker_backend import is_docker_available
from yhwach.sandbox.local_backend import LocalRestrictedBackend
from yhwach.state import AgentConfig, StepEvent
from yhwach.tools.base import PathTraversalError, resolve_safe_path
from yhwach.tools.patcher import write_file
from yhwach.tools.runner import run_command

STUDIO_HTML_PATH = Path(__file__).with_name("studio.html")


class StudioSession:
    """Thread-safe per-server session holding shared chat history, model, and cost state."""

    def __init__(
        self,
        repo_root: Path,
        local: bool = False,
        initial_model: str | None = None,
        client: OpenRouterClient | None = None,
    ) -> None:
        self.repo_root = repo_root.resolve()
        self.local = local
        self.backend = LocalRestrictedBackend() if local else None
        self.pinned_model: str | None = (
            resolve_model_choice(initial_model) if initial_model else None
        )
        self.history: list[dict[str, Any]] = []
        self._client: OpenRouterClient | None = client
        self._lock = threading.Lock()
        load_api_keys()

    def get_client(self) -> OpenRouterClient | None:
        """Lazily initialize OpenRouterClient once an API key exists."""
        if self._client is None:
            load_api_keys()
            if not os.environ.get(ENV_KEY_NAME):
                return None
            self._client = OpenRouterClient()
            self._client.set_model(self.pinned_model)
        return self._client

    def set_model(self, choice: str) -> str:
        resolved = resolve_model_choice(choice)
        self.pinned_model = resolved
        if self._client is not None:
            self._client.set_model(resolved)
        return resolved or "auto"

    def update_key(self, raw_key: str) -> str:
        save_api_key(raw_key)
        if self._client is not None:
            self._client.update_api_key(raw_key)
        else:
            self._client = OpenRouterClient()
            self._client.set_model(self.pinned_model)
        return mask_api_key(raw_key)

    def snapshot_state(self) -> dict[str, Any]:
        load_api_keys()
        current_key = os.environ.get(ENV_KEY_NAME, "")
        client = self._client
        total_cost = client.cost_tracker.total_cost_usd if client else 0.0
        calls_by_model = dict(client.cost_tracker.calls_by_model) if client else {}
        backend_label = (
            "local"
            if self.local or not is_docker_available()
            else "docker"
        )
        return {
            "version": __version__,
            "repo": str(self.repo_root),
            "repo_name": self.repo_root.name or str(self.repo_root),
            "files": _list_repo_files(self.repo_root, max_files=200),
            "models": [
                {"alias": alias, "id": model_id, "notes": notes}
                for alias, model_id, notes in MODEL_PRESETS
            ],
            "active_model": self.pinned_model or "auto",
            "has_key": bool(current_key),
            "masked_key": mask_api_key(current_key) if current_key else None,
            "backend": backend_label,
            "total_cost_usd": total_cost,
            "calls_by_model": calls_by_model,
        }


def create_web_app(
    repo_root: Path,
    local: bool = False,
    initial_model: str | None = None,
    client: OpenRouterClient | None = None,
) -> Starlette:
    """Create the local Starlette Web Studio app bound strictly to `repo_root`."""
    session = StudioSession(
        repo_root=repo_root,
        local=local,
        initial_model=initial_model,
        client=client,
    )

    async def index(_: Request) -> HTMLResponse:
        html = STUDIO_HTML_PATH.read_text(encoding="utf-8")
        return HTMLResponse(html)

    async def get_state(_: Request) -> JSONResponse:
        return JSONResponse(session.snapshot_state())

    async def read_repo_file(request: Request) -> JSONResponse:
        rel_path = request.query_params.get("path", "").strip()
        if not rel_path:
            return JSONResponse({"error": "Query param 'path' is required."}, status_code=400)
        try:
            target = resolve_safe_path(session.repo_root, rel_path)
        except PathTraversalError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
        if not target.is_file():
            return JSONResponse({"error": f"File not found: '{rel_path}'."}, status_code=404)

        raw = target.read_bytes()
        if b"\x00" in raw[:8192]:
            return JSONResponse({"error": f"Binary file cannot be edited: '{rel_path}'."}, status_code=400)
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError:
            return JSONResponse({"error": f"Non-UTF-8 file: '{rel_path}'."}, status_code=400)

        return JSONResponse({"path": rel_path, "content": content})

    async def save_repo_file(request: Request) -> JSONResponse:
        payload = await request.json()
        rel_path = str(payload.get("path", "")).strip()
        content = str(payload.get("content", ""))
        result = write_file(session.repo_root, rel_path, content, overwrite=True)
        status = 200 if result.success else 400
        return JSONResponse(
            {
                "success": result.success,
                "output": result.output,
                "error": result.error,
                "files": _list_repo_files(session.repo_root, max_files=200),
            },
            status_code=status,
        )

    async def run_sandbox_cmd(request: Request) -> JSONResponse:
        payload = await request.json()
        command = str(payload.get("command", "pytest -v")).strip() or "pytest -v"
        res = await asyncio.to_thread(
            run_command,
            session.repo_root,
            command,
            30.0,
            session.backend,
        )
        passed = res.success and "exit_code=0" in res.output
        return JSONResponse(
            {
                "success": res.success,
                "passed": passed,
                "output": res.output,
                "error": res.error,
                "command": command,
            }
        )

    async def set_model(request: Request) -> JSONResponse:
        payload = await request.json()
        choice = str(payload.get("model", "auto"))
        active = session.set_model(choice)
        return JSONResponse({"active_model": active})

    async def set_key(request: Request) -> JSONResponse:
        payload = await request.json()
        raw_key = str(payload.get("api_key", "")).strip()
        if not raw_key:
            return JSONResponse({"error": "API key cannot be empty."}, status_code=400)
        masked = session.update_key(raw_key)
        return JSONResponse({"has_key": True, "masked_key": masked})

    async def clear_chat(_: Request) -> JSONResponse:
        with session._lock:
            session.history.clear()
        return JSONResponse({"cleared": True})

    async def stream_chat(request: Request) -> StreamingResponse | JSONResponse:
        payload = await request.json()
        message = str(payload.get("message", "")).strip()
        free_only = bool(payload.get("free_only", False))
        model_choice = payload.get("model")
        if model_choice is not None:
            session.set_model(str(model_choice))

        if not message:
            return JSONResponse({"error": "Message cannot be empty."}, status_code=400)

        client = session.get_client()
        if client is None:
            return JSONResponse(
                {"error": "Missing OPENROUTER_API_KEY. Set your key in the top bar first."},
                status_code=401,
            )

        events: queue.Queue[dict[str, Any] | None] = queue.Queue()

        def worker() -> None:
            def on_step(ev: StepEvent) -> None:
                events.put(
                    {
                        "type": "step",
                        "turn": ev.turn,
                        "task_type": ev.task_type.value,
                        "model_used": ev.model_used,
                        "tool_calls": ev.tool_calls,
                        "cost_usd": ev.cost_usd,
                    }
                )

            try:
                with session._lock:
                    agent = CodingAgent(
                        client=client,
                        config=AgentConfig(free_only=free_only),
                        backend=session.backend,
                    )
                    res = agent.run(
                        session.repo_root,
                        message,
                        on_step=on_step,
                        history=session.history,
                    )
                events.put(
                    {
                        "type": "done",
                        "resolved": res.resolved,
                        "summary": res.summary,
                        "stop_reason": res.stop_reason,
                        "turns_used": res.turns_used,
                        "total_cost_usd": res.total_cost_usd,
                        "state": session.snapshot_state(),
                    }
                )
            except Exception as exc:  # pragma: no cover - surfaced cleanly to UI
                with session._lock:
                    if session.history and session.history[-1].get("role") == "user":
                        session.history.pop()
                events.put({"type": "error", "error": str(exc)})
            finally:
                events.put(None)

        threading.Thread(target=worker, daemon=True).start()

        async def event_stream():
            while True:
                item = await asyncio.to_thread(events.get)
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    routes = [
        Route("/", index, methods=["GET"]),
        Route("/api/state", get_state, methods=["GET"]),
        Route("/api/file", read_repo_file, methods=["GET"]),
        Route("/api/file", save_repo_file, methods=["POST"]),
        Route("/api/run", run_sandbox_cmd, methods=["POST"]),
        Route("/api/model", set_model, methods=["POST"]),
        Route("/api/key", set_key, methods=["POST"]),
        Route("/api/clear", clear_chat, methods=["POST"]),
        Route("/api/chat", stream_chat, methods=["POST"]),
    ]
    return Starlette(routes=routes)
