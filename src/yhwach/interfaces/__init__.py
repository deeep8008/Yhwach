"""CLI and FastMCP interfaces for yhwach."""

from yhwach.interfaces.cli import app
from yhwach.interfaces.mcp_server import create_mcp_server, run_mcp_server

__all__ = ["app", "create_mcp_server", "run_mcp_server"]
