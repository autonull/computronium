"""MCP adapter for a Computronium node: same operations, agent-shaped.

The HTTP node (`lab/node.py`) is the transport of record — jobs run for
hours and artifacts are files. This adapter exposes the identical service
functions (`node_status`, job start/get/cancel) as MCP tools so an agent
can direct a node directly. It activates only when the optional `mcp`
package is installed; until then `available()` is False and `serve_mcp`
names the missing piece instead of failing obscurely.
"""

from __future__ import annotations

import importlib.util
from typing import TYPE_CHECKING

from computronium.lab.node import JobSpec, JobSupervisor, NodeConfig, node_status

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ["available", "call_tool", "serve_mcp"]


def available() -> bool:
    """Whether the optional MCP transport package is installed."""
    return importlib.util.find_spec("mcp") is not None


def call_tool(
    name: str,
    config: NodeConfig,
    supervisor: JobSupervisor,
    arguments: Mapping[str, object],
) -> dict[str, object]:
    """Dispatch one tool call to the node's service functions.

    This is the whole adapter minus the wire: HTTP and MCP both end here,
    so validation, budgets and the one-job rule cannot diverge by transport.
    """
    match name:
        case "node_status":
            return node_status(config, supervisor)
        case "start_job":
            spec = JobSpec(
                kind=str(arguments["kind"]),  # type: ignore[arg-type]
                tasks=tuple(str(t) for t in arguments.get("tasks", [])),  # type: ignore[attr-defined]
                seeds=int(arguments.get("seeds", 1)),  # type: ignore[arg-type]
                workers=int(arguments.get("workers", 1)),  # type: ignore[arg-type]
                threads=int(arguments.get("threads", 1)),  # type: ignore[arg-type]
                budget_minutes=(
                    None
                    if arguments.get("budget_minutes") is None
                    else float(arguments["budget_minutes"])  # type: ignore[arg-type]
                ),
                budget_cells=(
                    None
                    if arguments.get("budget_cells") is None
                    else int(arguments["budget_cells"])  # type: ignore[arg-type]
                ),
            )
            return supervisor.start(spec).to_dict()
        case "get_job":
            record = supervisor.get(str(arguments["job_id"]))
            return {**record.to_dict(), "log_tail": supervisor.log_tail(record.job_id)}
        case "cancel_job":
            return supervisor.cancel(str(arguments["job_id"])).to_dict()
        case _:
            msg = f"unknown node tool {name!r}"
            raise ValueError(msg)


def serve_mcp(config: NodeConfig) -> None:
    """Serve this node as MCP tools over stdio. Requires the `mcp` package."""
    if not available():
        msg = (
            "the MCP transport is not installed: install the `mcp` package "
            "(uv pip install mcp) or use the HTTP node (`comp node --serve`)"
        )
        raise RuntimeError(msg)
    import importlib

    fastmcp_module = importlib.import_module("mcp.server.fastmcp")
    server = fastmcp_module.FastMCP("computronium-node")  # type: ignore[attr-defined]
    supervisor = JobSupervisor(config)

    @server.tool()  # type: ignore[attr-defined]
    def node_status_tool() -> dict[str, object]:
        """Node identity, calibration, active job and store census."""
        return call_tool("node_status", config, supervisor, {})

    @server.tool()  # type: ignore[attr-defined]
    def start_job_tool(kind: str, tasks: list[str] | None = None) -> dict[str, object]:
        """Start one typed job (sweep, round-run, calibrate)."""
        return call_tool(
            "start_job", config, supervisor, {"kind": kind, "tasks": tasks or []}
        )

    @server.tool()  # type: ignore[attr-defined]
    def get_job_tool(job_id: str) -> dict[str, object]:
        """One job's record and log tail."""
        return call_tool("get_job", config, supervisor, {"job_id": job_id})

    @server.tool()  # type: ignore[attr-defined]
    def cancel_job_tool(job_id: str) -> dict[str, object]:
        """Cancel a running job; its store resumes on re-post."""
        return call_tool("cancel_job", config, supervisor, {"job_id": job_id})

    server.run()  # type: ignore[attr-defined]
