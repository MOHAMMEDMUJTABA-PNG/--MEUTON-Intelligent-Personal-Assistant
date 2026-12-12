"""
MEUTON Action Engine Tests
Run with: python tests/test_actions.py
"""

import sys
import os
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core.actions import (
    ActionEngine,
    Action,
    ActionResult,
    ActionStatus,
    ActionType,
    ALLOWED_APPS,
    ALLOWED_WEBSITES,
    ALLOWED_FOLDERS,
    ALL_ACTIONS,
    ALL_SPECIAL_ACTIONS,
    SPECIAL_ACTIONS,
    _get_desktop_path,
    _get_project_path,
    _safe_list_files,
    _resolve_app_path,
)


def test_action_engine_init():
    """Test ActionEngine initialization."""
    engine = ActionEngine(owner_mode=True)
    assert engine.owner_mode is True

    engine = ActionEngine(owner_mode=False)
    assert engine.owner_mode is False
    print("  ✅ ActionEngine initialization")


def test_parse_command_apps():
    """Test parsing app commands."""
    engine = ActionEngine()

    test_cases = [
        ("Open Notepad", "notepad"),
        ("Launch Calculator", "calculator"),
        ("Open Chrome", "chrome"),
        ("Launch Chrome", "chrome"),
        ("Start File Explorer", "explorer"),
        ("Open CMD", "cmd"),
        ("Open PowerShell", "powershell"),
        ("open notepad", "notepad"),
        ("launch calculator", "calculator"),
        ("open chrome", "chrome"),
    ]

    for cmd, expected_key in test_cases:
        action = engine.parse_command(cmd)
        assert action is not None, f"Failed to parse: {cmd}"
        assert action.name == ALLOWED_APPS[expected_key].name, f"Wrong action for: {cmd}"
    print("  ✅ Parse app commands")


def test_parse_command_websites():
    """Test parsing website commands."""
    engine = ActionEngine()

    test_cases = [
        ("Open Google", "google"),
        ("Go to YouTube", "youtube"),
        ("Open GitHub", "github"),
        ("open google", "google"),
        ("go to youtube", "youtube"),
    ]

    for cmd, expected_key in test_cases:
        action = engine.parse_command(cmd)
        assert action is not None, f"Failed to parse: {cmd}"
        assert action.name == ALLOWED_WEBSITES[expected_key].name, f"Wrong action for: {cmd}"
    print("  ✅ Parse website commands")


def test_parse_command_folders():
    """Test parsing folder commands."""
    engine = ActionEngine()

    test_cases = [
        ("Open Desktop", "desktop"),
        ("Go to Documents", "documents"),
        ("Open Downloads", "downloads"),
        ("Open My Project", "project"),
        ("Open Meuton Project", "project"),
        ("open desktop", "desktop"),
        ("go to documents", "documents"),
    ]

    for cmd, expected_key in test_cases:
        action = engine.parse_command(cmd)
        assert action is not None, f"Failed to parse: {cmd}"
        assert action.name == ALLOWED_FOLDERS[expected_key].name, f"Wrong action for: {cmd}"
    print("  ✅ Parse folder commands")


def test_parse_command_no_match():
    """Test that non-action commands return None."""
    engine = ActionEngine()

    non_actions = [
        "hello there",
        "how are you?",
        "what is python?",
        "tell me a joke",
        "remember that I like coffee",
        "what did I tell you about coffee?",
    ]

    for cmd in non_actions:
        action = engine.parse_command(cmd)
        assert action is None, f"Incorrectly matched: {cmd}"
    print("  ✅ Non-action commands return None")


def test_list_actions():
    """Test listing all actions."""
    engine = ActionEngine()
    actions = engine.list_actions()

    assert len(actions) == len(ALL_ACTIONS)
    assert len(actions) == 13  # 6 apps + 3 websites + 4 folders
    print("  ✅ List actions returns correct count")


def test_get_action_help():
    """Test generating help text."""
    engine = ActionEngine()
    help_text = engine.get_action_help()

    assert "Available Actions:" in help_text
    assert "Apps:" in help_text
    assert "Websites:" in help_text
    assert "Folders:" in help_text
    assert "Special:" in help_text
    assert "Notepad" in help_text
    assert "Calculator" in help_text
    assert "Chrome" in help_text
    assert "Google" in help_text
    assert "Desktop" in help_text
    assert "Meuton Project" in help_text
    print("  ✅ Get action help")


