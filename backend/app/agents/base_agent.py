"""Base agent contract matching DRD Section 5.1."""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from app.tools.base_tool import ToolContext, ToolRegistry


class AgentInput(BaseModel):
    """Standardized input passed to every CargoFlow AI agent."""

    run_id: str
    workflow_id: str
    shipment_id: str
    exception_id: str | None = None
    task: str
    context: dict[str, Any] = Field(default_factory=dict)


class AgentOutput(BaseModel):
    """Schema-validated output returned by every CargoFlow AI agent."""

    status: str
    result: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    model_name: str | None = None
    prompt_version: str | None = None


class BaseAgent(ABC):
    """Abstract base class for controlled operational agents."""

    name: str
    allowed_tools: set[str]

    @abstractmethod
    def execute(
        self,
        input_data: AgentInput,
        *,
        tool_registry: ToolRegistry,
        tool_ctx: ToolContext,
        tool_calls_log: list[dict[str, Any]],
    ) -> AgentOutput:
        """Execute bounded agent logic using only authorized tools."""
