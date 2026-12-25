"""Token cost accounting, trajectory recording, and Nebius Data Lab SFT JSONL export."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from patchsight.config import MODEL_PRICING_PER_1M
from patchsight.models import BranchResult, TokenUsage, TurnTrace


def get_model_pricing(model: str) -> tuple[float, float, float]:
    """Return `(input, cached_input, output)` USD per 1M tokens for `model`."""
    if model in MODEL_PRICING_PER_1M:
        return MODEL_PRICING_PER_1M[model]
    if model.startswith("ollama/"):
        return MODEL_PRICING_PER_1M["ollama/*"]
    return (0.0, 0.0, 0.0)


def calculate_cost_usd(
    model: str,
    prompt_tokens: int,
    cached_tokens: int,
    completion_tokens: int,
) -> float:
    """Compute exact USD cost for a single LLM call using Nebius Token Factory rates."""
    in_rate, cached_rate, out_rate = get_model_pricing(model)
    safe_prompt = max(0, prompt_tokens)
    safe_cached = min(max(0, cached_tokens), safe_prompt)
    safe_completion = max(0, completion_tokens)
    uncached_prompt = safe_prompt - safe_cached

    cost = (
        uncached_prompt * in_rate
        + safe_cached * cached_rate
        + safe_completion * out_rate
    ) / 1_000_000.0
    return round(cost, 10)


class TrajectoryRecorder:
    """Accumulates run traces and exports JSON trajectories and Nebius Data Lab SFT JSONL."""

    def __init__(
        self,
        run_id: str,
        provider: str,
        model: str,
        problem_statement: str = "",
    ) -> None:
        self.run_id = run_id
        self.provider = provider
        self.model = model
        self.problem_statement = problem_statement
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.branches: list[BranchResult] = []
        self._branch_messages: dict[str, list[dict[str, Any]]] = {}
        self.total_usage = TokenUsage()

    def record_turn(self, turn: TurnTrace) -> None:
        """Accumulate standalone turn usage into run totals."""
        self.total_usage = self.total_usage + turn.usage

    def record_branch(
        self,
        branch: BranchResult,
        messages: list[dict[str, Any]] | None = None,
    ) -> None:
        """Record a completed branch result and its optional OpenAI-format message history."""
        self.branches.append(branch)
        self.total_usage = self.total_usage + branch.total_usage
        if messages is not None:
            self._branch_messages[branch.branch_id] = list(messages)

    def to_dict(self) -> dict[str, Any]:
        """Serialize full trajectory trace as a JSON-compatible dictionary."""
        return {
            "run_id": self.run_id,
            "created_at": self.created_at,
            "provider": self.provider,
            "model": self.model,
            "problem_statement": self.problem_statement,
            "total_usage": self.total_usage.model_dump(mode="json"),
            "branches": [b.model_dump(mode="json") for b in self.branches],
        }

    def save_json(self, path: str | Path) -> Path:
        """Write full trajectory JSON file to disk."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return out_path

    def export_sft_jsonl(self, path: str | Path, verified_only: bool = True) -> int:
        """Export branch trajectories in Nebius Data Lab SFT JSONL format (`{"messages": [...]}`).

        Returns the number of JSONL rows written.
        """
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        rows: list[str] = []

        for branch in self.branches:
            if verified_only and not branch.verified:
                continue
            messages = self._branch_messages.get(branch.branch_id)
            if not messages:
                continue
            rows.append(json.dumps({"messages": messages}, ensure_ascii=False))

        content = "\n".join(rows) + ("\n" if rows else "")
        out_path.write_text(content, encoding="utf-8")
        return len(rows)
