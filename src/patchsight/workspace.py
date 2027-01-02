"""Safe repository workspace tools and isolated branch/worktree management."""

from __future__ import annotations

import difflib
import fnmatch
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable


DEFAULT_IGNORE_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "__pycache__",
        ".pytest_cache",
        "dist",
        "build",
    }
)


class WorkspaceSecurityError(Exception):
    """Raised when a workspace operation attempts path traversal or forbidden access."""


class WorkspaceEditError(ValueError):
    """Raised when an exact-match file edit cannot be applied unambiguously."""


def _is_binary_sample(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def _run_git(args: list[str], cwd: Path, *, input_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    """Run git safely via argv list (never shell=True)."""
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        input=input_bytes,
        capture_output=True,
        check=False,
    )


def _rmtree_force(path: Path) -> None:
    """Remove a directory tree, clearing read-only bits (e.g. Windows .git/objects/*)."""

    def _on_err(func: object, target: str, _exc: BaseException) -> None:
        try:
            os.chmod(target, stat.S_IWRITE)
            if callable(func):
                func(target)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_on_err)
    else:
        shutil.rmtree(path, onerror=_on_err)


def _is_windows_drive_prefix(raw: str) -> bool:
    return len(raw) >= 2 and raw[0].isalpha() and raw[1] == ":"


