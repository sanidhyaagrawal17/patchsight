"""Shared Pydantic v2 schemas for PatchSight."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


RoutingStrategy = Literal["single", "tiered"]


class TokenUsage(BaseModel):
    """Token counts and computed cost in USD for one or more LLM calls."""

    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0

    def __add__(self, other: "TokenUsage") -> "TokenUsage":
        return TokenUsage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            cached_tokens=self.cached_tokens + other.cached_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
            cost_usd=round(self.cost_usd + other.cost_usd, 10),
        )


class ToolCallRecord(BaseModel):
    """Trace record of a single executed tool invocation."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    output_preview: str = ""
    output_truncated: bool = False
    duration_ms: float = 0.0
    ok: bool = True


class TurnTrace(BaseModel):
    """Trace record of a single agent reasoning/action turn."""

    turn_index: int
    model: str
    thought: str = ""
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    timestamp: datetime = Field(default_factory=_utc_now)


class VisualEvidence(BaseModel):
    """Browser screenshot and runtime telemetry captured for visual debugging."""

    screenshot_path: str | None = None
    base64_png: str | None = None
    console_errors: list[str] = Field(default_factory=list)
    failed_requests: list[str] = Field(default_factory=list)
    dom_metrics: dict[str, Any] = Field(default_factory=dict)
    viewport: dict[str, int] = Field(default_factory=lambda: {"width": 1280, "height": 720})


class VisualVerification(BaseModel):
    """Outcome of a vision-model verification pass against a screenshot/spec."""

    passed: bool
    summary: str
    defects_found: list[str] = Field(default_factory=list)
    model_used: str = ""
    usage: TokenUsage = Field(default_factory=TokenUsage)


class SandboxResult(BaseModel):
    """Outcome of executing a verification command inside a sandbox backend."""

    passed: bool
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: float = 0.0
    backend: str = "local"
    command: str = ""
    timed_out: bool = False
    telemetry: dict[str, Any] = Field(default_factory=dict)


class BranchResult(BaseModel):
    """Result produced by a single repair branch/strategy."""

    branch_id: str
    strategy: str
    model: str = ""
    verified: bool = False
    patch_diff: str = ""
    files_modified: list[str] = Field(default_factory=list)
    turns: list[TurnTrace] = Field(default_factory=list)
    sandbox_result: SandboxResult | None = None
    visual_verification: VisualVerification | None = None
    total_usage: TokenUsage = Field(default_factory=TokenUsage)
    failure_reason: str | None = None


class RepairRequest(BaseModel):
    """Input request to launch a PatchSight repair run."""

    repo_path: str
    test_command: str
    problem_statement: str
    screenshot_path: str | None = None
    preview_url: str | None = None
    visual_spec: str | None = None
    provider: str | None = None
    model: str | None = None
    max_turns: int = Field(default=12, ge=1, le=50)
    enable_branching: bool = True
    enable_tavily: bool = True
    enable_vision: bool = True
    sandbox_backend: Literal["auto", "nebius_microvm", "docker", "subprocess"] = "auto"
    routing_strategy: RoutingStrategy = "single"


class RepairReport(BaseModel):
    """Final aggregated report emitted after a PatchSight repair run."""

    run_id: str
    status: str
    verified: bool = False
    winning_branch_id: str | None = None
    patch_diff: str = ""
    summary: str = ""
    branches: list[BranchResult] = Field(default_factory=list)
    total_usage: TokenUsage = Field(default_factory=TokenUsage)
    total_duration_ms: float = 0.0
    provider: str = ""
    model: str = ""
    routing_strategy: RoutingStrategy = "single"
    escalated: bool = False
    models_used: list[str] = Field(default_factory=list)
    failure_taxonomy: str | None = None
