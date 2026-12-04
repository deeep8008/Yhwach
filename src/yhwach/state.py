"""Pydantic state and result schemas for agent runs."""

from pydantic import BaseModel, Field

from yhwach.router.router import TaskType


class AgentConfig(BaseModel):
    """Runtime guardrails and budgets for an autonomous CodingAgent run."""

    max_turns: int = Field(default=15, ge=1)
    max_cost_usd: float = Field(default=0.50, gt=0.0)
    free_only: bool = False
    token_compact_threshold: int = Field(default=12_000, ge=500)
    keep_recent_turns: int = Field(default=2, ge=1)
    command_timeout: float = Field(default=30.0, gt=0.0)


class StepEvent(BaseModel):
    """Telemetry snapshot emitted after each turn of the agent loop."""

    turn: int
    task_type: TaskType
    model_used: str
    tool_calls: list[str] = Field(default_factory=list)
    cost_usd: float = 0.0
    message: str | None = None


class AgentRunResult(BaseModel):
    """Final outcome returned when the agent completes or hits a guardrail."""

    resolved: bool
    summary: str
    stop_reason: str
    turns_used: int
    total_cost_usd: float
    steps: list[StepEvent] = Field(default_factory=list)