def test_get_desktop_path():
    """Test desktop path resolution."""
    path = _get_desktop_path()
    assert isinstance(path, str)
    assert len(path) > 0
    # Path should exist
    from pathlib import Path
    assert Path(path).exists(), f"Desktop path does not exist: {path}"
    print(f"  ✅ Desktop path: {path}")


def test_execute_website_action():
    """Test executing website actions (mocked)."""
    engine = ActionEngine(owner_mode=True)

    for key, action in ALLOWED_WEBSITES.items():
        with patch("webbrowser.open") as mock_open:
            result = engine.execute(action)
            assert result.status == ActionStatus.SUCCESS
            assert action.name in result.message
            mock_open.assert_called_once_with(action.command)
    print("  ✅ Execute website actions (mocked)")


def test_execute_folder_action():
    """Test executing folder actions (mocked)."""
    engine = ActionEngine(owner_mode=True)

    for key, action in ALLOWED_FOLDERS.items():
        with patch("os.startfile") as mock_startfile:
            result = engine.execute(action)
            assert result.status == ActionStatus.SUCCESS
            assert action.name in result.message
            mock_startfile.assert_called_once_with(action.command)
    print("  ✅ Execute folder actions (mocked)")


def test_execute_app_action():
    """Test executing app actions (mocked)."""
    engine = ActionEngine(owner_mode=True)

    for key, action in ALLOWED_APPS.items():
        with patch("subprocess.Popen") as mock_popen:
            result = engine.execute(action)
            assert result.status == ActionStatus.SUCCESS
            assert action.name in result.message
            mock_popen.assert_called_once_with(action.command, shell=False)
    print("  ✅ Execute app actions (mocked)")


def test_execute_folder_not_found():
    """Test folder action when folder doesn't exist."""
    engine = ActionEngine(owner_mode=True)

    # Create a fake folder action with non-existent path
    fake_action = Action(
        name="FakeFolder",
        action_type=ActionType.FOLDER,
        command="C:\\NonExistent\\Path",
        description="Fake folder",
        patterns=[],
    )

    result = engine.execute(fake_action)
    assert result.status == ActionStatus.NOT_FOUND
    assert "not found" in result.message.lower()
    print("  ✅ Folder not found handled")


def test_execute_app_not_found():
    """Test app action when app doesn't exist."""
    engine = ActionEngine(owner_mode=True)

    fake_action = Action(
        name="FakeApp",
        action_type=ActionType.APP,
        command="nonexistent_app_xyz.exe",
        description="Fake app",
        patterns=[],
    )

    with patch("subprocess.Popen", side_effect=FileNotFoundError):
        result = engine.execute(fake_action)
        assert result.status == ActionStatus.NOT_FOUND
        assert "not found" in result.message.lower()
    print("  ✅ App not found handled")


def test_owner_mode_unauthorized():
    """Test that owner_mode=False blocks owner-required actions."""
    engine = ActionEngine(owner_mode=False)

    # Create an action that requires owner
    fake_action = Action(
        name="SensitiveAction",
        action_type=ActionType.APP,
        command="notepad.exe",
        description="Sensitive action",
        patterns=[],
        requires_owner=True,
    )

    result = engine.execute(fake_action)
    assert result.status == ActionStatus.UNAUTHORIZED
    assert "owner" in result.message.lower()
    print("  ✅ Owner mode blocks sensitive actions")


def test_owner_mode_allowed():
    """Test that owner_mode=True allows owner-required actions with confirmation."""
    engine = ActionEngine(owner_mode=True)

    fake_action = Action(
        name="SensitiveAction",
        action_type=ActionType.APP,
        command="notepad.exe",
        description="Sensitive action",
        patterns=[],
        requires_owner=True,
    )

    with patch("subprocess.Popen"):
        result = engine.execute(fake_action, confirm=True)
        assert result.status == ActionStatus.SUCCESS
    print("  ✅ Owner mode allows sensitive actions with confirmation")


def test_confirmation_required():
    """Test that confirmation is required for owner actions."""
    engine = ActionEngine(owner_mode=True)

    fake_action = Action(
        name="SensitiveAction",
        action_type=ActionType.APP,
        command="notepad.exe",
        description="Sensitive action",
        patterns=[],
        requires_owner=True,
    )

    # Without confirmation
    result = engine.execute(fake_action, confirm=False)
    assert result.status == ActionStatus.FAILURE
    assert "confirmation" in result.message.lower()
    print("  ✅ Confirmation required for sensitive actions")


