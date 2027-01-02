"""Hardened execution sandboxes (subprocess, Docker, Nebius microVM adapter)."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from patchsight.models import SandboxResult

if TYPE_CHECKING:
    from patchsight.config import Settings


ALLOWED_EXECUTABLES: frozenset[str] = frozenset(
    {
        "python",
        "python3",
        "pytest",
        "node",
        "npm",
        "npx",
        "playwright",
    }
)

SHELL_META_TOKENS: tuple[str, ...] = (";", "&&", "||", "|", "`", "$(", ">", "<")

_SECRET_SUBSTRINGS: tuple[str, ...] = (
    "API_KEY",
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "CREDENTIAL",
    "PRIVATE_KEY",
)

_SECRET_PREFIXES: tuple[str, ...] = (
    "AWS_",
    "GITHUB_",
    "NEBIUS_",
    "OPENAI_",
    "TAVILY_",
    "COMPOSIO_",
    "CONTREE_",
)

DEFAULT_CONTREE_URL = "https://api.tokenfactory.nebius.com/sandboxes"
MAX_SANDBOX_STREAM_BYTES = 64 * 1024
MAX_WORKSPACE_FILE_BYTES = 2 * 1024 * 1024
MAX_WORKSPACE_FILES = 500
MAX_WORKSPACE_TOTAL_BYTES = 20 * 1024 * 1024

_WORKSPACE_EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "__pycache__",
        ".pytest_cache",
        "node_modules",
        ".venv",
        "venv",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
    }
)

_WORKSPACE_EXCLUDED_FILENAMES: frozenset[str] = frozenset(
    {
        ".env",
        ".npmrc",
        ".pypirc",
        ".netrc",
        "credentials.json",
        "service_account.json",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
        "id_dsa",
    }
)

_WORKSPACE_EXCLUDED_PREFIXES: tuple[str, ...] = (
    ".env.",
    "id_rsa.",
    "id_ed25519.",
    "id_ecdsa.",
    "id_dsa.",
)

_WORKSPACE_EXCLUDED_SUFFIXES: tuple[str, ...] = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".kdbx",
)

_INLINE_CODE_FLAGS: frozenset[str] = frozenset({"-c", "-e", "-k", "--eval", "--print"})


class SandboxSecurityError(Exception):
    """Raised when a command violates sandbox allowlist or injection checks."""


class SandboxUnavailableError(RuntimeError):
    """Raised when a requested sandbox backend is not installed or configured."""


def _is_secret_env_var(name: str) -> bool:
    upper = name.upper()
    if any(sub in upper for sub in _SECRET_SUBSTRINGS):
        return True
    if any(upper.startswith(prefix) for prefix in _SECRET_PREFIXES):
        return True
    return False


ENV_ALLOWLIST: frozenset[str] = frozenset(
    {
        "PATH",
        "HOME",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "TEMP",
        "TMP",
        "TMPDIR",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "PYTHONPATH",
        "VIRTUAL_ENV",
        "SYSTEMROOT",
        "WINDIR",
        "PATHEXT",
        "COMSPEC",
        "NODE_ENV",
        "PYTHONDONTWRITEBYTECODE",
    }
)


def build_sanitized_env(
    base_env: Mapping[str, str] | None = None,
    extra_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return a minimal allowlisted child process environment with secrets stripped."""
    source = os.environ if base_env is None else base_env
    sanitized = {
        key: value
        for key, value in source.items()
        if key.upper() in ENV_ALLOWLIST and not _is_secret_env_var(key)
    }
    if extra_env:
        for key, value in extra_env.items():
            if not _is_secret_env_var(key):
                sanitized[key] = value
    sanitized.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    return sanitized


def _is_allowed_executable(exe: str) -> bool:
    if not exe or "\x00" in exe:
        return False

    exe_path = Path(exe)
    stem = exe_path.name.lower()
    for ext in (".exe", ".cmd", ".bat"):
        if stem.endswith(ext):
            stem = stem[: -len(ext)]

    if stem in ALLOWED_EXECUTABLES:
        return True

    # Allow explicit current interpreter path or python/pytest executables strictly inside sys.prefix / sys.base_prefix.
    if exe_path.is_absolute() and (stem.startswith("python") or stem == "pytest"):
        try:
            resolved = exe_path.resolve()
            if resolved == Path(sys.executable).resolve():
                return True
            for prefix_str in (sys.prefix, sys.base_prefix):
                if not prefix_str:
                    continue
                prefix_resolved = Path(prefix_str).resolve()
                if prefix_resolved == Path(prefix_resolved.anchor):
                    continue
                if resolved.is_relative_to(prefix_resolved):
                    return True
        except OSError:
            pass

    return False


