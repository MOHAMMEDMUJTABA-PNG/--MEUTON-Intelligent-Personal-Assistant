"""
MEUTON Coding Agent Tests
Run with: python tests/test_coding_agent.py
"""

import sys
import os
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.coding_agent import (
    CodingAgent,
    ExecutionResult,
    ExecutionStatus,
    ALLOWED_FILE_EXTENSIONS,
    DEFAULT_WORKSPACE_TIMEOUT,
)


def setup_workspace():
    temp_dir = tempfile.mkdtemp()
    workspace = Path(temp_dir) / "workspace"
    workspace.mkdir()
    return workspace, temp_dir


def teardown_workspace(temp_dir):
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_coding_agent_init():
    """Test CodingAgent initialization."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))
        assert agent.workspace.exists()
        assert agent.timeout == DEFAULT_WORKSPACE_TIMEOUT
        print("  ✅ CodingAgent initialization")
    finally:
        teardown_workspace(temp_dir)


def test_create_file():
    """Test creating a Python file."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        content = "print('Hello from Meuton!')"
        result = agent.create_file("hello.py", content)

        assert result.success is True
        assert result.file_path is not None
        assert Path(result.file_path).exists()
        print("  ✅ Create file")
    finally:
        teardown_workspace(temp_dir)


def test_create_file_invalid_extension():
    """Test creating a file with disallowed extension."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        result = agent.create_file("malware.exe", "binary content")
        assert result.success is False
        assert "not allowed" in result.message.lower()
        print("  ✅ Invalid extension rejected")
    finally:
        teardown_workspace(temp_dir)


def test_create_file_path_traversal():
    """Test that path traversal is blocked."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        result = agent.create_file("../../../etc/passwd", "malicious")
        assert result.success is False
        print("  ✅ Path traversal blocked")
    finally:
        teardown_workspace(temp_dir)


def test_create_file_empty_name():
    """Test creating a file with empty name."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        result = agent.create_file("", "content")
        assert result.success is False
        print("  ✅ Empty filename rejected")
    finally:
        teardown_workspace(temp_dir)


def test_create_file_subdirectory():
    """Test creating a file in a subdirectory."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        result = agent.create_file("test.py", "print('hello')", subdirectory="subdir")
        assert result.success is True
        assert Path(result.file_path).exists()
        print("  ✅ Create file in subdirectory")
    finally:
        teardown_workspace(temp_dir)


def test_read_file():
    """Test reading a created file."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        content = "print('Hello, World!')"
        create_result = agent.create_file("test.py", content)
        assert create_result.success

        result = agent.read_file("test.py")
        assert result.success is True
        print("  ✅ Read file")
    finally:
        teardown_workspace(temp_dir)


def test_read_file_not_found():
    """Test reading a non-existent file."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        result = agent.read_file("nonexistent.py")
        assert result.success is False
        print("  ✅ Read non-existent file fails gracefully")
    finally:
        teardown_workspace(temp_dir)


def test_execute_python_success():
    """Test executing a Python file successfully."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        agent.create_file("hello.py", "print('Hello, Meuton!')")

        result = agent.execute_python(filename="hello.py")
        assert result.status == ExecutionStatus.SUCCESS
        assert "Hello, Meuton!" in result.stdout
        print("  ✅ Execute Python (success)")
    finally:
        teardown_workspace(temp_dir)


def test_execute_python_with_error():
    """Test executing a Python file with an error."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        agent.create_file("error.py", "print(undefined_var)")

        result = agent.execute_python(filename="error.py")
        assert result.status == ExecutionStatus.FAILURE
        assert result.exit_code != 0
        print("  ✅ Execute Python (error)")
    finally:
        teardown_workspace(temp_dir)


def test_execute_python_syntax_error():
    """Test executing a Python file with syntax error."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        agent.create_file("syntax_err.py", "print('hello'")

        result = agent.execute_python(filename="syntax_err.py")
        assert result.status == ExecutionStatus.FAILURE
        assert "SyntaxError" in result.stderr or "syntax" in result.stderr.lower()
        print("  ✅ Execute Python (syntax error)")
    finally:
        teardown_workspace(temp_dir)


def test_execute_python_timeout():
    """Test that long-running code times out."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        agent.create_file("slow.py", "import time; time.sleep(10)")

        result = agent.execute_python(filename="slow.py", timeout=2)
        assert result.status == ExecutionStatus.TIMEOUT
        assert result.timed_out is True
        print("  ✅ Execute Python (timeout)")
    finally:
        teardown_workspace(temp_dir)


def test_execute_python_from_code():
    """Test executing code directly."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        result = agent.execute_python(code="print('Direct code execution')")
        assert result.status == ExecutionStatus.SUCCESS
        assert "Direct code execution" in result.stdout
        print("  ✅ Execute from code string")
    finally:
        teardown_workspace(temp_dir)


def test_execute_command_allowlist():
    """Test that only allowlisted commands execute."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        result = agent.execute_command("python --version")
        assert result.status == ExecutionStatus.SUCCESS
        assert "Python" in result.stdout
        print("  ✅ Allowlisted command executes")

        result = agent.execute_command("rm -rf /")
        assert result.status == ExecutionStatus.PERMISSION_DENIED
        print("  ✅ Non-allowlisted command rejected")
    finally:
        teardown_workspace(temp_dir)


def test_fix_syntax_error():
    """Test fixing syntax errors."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        agent.create_file("buggy.py", "x = 1\n  print(x)")

        result = agent.execute_python(filename="buggy.py")
        fixed = agent.fix_syntax_error("buggy.py", result.stderr)
        assert fixed is not None
        print("  ✅ Syntax error fix attempt")
    finally:
        teardown_workspace(temp_dir)


def test_list_files():
    """Test listing workspace files."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        agent.create_file("file1.py", "print('a')")
        agent.create_file("file2.py", "print('b')")

        files = agent.list_files()
        assert "file1.py" in files
        assert "file2.py" in files
        print("  ✅ List files")
    finally:
        teardown_workspace(temp_dir)


def test_sanitize_filename():
    """Test filename sanitization."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        assert agent._sanitize_filename("") is None
        assert agent._sanitize_filename("../../../etc/passwd") is None

        safe = agent._sanitize_filename("valid_name.py")
        assert safe == "valid_name.py"
        print("  ✅ Filename sanitization")
    finally:
        teardown_workspace(temp_dir)


def test_sanitize_subdirectory():
    """Test subdirectory sanitization."""
    workspace, temp_dir = setup_workspace()
    try:
        agent = CodingAgent(workspace=str(workspace))

        target = agent._sanitize_subdirectory("safe_subdir")
        assert target is not None

        traversal = agent._sanitize_subdirectory("../../../etc")
        assert traversal is None
        print("  ✅ Subdirectory sanitization")
    finally:
        teardown_workspace(temp_dir)


def run_all_tests():
    print("=" * 60)
    print("MEUTON Coding Agent Tests")
    print("=" * 60)

    test_coding_agent_init()
    test_create_file()
    test_create_file_invalid_extension()
    test_create_file_path_traversal()
    test_create_file_empty_name()
    test_create_file_subdirectory()
    test_read_file()
    test_read_file_not_found()
    test_execute_python_success()
    test_execute_python_with_error()
    test_execute_python_syntax_error()
    test_execute_python_timeout()
    test_execute_python_from_code()
    test_execute_command_allowlist()
    test_fix_syntax_error()
    test_list_files()
    test_sanitize_filename()
    test_sanitize_subdirectory()

    print("\n" + "=" * 60)
    print("ALL CODING AGENT TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()