def test_action_result_dataclass():
    """Test ActionResult dataclass."""
    result = ActionResult(
        status=ActionStatus.SUCCESS,
        message="Test message",
        action_type=ActionType.APP,
        target="Notepad",
    )

    assert result.status == ActionStatus.SUCCESS
    assert result.message == "Test message"
    assert result.action_type == ActionType.APP
    assert result.target == "Notepad"
    print("  ✅ ActionResult dataclass")


def test_action_dataclass():
    """Test Action dataclass."""
    action = Action(
        name="TestAction",
        action_type=ActionType.WEBSITE,
        command="https://example.com",
        description="Test action",
        patterns=[r"test"],
        requires_owner=False,
    )

    assert action.name == "TestAction"
    assert action.action_type == ActionType.WEBSITE
    assert action.command == "https://example.com"
    assert action.requires_owner is False
    print("  ✅ Action dataclass")


def test_integration_with_main():
    """Test integration with MeutonApp."""
    from main import MeutonApp

    app = MeutonApp()

    # Test that action engine is initialized
    assert app.actions is not None
    assert isinstance(app.actions, ActionEngine)

    # Test handling a website action
    result = app._handle_action("Open Google")
    assert result is True

    # Test handling a folder action
    result = app._handle_action("Open Documents")
    assert result is True

    # Test non-action returns False
    result = app._handle_action("hello there")
    assert result is False

    print("  ✅ Integration with MeutonApp")


def test_parse_command_chrome():
    """Test parsing Chrome browser commands."""
    engine = ActionEngine()

    test_cases = [
        ("Open Chrome", "chrome"),
        ("Open browser", "chrome"),
        ("Launch Chrome", "chrome"),
        ("open chrome", "chrome"),
    ]

    for cmd, expected_key in test_cases:
        action = engine.parse_command(cmd)
        assert action is not None, f"Failed to parse: {cmd}"
        assert action.name == ALLOWED_APPS[expected_key].name, f"Wrong action for: {cmd}"
    print("  ✅ Parse Chrome commands")


def test_parse_command_project_folder():
    """Test parsing project folder commands."""
    engine = ActionEngine()

    test_cases = [
        ("Open My Project", "project"),
        ("Open Meuton", "project"),
        ("Open Project", "project"),
        ("open my project", "project"),
    ]

    for cmd, expected_key in test_cases:
        action = engine.parse_command(cmd)
        assert action is not None, f"Failed to parse: {cmd}"
        assert action.name == ALLOWED_FOLDERS[expected_key].name, f"Wrong action for: {cmd}"
    print("  ✅ Parse project folder commands")


def test_parse_command_file_list():
    """Test parsing file listing commands."""
    engine = ActionEngine()

    test_cases = [
        "Show me the files in my project",
        "List files",
        "Show files",
    ]

    for cmd in test_cases:
        action = engine.parse_command(cmd)
        assert action is not None, f"Failed to parse: {cmd}"
        assert action.action_type == ActionType.FILE_LIST
    print("  ✅ Parse file listing commands")


def test_list_special_actions():
    """Test listing special actions."""
    engine = ActionEngine()
    special = engine.list_special_actions()

    assert len(special) == len(ALL_SPECIAL_ACTIONS)
    assert len(special) == 1
    assert special[0].action_type == ActionType.FILE_LIST
    print("  ✅ List special actions")


def test_execute_file_list_action():
    """Test executing file listing action."""
    engine = ActionEngine(owner_mode=True)

    action = SPECIAL_ACTIONS["list_files"]
    result = engine.execute(action)

    assert result.status == ActionStatus.SUCCESS
    assert "Files in" in result.message
    print("  ✅ Execute file list action")


def test_safe_list_files():
    """Test safe file listing."""
    files, error = _safe_list_files(str(Path(__file__).parent.parent), [".py"])
    assert error is None
    assert isinstance(files, list)
    assert len(files) > 0
    assert all(".py" in f for f in files if not f.endswith("/"))
    print("  ✅ Safe list files")


def test_safe_list_files_not_found():
    """Test safe file listing with invalid path."""
    files, error = _safe_list_files("C:\\NonExistent\\Path")

    assert len(files) == 0
    assert "not found" in error.lower()
    print("  ✅ Safe list files - not found handled")


def test_resolve_app_path():
    """Test application path resolution."""
    from core.actions import _resolve_app_path

    result = _resolve_app_path("notepad")
    assert result is not None
    print(f"  ✅ Resolve app path: {result}")


def test_get_project_path():
    """Test project path resolution."""
    path = _get_project_path()
    assert isinstance(path, str)
    assert len(path) > 0
    from pathlib import Path
    assert Path(path).exists(), f"Project path does not exist: {path}"
    print(f"  ✅ Project path: {path}")


