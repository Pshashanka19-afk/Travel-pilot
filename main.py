"""Entry point for running the TravelPilot MCP Server."""

from travelpilot.server import mcp, run_server

__all__ = ["mcp", "run_server"]

if __name__ == "__main__":
    run_server()
