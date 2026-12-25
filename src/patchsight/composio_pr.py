"""Optional Composio REST integration to open verified GitHub PRs and comments."""

from __future__ import annotations

import os
from typing import Any

import httpx


COMPOSIO_API_BASE = "https://backend.composio.dev/api/v2"


class ComposioNotConfiguredError(RuntimeError):
    """Raised when Composio actions are requested without COMPOSIO_API_KEY."""


def _require_api_key(api_key: str | None) -> str:
    key = (api_key if api_key is not None else os.environ.get("COMPOSIO_API_KEY", "")).strip()
    if not key:
        raise ComposioNotConfiguredError(
            "COMPOSIO_API_KEY is not set. Configure COMPOSIO_API_KEY in .env or "
            "pass api_key explicitly before invoking Composio GitHub actions."
        )
    return key


def format_pr_body(
    *,
    root_cause_summary: str,
    patch_diff: str,
    telemetry: dict[str, Any] | None = None,
    visual_summary: str | None = None,
    before_screenshot_url: str | None = None,
    after_screenshot_url: str | None = None,
) -> str:
    """Build a structured Markdown PR body containing verified diff and telemetry."""
    sections = [
        "## Root Cause Summary",
        root_cause_summary.strip(),
    ]

    if visual_summary or before_screenshot_url or after_screenshot_url:
        sections.append("\n## Visual Verification")
        if visual_summary:
            sections.append(visual_summary.strip())
        if before_screenshot_url:
            sections.append(f"- **Before:** {before_screenshot_url}")
        if after_screenshot_url:
            sections.append(f"- **After:** {after_screenshot_url}")

    sections.extend(
        [
            "\n## Verified Patch",
            "```diff",
            patch_diff.strip(),
            "```",
        ]
    )

    if telemetry:
        sections.append("\n## Repair Telemetry")
        for key, value in telemetry.items():
            sections.append(f"- **{key}:** {value}")

    sections.append("\n---\n*Generated and verified by PatchSight.*")
    return "\n".join(sections)


async def _execute_composio_action(
    action_slug: str,
    payload: dict[str, Any],
    *,
    api_key: str,
    connected_account_id: str | None = None,
    entity_id: str | None = None,
    base_url: str = COMPOSIO_API_BASE,
    timeout_sec: float = 30.0,
) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/actions/{action_slug}/execute"
    body: dict[str, Any] = {"input": payload}
    if connected_account_id:
        body["connectedAccountId"] = connected_account_id
    if entity_id:
        body["entityId"] = entity_id

    headers = {
        "x-api-key": api_key,
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=timeout_sec) as client:
        response = await client.post(url, json=body, headers=headers)
        response.raise_for_status()
        return response.json()


async def create_github_pr(
    owner: str,
    repo: str,
    title: str,
    head: str,
    base: str,
    patch_diff: str,
    root_cause_summary: str,
    *,
    api_key: str | None = None,
    telemetry: dict[str, Any] | None = None,
    visual_summary: str | None = None,
    before_screenshot_url: str | None = None,
    after_screenshot_url: str | None = None,
    connected_account_id: str | None = None,
    entity_id: str | None = None,
    base_url: str = COMPOSIO_API_BASE,
) -> dict[str, Any]:
    """Create a GitHub Pull Request via Composio REST API."""
    resolved_key = _require_api_key(api_key)
    pr_body = format_pr_body(
        root_cause_summary=root_cause_summary,
        patch_diff=patch_diff,
        telemetry=telemetry,
        visual_summary=visual_summary,
        before_screenshot_url=before_screenshot_url,
        after_screenshot_url=after_screenshot_url,
    )
    payload = {
        "owner": owner,
        "repo": repo,
        "title": title,
        "head": head,
        "base": base,
        "body": pr_body,
    }
    return await _execute_composio_action(
        "GITHUB_CREATE_A_PULL_REQUEST",
        payload,
        api_key=resolved_key,
        connected_account_id=connected_account_id,
        entity_id=entity_id,
        base_url=base_url,
    )


async def create_github_issue_comment(
    owner: str,
    repo: str,
    issue_number: int,
    body: str,
    *,
    api_key: str | None = None,
    connected_account_id: str | None = None,
    entity_id: str | None = None,
    base_url: str = COMPOSIO_API_BASE,
) -> dict[str, Any]:
    """Post a verification summary comment on a GitHub issue or PR via Composio."""
    resolved_key = _require_api_key(api_key)
    payload = {
        "owner": owner,
        "repo": repo,
        "issue_number": issue_number,
        "body": body,
    }
    return await _execute_composio_action(
        "GITHUB_CREATE_AN_ISSUE_COMMENT",
        payload,
        api_key=resolved_key,
        connected_account_id=connected_account_id,
        entity_id=entity_id,
        base_url=base_url,
    )