def _strip_outer_quotes(token: str) -> str:
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
        return token[1:-1]
    return token


def parse_safe_command(cmd: str | list[str]) -> list[str]:
    """Validate and tokenize a command string or argv list without a shell.

    Rejects shell metacharacters on string commands and enforces the executable allowlist.
    """
    if isinstance(cmd, str):
        stripped = cmd.strip()
        if not stripped:
            raise SandboxSecurityError("Command must not be empty.")
        if "\x00" in stripped:
            raise SandboxSecurityError("Null byte forbidden in command.")
        for meta in SHELL_META_TOKENS:
            if meta in stripped:
                raise SandboxSecurityError(
                    f"Forbidden shell metacharacter {meta!r} in command: {cmd!r}"
                )
        try:
            tokens = shlex.split(stripped, posix=(os.name != "nt"))
        except ValueError as exc:
            raise SandboxSecurityError(f"Malformed command string: {exc}") from exc
        if os.name == "nt":
            tokens = [_strip_outer_quotes(tok) for tok in tokens]
    elif isinstance(cmd, list):
        if not cmd:
            raise SandboxSecurityError("Command argv list must not be empty.")
        tokens = [str(part) for part in cmd]
        for tok in tokens:
            if "\x00" in tok:
                raise SandboxSecurityError("Null byte forbidden in command argument.")
    else:
        raise SandboxSecurityError(f"Unsupported command type: {type(cmd).__name__}")

    if not tokens:
        raise SandboxSecurityError("Parsed command is empty.")

    if not _is_allowed_executable(tokens[0]):
        raise SandboxSecurityError(
            f"Executable {tokens[0]!r} is not in sandbox allowlist: {sorted(ALLOWED_EXECUTABLES)}"
        )

    return tokens


async def _kill_process_tree(proc: asyncio.subprocess.Process) -> None:
    """Best-effort process tree termination on timeout."""
    if proc.returncode is not None:
        return
    if os.name == "nt":
        try:
            killer = await asyncio.create_subprocess_exec(
                "taskkill",
                "/F",
                "/T",
                "/PID",
                str(proc.pid),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(killer.wait(), timeout=5)
        except (OSError, asyncio.TimeoutError):
            pass
    try:
        proc.kill()
    except ProcessLookupError:
        pass


class SandboxBackend(ABC):
    """Abstract execution backend for running untrusted verification commands."""

    name: str = "abstract"

    @abstractmethod
    async def run(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
    ) -> SandboxResult:
        """Execute a validated command inside ``workspace_dir``."""

    async def checkpoint(self, workspace_dir: Path, label: str = "checkpoint") -> str | None:
        """Optional state checkpoint hook (returns opaque snapshot ID if supported)."""
        return None

    async def branch(self, checkpoint_id: str, branch_id: str) -> Path | None:
        """Optional branch hook from a previous checkpoint ID."""
        return None

    async def rollback(self, target: str | Path) -> None:
        """Optional rollback hook."""
        return None

    async def aclose(self) -> None:
        """Optional async teardown hook for sandbox resources."""
        return None


class HardenedSubprocessSandbox(SandboxBackend):
    """Local hardened execution using ``create_subprocess_exec`` and stripped env."""

    name: str = "subprocess"

    async def run(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
    ) -> SandboxResult:
        argv = parse_safe_command(command)
        ws = Path(workspace_dir).resolve()
        env = build_sanitized_env()
        t0 = time.perf_counter()

        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(ws),
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        timed_out = False
        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout_sec,
            )
            exit_code = proc.returncode if proc.returncode is not None else -1
        except asyncio.TimeoutError:
            timed_out = True
            await _kill_process_tree(proc)
            try:
                stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=5)
            except (asyncio.TimeoutError, Exception):
                stdout_b, stderr_b = b"", b""
            exit_code = -1

        duration_ms = int((time.perf_counter() - t0) * 1000)
        return SandboxResult(
            passed=(exit_code == 0 and not timed_out),
            exit_code=exit_code,
            stdout=stdout_b.decode("utf-8", errors="replace"),
            stderr=stderr_b.decode("utf-8", errors="replace"),
            duration_ms=duration_ms,
            backend=self.name,
            command=" ".join(argv),
            timed_out=timed_out,
        )


