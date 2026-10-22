"""
MEUTON Coding Agent - Safe code creation, execution, and debugging.
Uses a controlled subprocess runner with timeouts and allowlisted operations.
"""

import os
import re
import sys
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, List, Dict, Any
from enum import Enum


class ExecutionStatus(Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    TIMEOUT = "timeout"
    PERMISSION_DENIED = "permission_denied"
    INVALID_PATH = "invalid_path"


@dataclass
class ExecutionResult:
    status: ExecutionStatus
    stdout: str = ""
    stderr: str = ""
    exit_code: int = -1
    error_message: str = ""
    timed_out: bool = False


@dataclass
class CodeActionResult:
    operation: str
    success: bool
    message: str
    file_path: Optional[str] = None
    execution: Optional[ExecutionResult] = None


ALLOWED_FILE_EXTENSIONS = {".py", ".txt", ".md", ".json", ".yaml", ".yml"}
DEFAULT_WORKSPACE_TIMEOUT = 30
DEFAULT_OUTPUT_LIMIT = 10000


class CodingAgent:
    """Safe coding agent for file creation, execution, and debugging."""

    def __init__(self, workspace: Optional[str] = None, timeout: int = DEFAULT_WORKSPACE_TIMEOUT):
        self.workspace: Path = Path(workspace or _get_default_workspace()).resolve()
        self.timeout = timeout
        self._ensure_workspace()

    def _ensure_workspace(self) -> None:
        self.workspace.mkdir(parents=True, exist_ok=True)

    @property
    def workspace_path(self) -> str:
        return str(self.workspace)

    def create_file(self, filename: str, content: str, subdirectory: Optional[str] = None) -> CodeActionResult:
        safe_name = self._sanitize_filename(filename)
        if safe_name is None:
            return CodeActionResult(
                operation="create_file",
                success=False,
                message=f"Invalid filename: {filename}",
            )

        if Path(safe_name).suffix.lower() not in ALLOWED_FILE_EXTENSIONS:
            return CodeActionResult(
                operation="create_file",
                success=False,
                message=f"File type not allowed: {Path(safe_name).suffix}",
            )

        target_dir = self.workspace
        if subdirectory:
            target_dir = self._sanitize_subdirectory(subdirectory)
            if target_dir is None:
                return CodeActionResult(
                    operation="create_file",
                    success=False,
                    message=f"Invalid subdirectory: {subdirectory}",
                )

        file_path = target_dir / safe_name

        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content, encoding="utf-8")
            return CodeActionResult(
                operation="create_file",
                success=True,
                message=f"Created {file_path.name}",
                file_path=str(file_path),
            )
        except PermissionError:
            return CodeActionResult(
                operation="create_file",
                success=False,
                message="Permission denied: cannot write file",
                file_path=str(file_path),
            )
        except Exception as e:
            return CodeActionResult(
                operation="create_file",
                success=False,
                message=f"Failed to create file: {e}",
            )

    def read_file(self, filename: str) -> CodeActionResult:
        safe_name = self._sanitize_filename(filename)
        if safe_name is None:
            return CodeActionResult(
                operation="read_file",
                success=False,
                message=f"Invalid filename: {filename}",
            )

        file_path = self.workspace / safe_name

        if not file_path.exists():
            return CodeActionResult(
                operation="read_file",
                success=False,
                message=f"File not found: {file_path.name}",
            )

        try:
            content = file_path.read_text(encoding="utf-8")
            return CodeActionResult(
                operation="read_file",
                success=True,
                message=f"Read {file_path.name} ({len(content)} chars)",
                file_path=str(file_path),
            )
        except PermissionError:
            return CodeActionResult(
                operation="read_file",
                success=False,
                message="Permission denied",
                file_path=str(file_path),
            )
        except Exception as e:
            return CodeActionResult(
                operation="read_file",
                success=False,
                message=f"Failed to read file: {e}",
            )

    def list_files(self) -> List[str]:
        return [f.name for f in self.workspace.iterdir() if f.is_file()]

    def execute_python(self, filename: str = None, code: str = None, timeout: Optional[int] = None) -> ExecutionResult:
        effective_timeout = timeout or self.timeout

        if code is not None:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".py", dir=self.workspace, delete=False) as f:
                f.write(code)
                temp_filename = f.name
                temp_path = Path(temp_filename)
            try:
                return self._run_subprocess(
                    [sys.executable, str(temp_path)],
                    cwd=self.workspace,
                    timeout=effective_timeout,
                )
            finally:
                temp_path.unlink(missing_ok=True)
        elif filename is not None:
            safe_name = self._sanitize_filename(filename)
            if safe_name is None:
                return ExecutionResult(
                    status=ExecutionStatus.INVALID_PATH,
                    error_message=f"Invalid filename: {filename}",
                )
            file_path = self.workspace / safe_name
            if not file_path.exists():
                return ExecutionResult(
                    status=ExecutionStatus.INVALID_PATH,
                    error_message=f"File not found: {filename}",
                )
            if file_path.suffix.lower() not in ALLOWED_FILE_EXTENSIONS:
                return ExecutionResult(
                    status=ExecutionStatus.PERMISSION_DENIED,
                    error_message=f"File type not allowed: {file_path.suffix}",
                )
            return self._run_subprocess(
                [sys.executable, str(file_path)],
                cwd=self.workspace,
                timeout=effective_timeout,
            )
        else:
            return ExecutionResult(
                status=ExecutionStatus.INVALID_PATH,
                error_message="Must provide either filename or code",
            )

    def _run_subprocess(self, cmd: List[str], cwd: Path, timeout: int) -> ExecutionResult:
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=str(cwd),
            )
            stdout, stderr = proc.communicate(timeout=timeout)
            return ExecutionResult(
                status=ExecutionStatus.SUCCESS if proc.returncode == 0 else ExecutionStatus.FAILURE,
                stdout=stdout[:DEFAULT_OUTPUT_LIMIT] if stdout else "",
                stderr=stderr[:DEFAULT_OUTPUT_LIMIT] if stderr else "",
                exit_code=proc.returncode,
            )
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            return ExecutionResult(
                status=ExecutionStatus.TIMEOUT,
                stdout="",
                stderr="",
                exit_code=-1,
                error_message=f"Execution timed out after {timeout}s",
                timed_out=True,
            )
        except PermissionError:
            return ExecutionResult(
                status=ExecutionStatus.PERMISSION_DENIED,
                error_message="Permission denied when executing",
            )
        except Exception as e:
            return ExecutionResult(
                status=ExecutionStatus.FAILURE,
                error_message=str(e),
            )

    def execute_command(self, command: str, timeout: Optional[int] = None) -> ExecutionResult:
        allowlisted_cmds = {
            "pip list": [sys.executable, "-m", "pip", "list"],
            "python --version": [sys.executable, "--version"],
            "ls": ["cmd", "/c", "dir"],
        }
        cmd = allowlisted_cmds.get(command.strip().lower())
        if not cmd:
            return ExecutionResult(
                status=ExecutionStatus.PERMISSION_DENIED,
                error_message=f"Command not in allowlist: {command}",
            )
        return self._run_subprocess(cmd, self.workspace, timeout or self.timeout)

    def fix_syntax_error(self, filename: str, error_message: str) -> Optional[str]:
        safe_name = self._sanitize_filename(filename)
        if safe_name is None:
            return None

        file_path = self.workspace / safe_name
        if not file_path.exists():
            return None

        try:
            content = file_path.read_text(encoding="utf-8")
        except Exception:
            return None

        lines = content.split("\n")
        error_match = re.search(r"line (\d+)", error_message)
        if error_match:
            line_num = int(error_match.group(1))
            if 1 <= line_num <= len(lines):
                if "indentation" in error_message.lower():
                    lines[line_num - 1] = lines[line_num - 1].replace("    ", "", 1)
                elif "unexpected" in error_message.lower():
                    lines[line_num - 1] = lines[line_num - 1].replace("  ", "").strip()

        return "\n".join(lines)

    def _sanitize_filename(self, filename: str) -> Optional[str]:
        if not filename or not filename.strip():
            return None
        basename = os.path.basename(filename)
        if not basename or basename.startswith("."):
            return None
        if "/" in filename or "\\" in filename:
            return None
        if ".." in filename:
            return None
        safe = re.sub(r'[^\w\-.]', '_', basename)
        if not safe or safe.startswith("."):
            return None
        return safe

    def _sanitize_subdirectory(self, subdirectory: str) -> Optional[Path]:
        if not subdirectory or not subdirectory.strip():
            return self.workspace
        has_traversal = ".." in subdirectory
        safe_parts = []
        for part in subdirectory.replace("\\", "/").split("/"):
            if part and part != "." and ".." not in part:
                safe = re.sub(r'[^\w\-.]', '_', part)
                if safe:
                    safe_parts.append(safe)
        if not safe_parts or has_traversal:
            return None
        target = self.workspace.joinpath(*safe_parts)
        try:
            resolved = target.resolve()
            if str(resolved).startswith(str(self.workspace.resolve())):
                return target
        except Exception:
            pass
        return None


def _get_default_workspace() -> Path:
    project_root = Path(__file__).parent.parent
    workspace = project_root / "workspace"
    return workspace
