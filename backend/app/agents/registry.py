"""Central AgentRegistry controlling which agents are permitted to execute."""

from app.agents.base_agent import BaseAgent
from app.agents.operational_agents import (
    DocumentIntelligenceAgent,
    MonitoringAgent,
    ValidationAgent,
)
from app.agents.resolution_agents import (
    CommunicationAgent,
    InvestigationAgent,
    ResolutionPlanningAgent,
)
from app.agents.verification_agent import VerificationAgent
from app.core.exceptions import NotFoundError


class AgentRegistry:
    """Registry mapping agent names to instantiated BaseAgent implementations."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:
        self._agents[agent.name] = agent

    def get(self, agent_name: str) -> BaseAgent:
        agent = self._agents.get(agent_name)
        if agent is None:
            raise NotFoundError(f"Registered agent '{agent_name}' not found")
        return agent

    def list_names(self) -> list[str]:
        return sorted(self._agents.keys())


def build_default_agent_registry() -> AgentRegistry:
    """Register all operational CargoFlow AI agents."""
    registry = AgentRegistry()
    registry.register(DocumentIntelligenceAgent())
    registry.register(ValidationAgent())
    registry.register(MonitoringAgent())
    registry.register(InvestigationAgent())
    registry.register(ResolutionPlanningAgent())
    registry.register(CommunicationAgent())
    registry.register(VerificationAgent())
    return registry