class DockerSandbox(SandboxBackend):
    """Containerized execution backend using Docker with strict resource/network isolation."""

    name: str = "docker"

    def __init__(self, image: str = "python:3.11-slim") -> None:
        self.image = image

    def is_available(self) -> bool:
        """Return True if Docker CLI is installed and the daemon responds."""
        if shutil.which("docker") is None:
            return False
        try:
            proc = subprocess.run(
                ["docker", "info"],
                capture_output=True,
                timeout=5,
                check=False,
            )
            return proc.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def build_docker_argv(
        self,
        workspace_dir: Path,
        command: list[str] | str,
    ) -> list[str]:
        """Construct a hardened ``docker run`` argv list (never shell=True)."""
        argv = parse_safe_command(command)
        ws = Path(workspace_dir).resolve()
        return [
            "docker",
            "run",
            "--rm",
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=128",
            "--memory=512m",
            "--cpus=1",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid",
            "-v",
            f"{ws}:/workspace",
            "-w",
            "/workspace",
            self.image,
            *argv,
        ]

    async def run(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
    ) -> SandboxResult:
        if not await asyncio.to_thread(self.is_available):
            raise SandboxUnavailableError(
                "Docker daemon is not available. Ensure Docker is installed and running."
            )

        docker_argv = self.build_docker_argv(workspace_dir, command)
        t0 = time.perf_counter()

        proc = await asyncio.create_subprocess_exec(
            *docker_argv,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        timed_out = False
        try:
            stdout_b, stderr_b = await asyncio.wait_for(
                proc.communicate(),
                timeout=timeout_sec,
            )
            exit_code = proc.returncode if proc.returncode is not None else -1
        except asyncio.TimeoutError:
            timed_out = True
            await _kill_process_tree(proc)
            try:
                stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=5)
            except (asyncio.TimeoutError, Exception):
                stdout_b, stderr_b = b"", b""
            exit_code = -1

        duration_ms = int((time.perf_counter() - t0) * 1000)
        return SandboxResult(
            passed=(exit_code == 0 and not timed_out),
            exit_code=exit_code,
            stdout=stdout_b.decode("utf-8", errors="replace"),
            stderr=stderr_b.decode("utf-8", errors="replace"),
            duration_ms=duration_ms,
            backend=self.name,
            command=" ".join(parse_safe_command(command)),
            timed_out=timed_out,
        )


def normalize_posix_command(argv: list[str]) -> list[str]:
    """Normalize a validated command argv for Linux/POSIX execution inside a MicroVM."""
    if not argv:
        raise SandboxSecurityError("Command argv list must not be empty.")

    raw_exe = argv[0]
    exe_name = Path(raw_exe.replace("\\", "/")).name.lower()
    for ext in (".exe", ".cmd", ".bat"):
        if exe_name.endswith(ext):
            exe_name = exe_name[: -len(ext)]

    if exe_name == "python" or exe_name.startswith("python"):
        posix_exe = "python3"
    elif exe_name == "pytest":
        posix_exe = "pytest"
    else:
        posix_exe = exe_name

    normalized: list[str] = [posix_exe]
    prev = ""
    for arg in argv[1:]:
        if prev not in _INLINE_CODE_FLAGS and "\\" in arg:
            if not arg.startswith("-"):
                normalized.append(arg.replace("\\", "/"))
            elif "=" in arg:
                flag, value = arg.split("=", 1)
                if flag not in _INLINE_CODE_FLAGS and "\\" in value:
                    normalized.append(f"{flag}={value.replace(chr(92), '/')}")
                else:
                    normalized.append(arg)
            else:
                normalized.append(arg)
        else:
            normalized.append(arg)
        prev = arg
    return normalized


def _is_excluded_workspace_file(name_lower: str) -> bool:
    return (
        name_lower in _WORKSPACE_EXCLUDED_FILENAMES
        or name_lower.startswith(_WORKSPACE_EXCLUDED_PREFIXES)
        or name_lower.endswith(_WORKSPACE_EXCLUDED_SUFFIXES)
    )


