"""Hardened execution sandboxes (subprocess, Docker, Nebius microVM adapter)."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
import time
from abc import ABC, abstractmethod
from collections.abc import Mapping
from pathlib import Path

from patchsight.models import SandboxResult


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
)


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


class NebiusMicroVMSandbox(SandboxBackend):
    """Adapter for Nebius Sandboxes (``contree-sdk``) microVM execution."""

    name: str = "nebius_microvm"

    def __init__(
        self,
        image: str = "python:3.11-slim",
        api_key: str | None = None,
        project_id: str | None = None,
    ) -> None:
        self.image = image
        self.api_key = api_key or os.environ.get("NEBIUS_API_KEY", "")
        self.project_id = project_id or os.environ.get("NEBIUS_AI_PROJECT", "")
        self._checkpoints: dict[str, object] = {}

    def is_available(self) -> bool:
        """Return True only when ``contree-sdk`` is installed and Nebius credentials are set."""
        has_sdk = importlib.util.find_spec("contree_sdk") is not None
        return has_sdk and bool(self.api_key) and bool(self.project_id)

    def build_session_config(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
    ) -> dict[str, object]:
        """Build the structured payload used to invoke a Nebius microVM session."""
        argv = parse_safe_command(command)
        return {
            "image": self.image,
            "project_id": self.project_id,
            "workspace_dir": str(Path(workspace_dir).resolve()),
            "command": argv,
            "timeout_sec": timeout_sec,
            "network_disabled": True,
        }

    async def run(
        self,
        workspace_dir: Path,
        command: list[str] | str,
        timeout_sec: int = 30,
    ) -> SandboxResult:
        if not await asyncio.to_thread(self.is_available):
            raise SandboxUnavailableError(
                "NebiusMicroVMSandbox is unavailable. Install `contree-sdk` "
                "(pip install -e '.[nebius-sandbox]') and configure NEBIUS_API_KEY "
                "+ NEBIUS_AI_PROJECT with Nebius Sandboxes beta access enabled."
            )

        cfg = self.build_session_config(workspace_dir, command, timeout_sec)
        argv: list[str] = cfg["command"]  # type: ignore[assignment]
        t0 = time.perf_counter()

        def _exec_remote() -> SandboxResult:
            import contree_sdk  # type: ignore[import-not-found]

            import_image = getattr(contree_sdk, "sync_import_image", None)
            create_session = getattr(contree_sdk, "create_sandbox_session", None)
            if create_session is None:
                raise SandboxUnavailableError(
                    "Installed contree_sdk does not expose create_sandbox_session."
                )

            base_img = import_image(self.image) if import_image else self.image
            with create_session(
                image=base_img,
                api_key=self.api_key,
                project=self.project_id,
                timeout=timeout_sec,
            ) as session:
                if hasattr(session, "sync_dir"):
                    session.sync_dir(str(workspace_dir), "/workspace")
                result = session.run(argv, cwd="/workspace", timeout=timeout_sec)
                stdout = getattr(result, "stdout", "") or ""
                stderr = getattr(result, "stderr", "") or ""
                exit_code = int(getattr(result, "exit_code", -1))
                timed_out = bool(getattr(result, "timed_out", False))
                duration_ms = int((time.perf_counter() - t0) * 1000)
                return SandboxResult(
                    passed=(exit_code == 0 and not timed_out),
                    exit_code=exit_code,
                    stdout=stdout,
                    stderr=stderr,
                    duration_ms=duration_ms,
                    backend=self.name,
                    command=" ".join(argv),
                    timed_out=timed_out,
                )

        return await asyncio.to_thread(_exec_remote)


def create_sandbox(preferred: str = "auto") -> SandboxBackend:
    """Instantiate the best available sandbox backend.

    ``auto`` order: Nebius microVM -> Docker -> HardenedSubprocessSandbox.
    """
    choice = preferred.strip().lower()
    if choice in {"nebius", "nebius_microvm"}:
        return NebiusMicroVMSandbox()
    if choice == "docker":
        return DockerSandbox()
    if choice in {"subprocess", "local"}:
        return HardenedSubprocessSandbox()
    if choice != "auto":
        raise ValueError(
            f"Unknown sandbox backend {preferred!r}; expected auto, nebius, docker, or subprocess."
        )

    nebius = NebiusMicroVMSandbox()
    if nebius.is_available():
        return nebius

    docker = DockerSandbox()
    if docker.is_available():
        return docker

    return HardenedSubprocessSandbox()