class RepoWorkspace:
    """Sandboxed repository view with path-traversal protection and surgical editing."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        if not self.root.exists():
            raise FileNotFoundError(f"Workspace root does not exist: {self.root}")

    def resolve_safe(
        self,
        rel_path: str | Path,
        *,
        for_write: bool = False,
        allow_git_write: bool = False,
        allow_git_read: bool = False,
    ) -> Path:
        """Resolve a relative path strictly inside ``self.root`` and block symlink escapes.

        Raises ``WorkspaceSecurityError`` on traversal attempts, external absolute paths,
        UNC paths, Windows ADS / drive-relative paths, null bytes, or disallowed ``.git/`` access.
        """
        raw = str(rel_path)
        if "\x00" in raw:
            raise WorkspaceSecurityError(f"Null byte forbidden in path: {raw!r}")

        if raw.startswith("\\\\") or raw.startswith("//"):
            raise WorkspaceSecurityError(f"UNC paths are forbidden: {raw!r}")

        has_drive = _is_windows_drive_prefix(raw)
        if has_drive and (len(raw) == 2 or raw[2] not in ("\\", "/")):
            raise WorkspaceSecurityError(f"Drive-relative paths are forbidden: {raw!r}")

        rest = raw[2:] if has_drive else raw
        if ":" in rest:
            raise WorkspaceSecurityError(
                f"Alternate data stream or colon syntax forbidden in path: {raw!r}"
            )

        candidate_input = Path(raw)
        if candidate_input.is_absolute():
            resolved = candidate_input.resolve()
        else:
            resolved = (self.root / candidate_input).resolve()

        try:
            rel = resolved.relative_to(self.root)
        except ValueError as exc:
            raise WorkspaceSecurityError(
                f"Path escapes workspace root ({self.root}): {rel_path}"
            ) from exc

        parts_lower = [part.lower() for part in rel.parts]
        if ".git" in parts_lower:
            if for_write and not allow_git_write:
                raise WorkspaceSecurityError(
                    f"Writes inside .git/ are forbidden: {rel_path}"
                )
            if not for_write and not allow_git_read:
                raise WorkspaceSecurityError(
                    f"Reads inside .git/ are forbidden: {rel_path}"
                )

        return resolved

    def _to_rel_posix(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def list_files(
        self,
        max_files: int = 200,
        ignore_dirs: Iterable[str] | None = None,
    ) -> list[str]:
        """List workspace files deterministically while skipping ignored directories."""
        ignored = set(DEFAULT_IGNORE_DIRS if ignore_dirs is None else ignore_dirs)
        results: list[str] = []

        for current_root, dirs, files in self.root.walk() if hasattr(Path, "walk") else _os_walk(self.root):
            dirs[:] = sorted(d for d in dirs if d not in ignored)
            for fname in sorted(files):
                fpath = Path(current_root) / fname
                try:
                    rel = fpath.resolve().relative_to(self.root).as_posix()
                except ValueError:
                    continue
                results.append(rel)
                if len(results) >= max_files:
                    return results

        return results

    def search_code(
        self,
        pattern: str,
        glob: str | None = None,
        max_matches: int = 50,
    ) -> list[dict[str, object]]:
        """Pure-Python regex search across workspace text files (zero shell calls)."""
        regex = re.compile(pattern)
        matches: list[dict[str, object]] = []

        for rel in self.list_files(max_files=5000):
            if glob and not (
                fnmatch.fnmatch(rel, glob) or fnmatch.fnmatch(Path(rel).name, glob)
            ):
                continue

            try:
                fpath = self.resolve_safe(rel)
                raw = fpath.read_bytes()
            except (WorkspaceSecurityError, OSError):
                continue

            if _is_binary_sample(raw):
                continue

            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue

            for idx, line in enumerate(text.splitlines(), start=1):
                if regex.search(line):
                    matches.append({"file": rel, "line": idx, "text": line})
                    if len(matches) >= max_matches:
                        return matches

        return matches

    def read_file(
        self,
        rel_path: str,
        start_line: int = 1,
        end_line: int = 200,
    ) -> str:
        """Read a 1-indexed line-numbered slice with a total line count header."""
        if start_line < 1:
            start_line = 1
        if end_line < start_line:
            end_line = start_line

        fpath = self.resolve_safe(rel_path)
        if not fpath.is_file():
            raise FileNotFoundError(f"File not found: {rel_path}")

        content = fpath.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        total = len(lines)

        if total == 0:
            return f"# {self._to_rel_posix(fpath)} (empty file, 0 lines)"

        actual_start = min(start_line, total)
        actual_end = min(end_line, total)
        header = f"# {self._to_rel_posix(fpath)} (lines {actual_start}-{actual_end} of {total})"
        width = max(len(str(actual_end)), 1)
        body = [
            f"{line_no:>{width}} | {lines[line_no - 1]}"
            for line_no in range(actual_start, actual_end + 1)
        ]
        return "\n".join([header, *body])

    def edit_file(self, rel_path: str, old_str: str, new_str: str) -> dict[str, object]:
        """Perform a surgical exact-match replacement inside the workspace.

        Raises ``WorkspaceEditError`` if ``old_str`` is empty, missing, or ambiguous (>1 match).
        """
        if not old_str:
            raise WorkspaceEditError("old_str must be non-empty.")

        fpath = self.resolve_safe(rel_path, for_write=True)
        if not fpath.is_file():
            raise FileNotFoundError(f"File not found: {rel_path}")

        original = fpath.read_text(encoding="utf-8")
        count = original.count(old_str)
        if count == 0:
            raise WorkspaceEditError(
                f"old_str not found in {rel_path}; provide an exact matching snippet."
            )
        if count > 1:
            raise WorkspaceEditError(
                f"old_str matched {count} locations in {rel_path}; provide more surrounding context."
            )

        updated = original.replace(old_str, new_str, 1)
        fpath.write_text(updated, encoding="utf-8")

        rel_posix = self._to_rel_posix(fpath)
        diff_lines = list(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                updated.splitlines(keepends=True),
                fromfile=f"a/{rel_posix}",
                tofile=f"b/{rel_posix}",
            )
        )
        return {
            "file": rel_posix,
            "replacements": 1,
            "diff": "".join(diff_lines),
        }

    def git_diff(self) -> str:
        """Return ``git diff`` output safely (empty string if not a git repo)."""
        proc = _run_git(["diff"], cwd=self.root)
        if proc.returncode != 0:
            return ""
        return proc.stdout.decode("utf-8", errors="replace")

    def modified_files(self) -> list[str]:
        """Return modified/untracked relative paths from ``git status --porcelain``."""
        proc = _run_git(["status", "--porcelain"], cwd=self.root)
        if proc.returncode != 0:
            return []
        files: list[str] = []
        for raw_line in proc.stdout.decode("utf-8", errors="replace").splitlines():
            if len(raw_line) < 4:
                continue
            entry = raw_line[3:].strip()
            if " -> " in entry:
                entry = entry.split(" -> ", 1)[1].strip()
            if entry:
                files.append(entry.replace("\\", "/"))
        return files


def _os_walk(root: Path):
    import os

    return os.walk(root)


class WorktreeBranchManager:
    """Manages isolated checkpoint/branch workspaces for parallel candidate repairs."""

    def __init__(self, base_repo: Path | str) -> None:
        self.base_repo = Path(base_repo).resolve()
        if not self.base_repo.exists():
            raise FileNotFoundError(f"Base repository does not exist: {self.base_repo}")
        self._branches: dict[str, tuple[Path, bool]] = {}

    def _is_git_repo(self) -> bool:
        if not (self.base_repo / ".git").exists():
            return False
        proc = _run_git(["rev-parse", "--is-inside-work-tree"], cwd=self.base_repo)
        return proc.returncode == 0 and proc.stdout.decode("utf-8", errors="ignore").strip() == "true"

    def _has_commits(self) -> bool:
        proc = _run_git(["rev-parse", "--verify", "HEAD"], cwd=self.base_repo)
        return proc.returncode == 0

    def _overlay_dirty_files(self, dest_dir: Path) -> None:
        """Copy uncommitted modifications and untracked files onto a detached worktree."""
        proc = _run_git(["status", "--porcelain", "-z", "-uall"], cwd=self.base_repo)
        if proc.returncode != 0:
            return

        dest_resolved = dest_dir.resolve()
        entries = proc.stdout.decode("utf-8", errors="replace").split("\x00")
        idx = 0
        while idx < len(entries):
            raw_entry = entries[idx]
            idx += 1
            if len(raw_entry) < 4:
                continue
            status = raw_entry[:2]
            entry = raw_entry[3:]
            # In -z mode, rename/copy records are followed by the source path token.
            if ("R" in status or "C" in status) and idx < len(entries):
                idx += 1
            if not entry:
                continue

            src = self.base_repo / entry
            dst = dest_dir / entry
            try:
                dst_resolved = dst.resolve()
                if not dst_resolved.is_relative_to(dest_resolved):
                    continue
            except OSError:
                continue

            if "D" in status and not src.exists():
                if dst.is_file() or dst.is_symlink():
                    dst.unlink(missing_ok=True)
                continue

            if src.is_symlink():
                try:
                    if not src.resolve().is_relative_to(self.base_repo):
                        continue
                except OSError:
                    continue

            try:
                src_resolved = src.resolve()
                if not src_resolved.is_relative_to(self.base_repo):
                    continue
            except OSError:
                continue

            if src.is_file():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

    def create_branch(self, branch_id: str) -> Path:
        """Create an isolated workspace directory for ``branch_id``."""
        if branch_id in self._branches:
            raise ValueError(f"Branch already exists: {branch_id}")

        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", branch_id)[:32] or "branch"
        temp_dir = Path(tempfile.mkdtemp(prefix=f"patchsight_{safe_id}_")).resolve()

        if self._is_git_repo() and self._has_commits():
            # git worktree add requires the target directory not to exist or be empty
            _rmtree_force(temp_dir)
            proc = _run_git(
                ["worktree", "add", "--detach", str(temp_dir), "HEAD"],
                cwd=self.base_repo,
            )
            if proc.returncode == 0:
                self._overlay_dirty_files(temp_dir)
                self._branches[branch_id] = (temp_dir, True)
                return temp_dir
            temp_dir.mkdir(parents=True, exist_ok=True)

        # Fallback: isolated copytree + local git init so git diff works identically.
        shutil.copytree(
            self.base_repo,
            temp_dir,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(*DEFAULT_IGNORE_DIRS),
        )
        _run_git(["init"], cwd=temp_dir)
        _run_git(["config", "user.email", "patchsight@local"], cwd=temp_dir)
        _run_git(["config", "user.name", "PatchSight"], cwd=temp_dir)
        _run_git(["add", "-A"], cwd=temp_dir)
        _run_git(["commit", "--allow-empty", "-m", "patchsight baseline"], cwd=temp_dir)
        self._branches[branch_id] = (temp_dir, False)
        return temp_dir

    def get_branch_path(self, branch_id: str) -> Path:
        """Return the directory path for an active branch."""
        return self._branches[branch_id][0]

    def get_branch_diff(self, branch_id: str) -> str:
        """Return unified ``git diff`` for the given branch workspace."""
        branch_path = self.get_branch_path(branch_id)
        return RepoWorkspace(branch_path).git_diff()

    def cleanup_branch(self, branch_id: str) -> None:
        """Remove an isolated branch workspace and prune git worktree metadata."""
        entry = self._branches.pop(branch_id, None)
        if entry is None:
            return
        branch_path, is_worktree = entry
        if is_worktree:
            _run_git(["worktree", "remove", "--force", str(branch_path)], cwd=self.base_repo)
            _run_git(["worktree", "prune"], cwd=self.base_repo)
        if branch_path.exists():
            _rmtree_force(branch_path)

    def cleanup_all(self) -> None:
        """Clean up all active branch workspaces."""
        for branch_id in list(self._branches.keys()):
            self.cleanup_branch(branch_id)

    def apply_patch_to_base(self, patch_diff: str) -> bool:
        """Apply a verified unified patch diff cleanly to ``base_repo`` via ``git apply``."""
        if not patch_diff or not patch_diff.strip():
            return False

        normalized = patch_diff if patch_diff.endswith("\n") else patch_diff + "\n"
        patch_bytes = normalized.encode("utf-8")

        prefix_proc = _run_git(["rev-parse", "--show-prefix"], cwd=self.base_repo)
        prefix = (
            prefix_proc.stdout.decode("utf-8", errors="replace").strip().rstrip("/")
            if prefix_proc.returncode == 0
            else ""
        )
        dir_args = [f"--directory={prefix}"] if prefix else []

        check = _run_git(["apply", *dir_args, "--check", "-"], cwd=self.base_repo, input_bytes=patch_bytes)
        if check.returncode != 0:
            return False

        applied = _run_git(["apply", *dir_args, "-"], cwd=self.base_repo, input_bytes=patch_bytes)
        return applied.returncode == 0