def collect_workspace_files(
    workspace_dir: Path,
    *,
    max_file_bytes: int = MAX_WORKSPACE_FILE_BYTES,
    max_files: int = MAX_WORKSPACE_FILES,
    max_total_bytes: int = MAX_WORKSPACE_TOTAL_BYTES,
) -> dict[str, bytes]:
    """Safely collect regular text workspace files for upload to `/workspace`.

    Excludes VCS/cache/virtualenv/dependency dirs, secret/private-key/credential files
    (case-insensitive), binary/oversized files (>2 MB), aggregate caps, and any
    symlinks/junctions or paths escaping `workspace_dir`.
    """
    root = Path(workspace_dir).resolve()
    if not root.is_dir():
        return {}

    collected: dict[str, bytes] = {}
    total_bytes = 0
    limit_reached = False

    def _walk(current: Path) -> None:
        nonlocal total_bytes, limit_reached
        if limit_reached:
            return
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError:
            return

        for entry in entries:
            if limit_reached:
                return
            name_lower = entry.name.lower()
            if entry.is_symlink():
                # Skip symlinks (even if internal) to avoid escape or duplicate uploads.
                continue

            try:
                resolved = entry.resolve(strict=False)
            except OSError:
                continue
            if not resolved.is_relative_to(root):
                continue
            try:
                rel = resolved.relative_to(root)
            except ValueError:
                continue
            if ".." in rel.parts:
                continue

            if entry.is_dir():
                if name_lower in _WORKSPACE_EXCLUDED_DIRS:
                    continue
                _walk(entry)
                continue

            if not entry.is_file():
                continue

            if _is_excluded_workspace_file(name_lower):
                continue

            try:
                size = entry.stat().st_size
            except OSError:
                continue
            if size > max_file_bytes:
                continue

            try:
                data = entry.read_bytes()
            except OSError:
                continue

            # Skip binary files (null-byte heuristic).
            if b"\x00" in data[:8192]:
                continue

            if len(collected) >= max_files or (total_bytes + len(data)) > max_total_bytes:
                limit_reached = True
                return

            rel_posix = rel.as_posix()
            collected[f"/workspace/{rel_posix}"] = data
            total_bytes += len(data)

    _walk(root)
    return collected


def _extract_stream_text(stream: Any, max_chars: int = MAX_SANDBOX_STREAM_BYTES) -> str:
    """Safely decode a ConTree StreamRepr or string with an upper size cap."""
    if stream is None or stream is Ellipsis:
        return ""
    if hasattr(stream, "as_text") and callable(stream.as_text):
        text = stream.as_text() or ""
    elif isinstance(stream, bytes):
        text = stream.decode("utf-8", errors="replace")
    else:
        text = str(stream)

    if len(text) > max_chars:
        return text[:max_chars] + "\n...[truncated]"
    return text


def _extract_result_state(result: Any) -> tuple[int, bool]:
    """Extract `(exit_code, timed_out)` safely from a ConTree InstanceResult."""
    state = getattr(result, "state", None)
    if state is not None and state is not Ellipsis:
        raw_exit = getattr(state, "exit_code", None)
        timed_out = getattr(state, "timed_out", False) is True
        if isinstance(raw_exit, int) and not isinstance(raw_exit, bool):
            return raw_exit, timed_out
        return (-1, timed_out)

    raw_exit = getattr(result, "exit_code", -1)
    exit_code = raw_exit if (isinstance(raw_exit, int) and not isinstance(raw_exit, bool)) else -1
    timed_out = getattr(result, "timed_out", False) is True
    return exit_code, timed_out


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return round(ordered[low] + (ordered[high] - ordered[low]) * frac, 2)


