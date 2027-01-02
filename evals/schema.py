"""Shared Pydantic schemas for the PatchSight evaluation suite."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

EvalMode = Literal["oneshot", "linear", "branching", "branching_vl_tavily"]


class EvalTask(BaseModel):
    """Definition of a single reproducible benchmark repair task."""

    task_id: str
    category: Literal["python_multifile", "javascript_multifile", "visual_ui"]
    difficulty: Literal["easy", "medium", "hard"]
    codebase_dir: str  # relative to evals/suite_core100/codebases/
    bug_mutations: dict[str, list[tuple[str, str]]]  # rel_path -> [(golden_str, buggy_str), ...]
    test_command: str
    problem_statement: str
    target_files: list[str]
    visual_entry: str | None = None
    visual_spec: str | None = None
    viewport: tuple[int, int] = (1280, 720)


class EvalResult(BaseModel):
    """Recorded outcome for a single benchmark task execution."""

    task_id: str
    category: str
    difficulty: str
    mode: str
    provider: str = ""
    model: str = ""
    routing_strategy: str = "single"
    escalated: bool = False
    models_used: list[str] = Field(default_factory=list)
    sandbox_backend: str = "auto"
    verified: bool
    status: str
    winning_branch_id: str | None = None
    patch_diff: str = ""
    turns_used: int = 0
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    duration_ms: float = 0.0
    failure_taxonomy: str | None = None
    timestamp: str


class EvalSummary(BaseModel):
    """Aggregated summary statistics over a list of EvalResult records."""

    total: int = 0
    passed: int = 0
    pass_rate: float = 0.0
    by_category: dict[str, dict[str, Any]] = Field(default_factory=dict)
    by_difficulty: dict[str, dict[str, Any]] = Field(default_factory=dict)
    failure_taxonomy_counts: dict[str, int] = Field(default_factory=dict)
    total_cost_usd: float = 0.0
    mean_cost_usd: float = 0.0
    mean_duration_ms: float = 0.0
    cached_token_ratio: float = 0.0
    modes: list[str] = Field(default_factory=list)
    escalated_count: int = 0
    fast_pass_count: int = 0
