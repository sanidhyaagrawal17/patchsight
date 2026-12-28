"""OpenAI function-calling tool schemas and fail-closed ToolDispatcher for PatchSight."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from patchsight.context import compact_tool_output
from patchsight.doc_search import AsyncTavilySearch
from patchsight.llm_client import ParsedToolCall
from patchsight.models import SandboxResult, ToolCallRecord, VisualEvidence
from patchsight.sandbox import SandboxBackend, SandboxSecurityError, SandboxUnavailableError
from patchsight.visual import capture_page_evidence
from patchsight.workspace import RepoWorkspace, WorkspaceEditError, WorkspaceSecurityError

MAX_TOOL_OUTPUT_CHARS = 4000


def get_tool_schemas(
    enable_vision: bool = True,
    enable_tavily: bool = True,
) -> list[dict[str, Any]]:
    """Return OpenAI-compatible function-calling tool definitions."""
    schemas: list[dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "list_files",
                "description": "List repository files deterministically while skipping ignored build/cache directories.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "max_files": {
                            "type": "integer",
                            "description": "Maximum number of file paths to return.",
                            "default": 200,
                        }
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "search_code",
                "description": "Search repository text files using a Python regular expression.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {
                            "type": "string",
                            "description": "Regular expression pattern to search for.",
                        },
                        "glob": {
                            "type": "string",
                            "description": "Optional filename/path glob filter (e.g. '*.py').",
                        },
                        "max_matches": {
                            "type": "integer",
                            "description": "Maximum number of matching lines to return.",
                            "default": 50,
                        },
                    },
                    "required": ["pattern"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read a 1-indexed line-numbered slice of a file inside the repository.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Relative path to the file inside the repository.",
                        },
                        "start_line": {
                            "type": "integer",
                            "description": "1-indexed start line (inclusive).",
                            "default": 1,
                        },
                        "end_line": {
                            "type": "integer",
                            "description": "1-indexed end line (inclusive).",
                            "default": 200,
                        },
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": "Apply a surgical exact-match replacement inside a repository file. old_str must match exactly once.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Relative path to the file inside the repository.",
                        },
                        "old_str": {
                            "type": "string",
                            "description": "Exact existing text snippet to replace (must occur uniquely).",
                        },
                        "new_str": {
                            "type": "string",
                            "description": "Replacement text.",
                        },
                    },
                    "required": ["path", "old_str", "new_str"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_tests",
                "description": "Run the configured verification test command inside the hardened sandbox.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                },
            },
        },
    ]

    if enable_vision:
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": "capture_screenshot",
                    "description": "Render a URL or local HTML file in headless Chromium and capture DOM health metrics plus a PNG screenshot.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "url": {
                                "type": "string",
                                "description": "Target HTTP(S) URL, file:// URI, local HTML path, or raw HTML snippet.",
                            },
                            "width": {
                                "type": "integer",
                                "description": "Viewport width in pixels.",
                                "default": 1280,
                            },
                            "height": {
                                "type": "integer",
                                "description": "Viewport height in pixels.",
                                "default": 720,
                            },
                        },
                        "required": ["url"],
                    },
                },
            }
        )

    if enable_tavily:
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": "search_docs",
                    "description": "Search authoritative external documentation via Tavily.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {
                                "type": "string",
                                "description": "Documentation search query.",
                            },
                            "language": {
                                "type": "string",
                                "description": "Optional language domain filter (python, javascript, web_ui).",
                            },
                            "max_results": {
                                "type": "integer",
                                "description": "Maximum number of citations to return.",
                                "default": 5,
                            },
                        },
                        "required": ["query"],
                    },
                },
            }
        )

    schemas.append(
        {
            "type": "function",
            "function": {
                "name": "finish",
                "description": "Signal completion ONLY after run_tests has passed following your most recent edit.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "summary": {
                            "type": "string",
                            "description": "Concise summary of the root cause and applied fix.",
                        }
                    },
                    "required": ["summary"],
                },
            },
        }
    )

    return schemas


def _format_dom_health_summary(evidence: VisualEvidence) -> str:
    payload = {
        "viewport": evidence.viewport,
        "screenshot_path": evidence.screenshot_path,
        "console_errors": evidence.console_errors,
        "failed_requests": evidence.failed_requests,
        "dom_metrics": evidence.dom_metrics,
    }
    return json.dumps(payload, indent=2)


class ToolDispatcher:
    """Executes agent tool calls safely and enforces fail-closed completion gating."""

    def __init__(
        self,
        workspace: RepoWorkspace,
        sandbox: SandboxBackend,
        *,
        default_test_command: str,
        tavily: AsyncTavilySearch | None = None,
        enable_vision: bool = True,
        enable_tavily: bool = True,
        sandbox_timeout_sec: int = 30,
        artifacts_dir: Path | None = None,
    ) -> None:
        self.workspace = workspace
        self.sandbox = sandbox
        self.default_test_command = default_test_command
        self.tavily = tavily
        self.enable_vision = enable_vision
        self.enable_tavily = enable_tavily
        self.sandbox_timeout_sec = sandbox_timeout_sec
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir is not None else None

        # Mutable verification state
        self.has_edited: bool = False
        self.edited_since_last_test: bool = False
        self.edited_since_last_screenshot: bool = False
        self.last_sandbox_result: SandboxResult | None = None
        self.last_visual_evidence: VisualEvidence | None = None
        self.captured_screenshots: list[VisualEvidence] = []
        self.modified_files: set[str] = set()

    async def execute(
        self,
        call: ParsedToolCall,
    ) -> tuple[str, ToolCallRecord, dict[str, Any]]:
        """Execute a single parsed tool call.

        Always catches tool, security, edit, sandbox, and I/O errors so the agent loop
        receives an explicit failure observation instead of crashing.
        """
        t0 = time.perf_counter()
        name = call.name.strip()
        args = call.arguments if isinstance(call.arguments, dict) else {}
        ok = True
        meta: dict[str, Any] = {}
        raw_output = ""

        try:
            if name == "list_files":
                max_files = int(args.get("max_files", 200))
                files = self.workspace.list_files(max_files=max(1, min(max_files, 1000)))
                raw_output = "\n".join(files) if files else "(no files found)"
                meta["file_count"] = len(files)

            elif name == "search_code":
                pattern = str(args.get("pattern") or "")
                if not pattern:
                    raise ValueError("search_code requires a non-empty 'pattern'.")
                glob = args.get("glob")
                max_matches = int(args.get("max_matches", 50))
                matches = self.workspace.search_code(
                    pattern,
                    glob=str(glob) if glob else None,
                    max_matches=max(1, min(max_matches, 200)),
                )
                if not matches:
                    raw_output = f"No matches found for pattern: {pattern!r}"
                else:
                    raw_output = "\n".join(
                        f"{m['file']}:{m['line']}: {m['text']}" for m in matches
                    )
                meta["match_count"] = len(matches)

            elif name == "read_file":
                path = str(args.get("path") or "")
                if not path:
                    raise ValueError("read_file requires 'path'.")
                start_line = int(args.get("start_line", 1))
                end_line = int(args.get("end_line", 200))
                raw_output = self.workspace.read_file(
                    path,
                    start_line=start_line,
                    end_line=end_line,
                )

            elif name == "edit_file":
                path = str(args.get("path") or "")
                old_str = args.get("old_str")
                new_str = args.get("new_str")
                if not path or old_str is None or new_str is None:
                    raise ValueError("edit_file requires 'path', 'old_str', and 'new_str'.")
                result = self.workspace.edit_file(path, str(old_str), str(new_str))
                rel_path = str(result["file"])
                self.has_edited = True
                self.edited_since_last_test = True
                self.edited_since_last_screenshot = True
                self.modified_files.add(rel_path)
                diff_text = str(result.get("diff") or "")
                raw_output = f"Edited {rel_path} (1 replacement).\n{diff_text}"
                meta["edited_file"] = rel_path

            elif name == "run_tests":
                override_cmd = args.get("command")
                if override_cmd is not None and str(override_cmd).strip():
                    raise SandboxSecurityError(
                        "run_tests does not allow overriding the configured verification command."
                    )
                sandbox_res = await self.sandbox.run(
                    self.workspace.root,
                    self.default_test_command,
                    timeout_sec=self.sandbox_timeout_sec,
                )
                self.last_sandbox_result = sandbox_res
                self.edited_since_last_test = False
                ok = sandbox_res.passed
                status_label = "PASSED" if sandbox_res.passed else "FAILED"
                timeout_note = " (TIMED OUT)" if sandbox_res.timed_out else ""
                parts = [
                    f"TEST STATUS: {status_label}{timeout_note}",
                    f"BACKEND: {sandbox_res.backend}",
                    f"EXIT CODE: {sandbox_res.exit_code}",
                    f"COMMAND: {sandbox_res.command}",
                    f"DURATION_MS: {sandbox_res.duration_ms}",
                ]
                if sandbox_res.stdout:
                    parts.append(f"--- STDOUT ---\n{sandbox_res.stdout}")
                if sandbox_res.stderr:
                    parts.append(f"--- STDERR ---\n{sandbox_res.stderr}")
                raw_output = "\n".join(parts)
                meta["sandbox_result"] = sandbox_res

            elif name == "capture_screenshot":
                if not self.enable_vision:
                    ok = False
                    raw_output = "ERROR: capture_screenshot is disabled for this run."
                else:
                    url = str(args.get("url") or "")
                    if not url:
                        raise ValueError("capture_screenshot requires 'url'.")
                    width = int(args.get("width", 1280))
                    height = int(args.get("height", 720))
                    out_path: Path | None = None
                    if self.artifacts_dir is not None:
                        idx = len(self.captured_screenshots) + 1
                        out_path = self.artifacts_dir / f"screenshot_{idx}.png"
                    evidence = await capture_page_evidence(
                        url,
                        viewport=(width, height),
                        output_path=out_path,
                        allowed_root=self.workspace.root,
                        allow_localhost=True,
                        allow_raw_html=False,
                    )
                    self.last_visual_evidence = evidence
                    self.captured_screenshots.append(evidence)
                    self.edited_since_last_screenshot = False
                    raw_output = (
                        "Captured screenshot and DOM health telemetry:\n"
                        + _format_dom_health_summary(evidence)
                    )
                    meta["visual_evidence"] = evidence

            elif name == "search_docs":
                if not self.enable_tavily or self.tavily is None:
                    ok = False
                    raw_output = "ERROR: search_docs is unavailable or disabled."
                else:
                    query = str(args.get("query") or "")
                    if not query:
                        raise ValueError("search_docs requires 'query'.")
                    language = args.get("language")
                    max_results = int(args.get("max_results", 5))
                    citations = await self.tavily.search(
                        query,
                        language=str(language) if language else None,
                        max_results=max(1, min(max_results, 10)),
                    )
                    if not citations:
                        raw_output = f"No documentation results returned for query: {query!r}"
                    else:
                        formatted = []
                        for idx, c in enumerate(citations, start=1):
                            formatted.append(
                                f"[{idx}] {c.title}\nURL: {c.url}\nSnippet: {c.snippet}"
                            )
                        raw_output = "\n\n".join(formatted)
                    meta["citation_count"] = len(citations)

            elif name == "finish":
                summary = str(args.get("summary") or "").strip()
                if self.last_sandbox_result is None:
                    ok = False
                    meta["finish_accepted"] = False
                    raw_output = (
                        "FINISH REJECTED: You must run `run_tests` and verify that tests pass "
                        "before calling `finish`."
                    )
                elif self.edited_since_last_test:
                    ok = False
                    meta["finish_accepted"] = False
                    raw_output = (
                        "FINISH REJECTED: Files were edited after the last `run_tests` call. "
                        "You must run `run_tests` again and pass before calling `finish`."
                    )
                elif not self.last_sandbox_result.passed:
                    ok = False
                    meta["finish_accepted"] = False
                    raw_output = (
                        f"FINISH REJECTED: The last `run_tests` execution failed "
                        f"(exit_code={self.last_sandbox_result.exit_code}). "
                        "Fix the failing tests and re-run `run_tests` before calling `finish`."
                    )
                else:
                    ok = True
                    meta["finish_accepted"] = True
                    meta["summary"] = summary
                    raw_output = (
                        "FINISH ACCEPTED: Verification tests passed with no subsequent edits."
                    )

            else:
                ok = False
                raw_output = f"ERROR: Unknown tool '{name}'."

        except (
            WorkspaceSecurityError,
            WorkspaceEditError,
            SandboxSecurityError,
            SandboxUnavailableError,
            FileNotFoundError,
            ValueError,
            TypeError,
            OSError,
            RuntimeError,
        ) as exc:
            ok = False
            raw_output = f"ERROR ({type(exc).__name__}): {exc}"
        except Exception as exc:  # pragma: no cover - defensive boundary
            ok = False
            raw_output = f"ERROR ({type(exc).__name__}): {exc}"

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        truncated = len(raw_output) > MAX_TOOL_OUTPUT_CHARS
        compacted = compact_tool_output(raw_output, max_chars=MAX_TOOL_OUTPUT_CHARS)

        record = ToolCallRecord(
            id=call.id,
            name=name,
            arguments=args,
            output_preview=compacted[:500],
            output_truncated=truncated,
            duration_ms=duration_ms,
            ok=ok,
        )
        return compacted, record, meta