class NebiusMicroVMSandbox(SandboxBackend):
    """Adapter for Nebius Token Factory Sandboxes (``contree-sdk``) microVM execution."""

    name: str = "nebius_microvm"

    @staticmethod
    def _new_telemetry_stats() -> dict[str, Any]:
        return {
            "cold_image_import_ms": {},
            "cow_snapshot_build_ms": {},
            "total_runs": 0,
            "image_cache_hits": 0,
            "cow_snapshot_runs": 0,
            "cow_snapshot_cache_hits": 0,
            "exec_ms_by_runtime": {},
        }

    def __init__(
        self,
        image: str = "python:3.12-slim",
        *,
        api_key: str | None = None,
        project_id: str | None = None,
        contree_url: str | None = None,
        python_image: str | None = None,
        node_image: str = "node:20-slim",
    ) -> None:
        self.python_image = python_image or image or "python:3.12-slim"
        self.node_image = node_image or "node:20-slim"
        self.image = self.python_image
        self.api_key = os.environ.get("NEBIUS_API_KEY", "") if api_key is None else api_key
        self.project_id = os.environ.get("NEBIUS_AI_PROJECT", "") if project_id is None else project_id
        self.contree_url = (
            os.environ.get("CONTREE_URL", DEFAULT_CONTREE_URL)
            if contree_url is None
            else contree_url
        )
        self._state_lock = threading.Lock()
        self._build_lock = threading.Lock()
        self._image_cache: dict[str, str] = {}
        self._checkpoints: dict[str, object] = {}
        self._telemetry_stats: dict[str, Any] = self._new_telemetry_stats()

    def reset_telemetry(self) -> None:
        """Reset accumulated ConTree microVM telemetry counters."""
        with self._state_lock:
            self._telemetry_stats = self._new_telemetry_stats()

    def get_telemetry_summary(self) -> dict[str, Any]:
        """Return a thread-safe snapshot of ConTree microVM cache & latency telemetry."""
        with self._state_lock:
            cold_imports = {
                k: round(float(v), 2)
                for k, v in self._telemetry_stats["cold_image_import_ms"].items()
            }
            cow_builds = {
                k: round(float(v), 2)
                for k, v in self._telemetry_stats["cow_snapshot_build_ms"].items()
            }
            total_runs = int(self._telemetry_stats["total_runs"])
            image_cache_hits = int(self._telemetry_stats["image_cache_hits"])
            cow_snapshot_runs = int(self._telemetry_stats["cow_snapshot_runs"])
            cow_snapshot_cache_hits = int(self._telemetry_stats["cow_snapshot_cache_hits"])
            exec_by_rt = {
                k: list(v)
                for k, v in self._telemetry_stats["exec_ms_by_runtime"].items()
            }

        by_runtime: dict[str, dict[str, Any]] = {}
        all_exec_ms: list[float] = []
        for rt, samples in sorted(exec_by_rt.items()):
            all_exec_ms.extend(samples)
            by_runtime[rt] = {
                "runs": len(samples),
                "mean_exec_ms": round(sum(samples) / len(samples), 2) if samples else 0.0,
                "p50_exec_ms": _percentile(samples, 50.0),
                "p95_exec_ms": _percentile(samples, 95.0),
            }

        mean_exec_ms = round(sum(all_exec_ms) / len(all_exec_ms), 2) if all_exec_ms else 0.0
        p50_exec_ms = _percentile(all_exec_ms, 50.0)
        p95_exec_ms = _percentile(all_exec_ms, 95.0)

        cow_pytest_speedup_x: float | None = None
        py_mean = by_runtime.get("python", {}).get("mean_exec_ms", 0.0)
        if "python_pytest" in cow_builds and py_mean > 0.0:
            cold_py_import = cold_imports.get("python", 0.0)
            cow_pytest_build = cow_builds["python_pytest"]
            cow_pytest_speedup_x = round(
                (cold_py_import + cow_pytest_build + py_mean) / py_mean,
                2,
            )

        return {
            "total_runs": total_runs,
            "cold_image_import_ms": cold_imports,
            "cow_snapshot_build_ms": cow_builds,
            "image_cache_hits": image_cache_hits,
            "cow_snapshot_runs": cow_snapshot_runs,
            "cow_snapshot_cache_hits": cow_snapshot_cache_hits,
            "mean_exec_ms": mean_exec_ms,
            "p50_exec_ms": p50_exec_ms,
            "p95_exec_ms": p95_exec_ms,
            "by_runtime": by_runtime,
            "cow_pytest_speedup_x": cow_pytest_speedup_x,
        }

    def is_available(self) -> bool:
        """Return True only when ``contree-sdk`` is installed and Nebius ConTree config is set."""
        has_sdk = importlib.util.find_spec("contree_sdk") is not None
        return (
            has_sdk
            and bool(self.api_key)
            and bool(self.project_id)
            and bool(self.contree_url)
        )

    def _select_runtime(self, posix_argv: list[str]) -> tuple[str, str]:
        if posix_argv and posix_argv[0] in {"node", "npm", "npx"}:
            return ("node", self.node_image)
        return ("python", self.python_image)

    @staticmethod
    def _needs_pytest(posix_argv: list[str]) -> bool:
        if not posix_argv:
            return False
        if posix_argv[0] == "pytest":
            return True
        if posix_argv[0] == "python3" and len(posix_argv) >= 3:
            return posix_argv[1] == "-m" and posix_argv[2] == "pytest"
        return False

    def build_session_config(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
    ) -> dict[str, object]:
        """Build the structured payload used to invoke a Nebius microVM session."""
        argv = parse_safe_command(command)
        posix_argv = normalize_posix_command(argv)
        _runtime, image_ref = self._select_runtime(posix_argv)
        return {
            "image": image_ref,
            "contree_url": self.contree_url,
            "project_id": self.project_id,
            "workspace_dir": str(Path(workspace_dir).resolve()),
            "command": posix_argv,
            "timeout_sec": timeout_sec,
            "network_disabled": True,
        }

    def _ensure_base_image(
        self,
        contree_sdk: Any,
        runtime: str,
        base_image_ref: str,
    ) -> tuple[str, bool, float]:
        sync_import_image = getattr(contree_sdk, "sync_import_image", None)
        with self._state_lock:
            if runtime in self._image_cache:
                return self._image_cache[runtime], True, 0.0
        with self._build_lock:
            with self._state_lock:
                if runtime in self._image_cache:
                    return self._image_cache[runtime], True, 0.0
            t_import = time.perf_counter()
            if sync_import_image is not None:
                imported_uuid = sync_import_image(
                    base_image_ref,
                    url=self.contree_url,
                    token=self.api_key,
                    project=self.project_id,
                )
                target = str(imported_uuid)
            else:
                target = base_image_ref
            import_ms = round((time.perf_counter() - t_import) * 1000.0, 2)
            with self._state_lock:
                self._image_cache[runtime] = target
                self._telemetry_stats["cold_image_import_ms"][runtime] = import_ms
            return target, False, import_ms

    def _ensure_pytest_snapshot(
        self,
        contree_sdk: Any,
        base_image_uuid: str,
        timeout_sec: int,
    ) -> tuple[str, bool, float]:
        create_session = getattr(contree_sdk, "create_sync_sandbox_session", None)
        session_cls = getattr(contree_sdk, "ContreeSession", None)
        if create_session is None:
            raise SandboxUnavailableError(
                "Installed contree_sdk does not expose create_sync_sandbox_session."
            )
        with self._state_lock:
            if "python_pytest" in self._image_cache:
                return self._image_cache["python_pytest"], True, 0.0
        with self._build_lock:
            with self._state_lock:
                if "python_pytest" in self._image_cache:
                    return self._image_cache["python_pytest"], True, 0.0
            t_warm = time.perf_counter()
            session_kwargs: dict[str, Any] = {
                "image": base_image_uuid,
                "url": self.contree_url,
                "token": self.api_key,
                "project": self.project_id,
                "network_enabled": True,
            }
            if session_cls is not None:
                session_kwargs["session_type"] = session_cls
            with create_session(**session_kwargs) as warmup_session:
                warm_res = warmup_session.run(
                    "python3",
                    args=("-m", "pip", "install", "-q", "--no-cache-dir", "pytest"),
                    network_enabled=True,
                    disposable=False,
                    timeout=max(timeout_sec, 120),
                    truncate_output_at=MAX_SANDBOX_STREAM_BYTES,
                )
                warm_exit, warm_timeout = _extract_result_state(warm_res)
                if warm_exit != 0 or warm_timeout:
                    warm_err = _extract_stream_text(getattr(warm_res, "stderr", ""))
                    raise SandboxUnavailableError(
                        f"Failed to bootstrap pytest in Nebius ConTree snapshot "
                        f"(exit_code={warm_exit}, timed_out={warm_timeout}): {warm_err[:300]}"
                    )
                snapshot_uuid = getattr(warmup_session, "image_uuid", None)
                snapshot_str = (
                    str(snapshot_uuid).strip()
                    if snapshot_uuid is not None and snapshot_uuid is not Ellipsis
                    else ""
                )
                if not snapshot_str:
                    raise SandboxUnavailableError(
                        "Failed to bootstrap pytest in Nebius ConTree snapshot: "
                        "warmup session did not return a snapshot image_uuid."
                    )
                warmup_ms = round((time.perf_counter() - t_warm) * 1000.0, 2)
                with self._state_lock:
                    self._image_cache["python_pytest"] = snapshot_str
                    self._telemetry_stats["cow_snapshot_build_ms"]["python_pytest"] = warmup_ms
                return snapshot_str, False, warmup_ms

    def _warmup_sync(
        self,
        *,
        include_pytest: bool = True,
        include_node: bool = True,
        timeout_sec: int = 120,
    ) -> dict[str, Any]:
        import contree_sdk  # type: ignore[import-not-found]

        py_image, _py_hit, _py_ms = self._ensure_base_image(
            contree_sdk, "python", self.python_image
        )
        if include_pytest:
            self._ensure_pytest_snapshot(contree_sdk, py_image, timeout_sec)
        if include_node:
            self._ensure_base_image(contree_sdk, "node", self.node_image)
        return self.get_telemetry_summary()

    async def warmup(
        self,
        *,
        include_pytest: bool = True,
        include_node: bool = True,
        timeout_sec: int = 120,
    ) -> dict[str, Any]:
        """Pre-import base runtime images and build the CoW pytest snapshot."""
        if not await asyncio.to_thread(self.is_available):
            raise SandboxUnavailableError(
                "NebiusMicroVMSandbox is unavailable. Install `contree-sdk` "
                "(pip install -e '.[nebius-sandbox]') and configure NEBIUS_API_KEY, "
                "NEBIUS_AI_PROJECT, and CONTREE_URL with Nebius Sandboxes beta access enabled."
            )
        return await asyncio.to_thread(
            self._warmup_sync,
            include_pytest=include_pytest,
            include_node=include_node,
            timeout_sec=timeout_sec,
        )

    def _exec_remote(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
        env: Mapping[str, str] | None = None,
    ) -> SandboxResult:
        import contree_sdk  # type: ignore[import-not-found]

        argv = parse_safe_command(command)
        posix_argv = normalize_posix_command(argv)
        runtime, base_image_ref = self._select_runtime(posix_argv)
        workspace_files = collect_workspace_files(workspace_dir)

        create_session = getattr(contree_sdk, "create_sync_sandbox_session", None)
        session_cls = getattr(contree_sdk, "ContreeSession", None)
        if create_session is None:
            raise SandboxUnavailableError(
                "Installed contree_sdk does not expose create_sync_sandbox_session."
            )

        t0 = time.perf_counter()
        image_cache_hit = False
        image_import_ms = 0.0
        cow_snapshot_used = False
        cow_snapshot_cache_hit = False
        cow_warmup_ms = 0.0
        microvm_exec_ms = 0.0

        try:
            # 1. Import & cache base runtime image UUID (thread-safe)
            target_image, image_cache_hit, image_import_ms = self._ensure_base_image(
                contree_sdk, runtime, base_image_ref
            )

            # 2. Smart ConTree snapshot reuse: bootstrap pytest once on Python slim image (thread-safe)
            if runtime == "python" and self._needs_pytest(posix_argv):
                cow_snapshot_used = True
                target_image, cow_snapshot_cache_hit, cow_warmup_ms = (
                    self._ensure_pytest_snapshot(contree_sdk, target_image, timeout_sec)
                )

            # 3. Build sanitized Linux MicroVM environment (zero host secrets / Windows paths)
            remote_env: dict[str, str] = {
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONUNBUFFERED": "1",
                "PYTHONPATH": "/workspace",
                "HOME": "/tmp",
                "TMPDIR": "/tmp",
                "LANG": "C.UTF-8",
            }
            if env:
                for key, value in env.items():
                    if not _is_secret_env_var(key):
                        remote_env[key] = value

            # 4. Execute untrusted command in disposable, network-isolated MicroVM
            run_session_kwargs: dict[str, Any] = {
                "image": target_image,
                "url": self.contree_url,
                "token": self.api_key,
                "project": self.project_id,
                "network_enabled": False,
            }
            if session_cls is not None:
                run_session_kwargs["session_type"] = session_cls

            t_exec = time.perf_counter()
            with create_session(**run_session_kwargs) as session:
                result = session.run(
                    posix_argv[0],
                    args=tuple(posix_argv[1:]),
                    cwd="/workspace",
                    env=remote_env,
                    files=workspace_files or None,
                    network_enabled=False,
                    timeout=timeout_sec,
                    disposable=True,
                    truncate_output_at=MAX_SANDBOX_STREAM_BYTES,
                )
            microvm_exec_ms = round((time.perf_counter() - t_exec) * 1000.0, 2)
        except (SandboxSecurityError, SandboxUnavailableError):
            raise
        except Exception as exc:
            is_timeout = isinstance(exc, TimeoutError) or (
                "timeout" in type(exc).__name__.lower()
                or "timedout" in type(exc).__name__.lower()
            )
            if is_timeout:
                duration_ms = int((time.perf_counter() - t0) * 1000)
                return SandboxResult(
                    passed=False,
                    exit_code=-1,
                    stdout="",
                    stderr=f"Nebius MicroVM sandbox timed out after {timeout_sec}s: {exc}",
                    duration_ms=duration_ms,
                    backend=self.name,
                    command=" ".join(posix_argv),
                    timed_out=True,
                )
            raise SandboxUnavailableError(
                f"Nebius ConTree execution failed: {exc}"
            ) from exc

        with self._state_lock:
            self._telemetry_stats["total_runs"] += 1
            if image_cache_hit:
                self._telemetry_stats["image_cache_hits"] += 1
            if cow_snapshot_used:
                self._telemetry_stats["cow_snapshot_runs"] += 1
            if cow_snapshot_cache_hit:
                self._telemetry_stats["cow_snapshot_cache_hits"] += 1
            self._telemetry_stats["exec_ms_by_runtime"].setdefault(runtime, []).append(
                microvm_exec_ms
            )

        exit_code, timed_out = _extract_result_state(result)
        stdout = _extract_stream_text(getattr(result, "stdout", ""))
        stderr = _extract_stream_text(getattr(result, "stderr", ""))
        duration_ms = int((time.perf_counter() - t0) * 1000)
        return SandboxResult(
            passed=(exit_code == 0 and not timed_out),
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            duration_ms=duration_ms,
            backend=self.name,
            command=" ".join(posix_argv),
            timed_out=timed_out,
            telemetry={
                "runtime": runtime,
                "image_cache_hit": image_cache_hit,
                "cow_snapshot_used": cow_snapshot_used,
                "cow_snapshot_cache_hit": cow_snapshot_cache_hit,
                "image_import_ms": round(image_import_ms, 2),
                "cow_warmup_ms": round(cow_warmup_ms, 2),
                "microvm_exec_ms": round(microvm_exec_ms, 2),
                "files_uploaded": len(workspace_files),
            },
        )

    async def run(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
    ) -> SandboxResult:
        if not await asyncio.to_thread(self.is_available):
            raise SandboxUnavailableError(
                "NebiusMicroVMSandbox is unavailable. Install `contree-sdk` "
                "(pip install -e '.[nebius-sandbox]') and configure NEBIUS_API_KEY, "
                "NEBIUS_AI_PROJECT, and CONTREE_URL with Nebius Sandboxes beta access enabled."
            )

        is_warm = False
        try:
            posix_argv = normalize_posix_command(parse_safe_command(command))
            runtime, _img = self._select_runtime(posix_argv)
            needs_pytest = runtime == "python" and self._needs_pytest(posix_argv)
            with self._state_lock:
                is_warm = (runtime in self._image_cache) and (
                    not needs_pytest or "python_pytest" in self._image_cache
                )
        except SandboxSecurityError:
            is_warm = True

        outer_timeout = (timeout_sec + 30) if is_warm else max(timeout_sec + 120, 180)

        t0 = time.perf_counter()
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self._exec_remote,
                    Path(workspace_dir),
                    command,
                    timeout_sec,
                    None,
                ),
                timeout=outer_timeout,
            )
        except asyncio.TimeoutError:
            duration_ms = int((time.perf_counter() - t0) * 1000)
            try:
                cmd_str = " ".join(normalize_posix_command(parse_safe_command(command)))
            except SandboxSecurityError:
                cmd_str = command if isinstance(command, str) else " ".join(command)
            return SandboxResult(
                passed=False,
                exit_code=-1,
                stdout="",
                stderr=f"Nebius MicroVM sandbox timed out after {timeout_sec}s",
                duration_ms=duration_ms,
                backend=self.name,
                command=cmd_str,
                timed_out=True,
            )

    async def aclose(self) -> None:
        with self._state_lock:
            self._image_cache.clear()
            self._checkpoints.clear()


