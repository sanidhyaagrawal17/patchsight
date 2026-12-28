"""Configuration and model pricing for PatchSight."""

from __future__ import annotations

from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["nebius", "ollama", "openrouter", "openai_compat"]

# USD per 1,000,000 tokens: (input, cached_input, output)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float, float]] = {
    "nvidia/Nemotron-3.5-Super-VL": (0.30, 0.06, 0.90),
    "nvidia/Nemotron-3_5-Lightning": (0.06, 0.03, 0.24),
    "deepseek-ai/DeepSeek-V4.1-Flash-1017": (0.30, 0.006, 1.20),
    "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast": (0.60, 0.012, 2.40),
    "zai-org/GLM-5.3-Flash": (0.15, 0.03, 0.50),
    "Qwen/Qwen3-30B-A3B-Instruct-2507": (0.10, 0.10, 0.30),
    "openai/gpt-oss-120b": (0.15, 0.10, 0.60),
    "ollama/*": (0.0, 0.0, 0.0),
}


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    default_provider: ProviderName = "nebius"

    # Nebius Token Factory
    nebius_api_key: str | None = None
    nebius_base_url: str = "https://api.tokenfactory.nebius.com/v1/"
    nebius_ai_project: str = ""
    nebius_primary_model: str = "nvidia/Nemotron-3.5-Super-VL"
    nebius_fast_model: str = "nvidia/Nemotron-3_5-Lightning"
    nebius_coder_model: str = "deepseek-ai/DeepSeek-V4.1-Flash-1017"

    # Nebius Token Factory Sandboxes (ConTree)
    contree_url: str = "https://api.tokenfactory.nebius.com/sandboxes"
    sandbox_backend: str = Field(
        default="auto",
        validation_alias=AliasChoices("PATCHSIGHT_SANDBOX_BACKEND", "sandbox_backend"),
    )
    contree_python_image: str = "python:3.12-slim"
    contree_node_image: str = "node:20-slim"

    # Local Ollama
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen2.5-coder:7b"

    # OpenRouter
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "deepseek/deepseek-chat"

    # Generic OpenAI-compatible endpoint
    openai_compat_api_key: str | None = None
    openai_compat_base_url: str | None = None
    openai_compat_model: str | None = None

    # External tools
    tavily_api_key: str | None = None
    composio_api_key: str | None = None

    # Circuit breakers & budgets
    max_turns: int = Field(default=12, ge=1, le=50)
    max_branches: int = Field(default=2, ge=1, le=8)
    max_tokens_budget: int = Field(default=200000, ge=1024)
    max_cost_usd: float = Field(default=0.50, ge=0.0)
    sandbox_timeout_sec: int = Field(default=30, ge=1, le=600)

    def resolve_provider(self, provider_override: str | None = None) -> ProviderName:
        if provider_override:
            normalized = provider_override.strip().lower()
            if normalized in ("nebius", "ollama", "openrouter", "openai_compat"):
                return normalized  # type: ignore[return-value]
            raise ValueError(f"Unsupported provider: {provider_override!r}")
        return self.default_provider

    def resolve_base_url(self, provider: ProviderName) -> str:
        if provider == "nebius":
            return self.nebius_base_url
        if provider == "ollama":
            return self.ollama_base_url
        if provider == "openrouter":
            return self.openrouter_base_url
        if provider == "openai_compat":
            if not self.openai_compat_base_url:
                raise ValueError("OPENAI_COMPAT_BASE_URL is required for provider 'openai_compat'.")
            return self.openai_compat_base_url
        raise ValueError(f"Unsupported provider: {provider!r}")

    def resolve_api_key(self, provider: ProviderName) -> str | None:
        if provider == "nebius":
            return self.nebius_api_key
        if provider == "ollama":
            return "ollama"
        if provider == "openrouter":
            return self.openrouter_api_key
        if provider == "openai_compat":
            return self.openai_compat_api_key
        return None

    def resolve_model(self, provider: ProviderName, model_override: str | None = None) -> str:
        if model_override:
            return model_override
        if provider == "nebius":
            return self.nebius_primary_model
        if provider == "ollama":
            return self.ollama_model
        if provider == "openrouter":
            return self.openrouter_model
        if provider == "openai_compat":
            return self.openai_compat_model or "default"
        raise ValueError(f"Unsupported provider: {provider!r}")
