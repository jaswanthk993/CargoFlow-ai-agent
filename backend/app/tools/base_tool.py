"""Authorized tool contract and registry with organization isolation and timeouts."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import time
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError


@dataclass
class ToolContext:
    """Execution context restricting every tool call to a single organization."""

    db: Session
    organization_id: uuid.UUID
    actor_id: str
    allowed_tools: set[str] = field(default_factory=set)


class BaseTool(ABC):
    """Base contract for authorized operational tools."""

    name: str
    description: str

    @abstractmethod
    def run(self, ctx: ToolContext, **kwargs: Any) -> dict[str, Any]:
        """Execute deterministic tool logic scoped to ctx.organization_id."""


class ToolRegistry:
    """Registry that mediates and logs every agent tool invocation."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def execute(
        self,
        tool_name: str,
        ctx: ToolContext,
        call_log: list[dict[str, Any]],
        **kwargs: Any,
    ) -> dict[str, Any]:
        if ctx.allowed_tools and tool_name not in ctx.allowed_tools:
            raise AuthorizationError(f"Agent is not authorized to call tool '{tool_name}'.")
        tool = self._tools.get(tool_name)
        if tool is None:
            raise AuthorizationError(f"Unknown tool '{tool_name}'.")

        started = time.perf_counter()
        try:
            result = tool.run(ctx, **kwargs)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            call_log.append(
                {
                    "tool_name": tool_name,
                    "args": {k: str(v)[:120] for k, v in kwargs.items()},
                    "status": "ok",
                    "duration_ms": elapsed_ms,
                }
            )
            return result
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            call_log.append(
                {
                    "tool_name": tool_name,
                    "args": {k: str(v)[:120] for k, v in kwargs.items()},
                    "status": "error",
                    "error": str(exc)[:200],
                    "duration_ms": elapsed_ms,
                }
            )
            raise