def _build_nebius_sandbox(settings: Settings | None = None) -> NebiusMicroVMSandbox:
    if settings is None:
        return NebiusMicroVMSandbox()
    return NebiusMicroVMSandbox(
        api_key=settings.nebius_api_key if settings.nebius_api_key is not None else os.environ.get("NEBIUS_API_KEY", ""),
        project_id=settings.nebius_ai_project or os.environ.get("NEBIUS_AI_PROJECT", ""),
        contree_url=settings.contree_url or os.environ.get("CONTREE_URL", DEFAULT_CONTREE_URL),
        python_image=settings.contree_python_image,
        node_image=settings.contree_node_image,
    )


def create_sandbox(
    preferred: str = "auto",
    *,
    settings: Settings | None = None,
) -> SandboxBackend:
    """Instantiate the best available sandbox backend.

    ``auto`` order: Nebius microVM -> Docker -> HardenedSubprocessSandbox.
    """
    choice = (preferred or "auto").strip().lower()
    if choice == "auto" and settings is not None:
        configured = (settings.sandbox_backend or "auto").strip().lower()
        if configured and configured != "auto":
            choice = configured

    if choice in {"nebius", "nebius_microvm"}:
        return _build_nebius_sandbox(settings)
    if choice == "docker":
        return DockerSandbox()
    if choice in {"subprocess", "local"}:
        return HardenedSubprocessSandbox()
    if choice != "auto":
        raise ValueError(
            f"Unknown sandbox backend {preferred!r}; expected auto, nebius_microvm, docker, or subprocess."
        )

    nebius = _build_nebius_sandbox(settings)
    if nebius.is_available():
        return nebius

    docker = DockerSandbox()
    if docker.is_available():
        return docker

    return HardenedSubprocessSandbox()
