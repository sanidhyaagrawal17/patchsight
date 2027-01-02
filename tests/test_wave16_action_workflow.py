"""Offline validation tests for Wave 16A-2 GitHub Action and CI workflows."""

from __future__ import annotations

import ast
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTION_YML = ROOT / "action.yml"
CI_YML = ROOT / ".github" / "workflows" / "ci.yml"
REPAIR_YML = ROOT / ".github" / "workflows" / "patchsight-repair.yml"


def _extract_run_blocks(yaml_text: str) -> list[str]:
    """Extract all single-line and multiline `run:` script bodies without third-party YAML deps."""
    lines = yaml_text.splitlines()
    blocks: list[str] = []
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        match = re.match(r"^(\s*)run:\s*(.*)$", line)
        if not match:
            idx += 1
            continue
        base_indent = len(match.group(1))
        rest = match.group(2).strip()
        if rest and not rest.startswith(("|", ">")):
            blocks.append(rest)
            idx += 1
            continue
        idx += 1
        collected: list[str] = []
        while idx < len(lines):
            candidate = lines[idx]
            if candidate.strip() == "":
                collected.append("")
                idx += 1
                continue
            indent = len(candidate) - len(candidate.lstrip(" "))
            if indent <= base_indent:
                break
            collected.append(candidate)
            idx += 1
        blocks.append("\n".join(collected))
    return blocks


def _extract_top_level_block(yaml_text: str, section_name: str) -> str:
    """Extract a top-level YAML block (e.g., `inputs:` or `outputs:`)."""
    lines = yaml_text.splitlines()
    start_idx = None
    for i, line in enumerate(lines):
        if line == f"{section_name}:":
            start_idx = i + 1
            break
    assert start_idx is not None, f"Missing top-level section `{section_name}:`"
    collected: list[str] = []
    for line in lines[start_idx:]:
        if line and not line.startswith(" "):
            break
        collected.append(line)
    return "\n".join(collected)


def test_action_yml_defines_wave16_inputs_and_pr_url_output() -> None:
    text = ACTION_YML.read_text(encoding="utf-8")
    inputs_block = _extract_top_level_block(text, "inputs")
    outputs_block = _extract_top_level_block(text, "outputs")

    required_inputs = [
        "test_command",
        "problem_statement",
        "provider",
        "model",
        "apply_patch",
        "repo_path",
        "routing",
        "create_pr",
        "github_token",
        "pr_base",
        "pr_branch_prefix",
        "pr_title",
    ]
    for name in required_inputs:
        assert re.search(rf"^  {re.escape(name)}:\s*$", inputs_block, re.MULTILINE), (
            f"Missing input `{name}` in action.yml"
        )

    assert re.search(r"^  pr_url:\s*$", outputs_block, re.MULTILINE), (
        "Missing output `pr_url` in action.yml"
    )
    assert "${{ steps.open_repair_pr.outputs.pr_url }}" in outputs_block

    assert "id: open_repair_pr" in text
    assert (
        "if: ${{ inputs.create_pr == 'true' && steps.run_patchsight.outputs.verified == 'true' }}"
        in text
    )
    assert 'if [ "$INPUT_APPLY_PATCH" = "true" ] || [ "$INPUT_CREATE_PR" = "true" ]; then' in text
    assert 'ARGS+=(--routing "$INPUT_ROUTING")' in text
    assert '"--body-file"' in text
    assert "github-actions[bot]" in text
    assert "41898282+github-actions[bot]@users.noreply.github.com" in text


def test_zero_unsafe_expression_interpolation_in_run_blocks() -> None:
    unsafe_pattern = re.compile(r"\$\{\{\s*(inputs\.|github\.head_ref|github\.event\.)")
    for path in (ACTION_YML, REPAIR_YML, CI_YML):
        text = path.read_text(encoding="utf-8")
        for block in _extract_run_blocks(text):
            match = unsafe_pattern.search(block)
            assert match is None, (
                f"Unsafe GitHub Actions expression `{match.group(0)}` found inside a `run:` block in {path.name}"
            )
            assert "shell=True" not in block, f"Forbidden `shell=True` found in {path.name}"


def test_action_embedded_python_blocks_parse_cleanly() -> None:
    text = ACTION_YML.read_text(encoding="utf-8")
    py_blocks = re.findall(r"python - <<'PY'\n(.*?)\n\s+PY", text, re.DOTALL)
    assert len(py_blocks) >= 2, "Expected at least 2 embedded Python blocks in action.yml"
    for idx, block in enumerate(py_blocks):
        dedented = textwrap.dedent(block)
        ast.parse(dedented, filename=f"action.yml:python_block_{idx}")


def test_patchsight_repair_workflow_permissions_inputs_and_hygiene() -> None:
    assert REPAIR_YML.is_file(), ".github/workflows/patchsight-repair.yml must exist"
    text = REPAIR_YML.read_text(encoding="utf-8")

    assert "name: PatchSight Autonomous PR Repair" in text
    assert "workflow_dispatch:" in text
    for expected in (
        "base_branch:",
        'default: "demo/billing-tax-bug"',
        "repo_path:",
        'default: "./examples/python_billing_bug"',
        "test_command:",
        'default: "python -m pytest -q"',
        "problem_statement:",
        "routing:",
        'default: "tiered"',
        "pr_title:",
        'default: "fix(billing): repair fractional coupon discount and tax rounding"',
        "permissions:",
        "contents: write",
        "pull-requests: write",
        "statuses: write",
        "uses: actions/checkout@v4",
        "fetch-depth: 0",
        "uses: ./",
        'create_pr: "true"',
    ):
        assert expected in text, f"Missing `{expected}` in patchsight-repair.yml"

    # Zero personal name mentions in workflow and in action.yml outside top-level author line.
    assert "sanidhya" not in text.lower()
    assert "agrawal" not in text.lower()
    assert "\u2014" not in text

    action_lines = ACTION_YML.read_text(encoding="utf-8").splitlines()
    non_author_action = "\n".join(
        line for line in action_lines if not line.startswith("author:")
    )
    assert "sanidhya" not in non_author_action.lower()
    assert "agrawal" not in non_author_action.lower()
    assert "\u2014" not in non_author_action


def test_ci_workflow_triggers_on_demo_prs_and_verifies_example() -> None:
    text = CI_YML.read_text(encoding="utf-8")
    assert 'branches: [main, "demo/**"]' in text
    assert "if: startsWith(github.base_ref, 'demo/')" in text
    assert "working-directory: examples/python_billing_bug" in text
    assert "run: python -m pytest -v" in text
