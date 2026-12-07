"""Entry point for running the Laya MCP Server."""

from laya.server import mcp, run_server

__all__ = ["mcp", "run_server"]

if __name__ == "__main__":
    run_server()