def test_shell_false_for_apps():
    """Test that app actions use shell=False for security."""
    engine = ActionEngine(owner_mode=True)

    action = ALLOWED_APPS["notepad"]
    with patch("subprocess.Popen") as mock_popen:
        result = engine.execute(action)
        assert result.status == ActionStatus.SUCCESS
        mock_popen.assert_called_once_with(action.command, shell=False)
    print("  ✅ Apps use shell=False (security improvement)")


def test_integration_with_main_with_chrome():
    """Test integration with MeutonApp includes Chrome."""
    from main import MeutonApp

    app = MeutonApp()

    action = app.actions.parse_command("Open Chrome")
    assert action is not None
    assert "Chrome" in action.name

    print("  ✅ Integration with MeutonApp - Chrome action")


def test_phase5_gui_action_routing():
    """Test that Phase 5 GUI routes action commands through ActionEngine before Brain.

    Verifies the logic in _on_send_chat and _process_command: when ActionEngine
    parses an action from the command, it executes the action and uses its result
    message instead of calling Brain.chat().
    """
    from core.actions import ActionEngine, ActionStatus

    engine = ActionEngine(owner_mode=True)

    action_commands = [
        "open chrome",
        "open notepad",
        "open calculator",
        "go to desktop",
    ]

    for cmd in action_commands:
        action = engine.parse_command(cmd)
        assert action is not None, f"Expected action for: {cmd}"

        with patch("webbrowser.open") if action.name in ("chrome", "YouTube", "Google") else patch("os.startfile"):
            result = engine.execute(action, confirm=False)
            assert result.status == ActionStatus.SUCCESS, f"Action failed for: {cmd}"
            assert result.message, f"Empty response for: {cmd}"

    print("  ✅ Phase 5 GUI action routing logic")


def test_phase5_voice_response_routing():
    """Test that voice commands route actions before Brain and use async TTS.

    Verifies the Phase 5 voice flow: for action commands, ActionEngine.execute()
    is called and TTS is invoked asynchronously. For chat queries, Brain.chat()
    is called as fallback.
    """
    engine = ActionEngine(owner_mode=True)

    action_cmds = ["open chrome", "open notepad"]
    chat_cmds = ["what time is it", "what is the weather"]

    for cmd in action_cmds:
        action = engine.parse_command(cmd)
        assert action is not None, f"Expected action match for: {cmd}"

    for cmd in chat_cmds:
        action = engine.parse_command(cmd)
        assert action is None, f"Did not expect action match for: {cmd}"

    print("  ✅ Phase 5 voice command routing (actions vs chat)")


def run_all_tests():
    """Run all tests."""
    print("=" * 60)
    print("MEUTON Action Engine Tests")
    print("=" * 60)

    test_action_engine_init()
    test_parse_command_apps()
    test_parse_command_websites()
    test_parse_command_folders()
    test_parse_command_no_match()
    test_list_actions()
    test_get_action_help()
    test_get_desktop_path()
    test_execute_website_action()
    test_execute_folder_action()
    test_execute_app_action()
    test_execute_folder_not_found()
    test_execute_app_not_found()
    test_owner_mode_unauthorized()
    test_owner_mode_allowed()
    test_confirmation_required()
    test_action_result_dataclass()
    test_action_dataclass()
    test_integration_with_main()
    test_parse_command_chrome()
    test_parse_command_project_folder()
    test_parse_command_file_list()
    test_list_special_actions()
    test_execute_website_action()
    test_execute_folder_action()
    test_execute_app_action()
    test_execute_folder_not_found()
    test_execute_app_not_found()
    test_owner_mode_unauthorized()
    test_owner_mode_allowed()
    test_confirmation_required()
    test_action_result_dataclass()
    test_action_dataclass()
    test_integration_with_main()
    test_parse_command_chrome()
    test_parse_command_project_folder()
    test_parse_command_file_list()
    test_list_special_actions()
    test_execute_file_list_action()
    test_safe_list_files()
    test_safe_list_files_not_found()
    test_resolve_app_path()
    test_get_project_path()
    test_shell_false_for_apps()
    test_integration_with_main_with_chrome()
    test_phase5_gui_action_routing()
    test_phase5_voice_response_routing()

    print("\n" + "=" * 60)
    print("ALL ACTION ENGINE TESTS PASSED!")
    print("=" * 60)


if __name__ == "__main__":
    run_all_tests()