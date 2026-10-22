"""MEUTON Action Engine - Safe local Windows actions."""

import os
import re
import subprocess
import webbrowser
import shutil
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Tuple
from pathlib import Path


class ActionType(Enum):
    APP = "app"
    WEBSITE = "website"
    FOLDER = "folder"
    FILE_LIST = "file_list"
    FILE_READ = "file_read"
    CODE_EXECUTE = "code_execute"


class ActionStatus(Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    NOT_FOUND = "not_found"
    UNAUTHORIZED = "unauthorized"
    INVALID = "invalid"


@dataclass
class ActionResult:
    status: ActionStatus
    message: str
    action_type: Optional[ActionType] = None
    target: Optional[str] = None


@dataclass
class Action:
    name: str
    action_type: ActionType
    command: str
    description: str
    patterns: list[str]
    requires_owner: bool = False
    allowed_paths: Optional[List[str]] = None


def _get_desktop_path() -> str:
    """Get the Desktop path, handling OneDrive redirection."""
    home = Path.home()
    desktop = home / "Desktop"
    if desktop.exists():
        return str(desktop)
    onedrive = os.environ.get("OneDrive")
    if onedrive:
        od_desktop = Path(onedrive) / "Desktop"
        if od_desktop.exists():
            return str(od_desktop)
    userprofile = os.environ.get("USERPROFILE")
    if userprofile:
        up_desktop = Path(userprofile) / "Desktop"
        if up_desktop.exists():
            return str(up_desktop)
    return str(desktop)


def _resolve_app_path(executable: str) -> Optional[str]:
    """Safely resolve an executable path using PATH search."""
    resolved = shutil.which(executable)
    if resolved:
        return resolved
    known_paths = {
        "chrome": [
            str(Path(os.environ.get("ProgramFiles", "")) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(os.environ.get("ProgramFiles(x86)", "")) / "Google" / "Chrome" / "Application" / "chrome.exe"),
        ],
        "notepad": ["notepad.exe"],
        "calc": ["calc.exe"],
    }
    for path in known_paths.get(executable.lower(), []):
        if Path(path).exists():
            return path
    return resolved


def _get_project_path() -> str:
    """Get the Meuton project directory path."""
    return str(Path(__file__).parent.parent)


def _safe_list_files(path: str, extensions: Optional[List[str]] = None) -> Tuple[List[str], Optional[str]]:
    """Safely list files in a directory. Returns (files, error)."""
    target = Path(path)
    if not target.exists():
        return [], f"Path not found: {path}"
    if not target.is_dir():
        return [], f"Not a directory: {path}"

    files = []
    try:
        for entry in sorted(target.iterdir()):
            if entry.is_file():
                if extensions:
                    if entry.suffix.lower() in [e.lower() for e in extensions]:
                        files.append(str(entry))
                else:
                    files.append(str(entry))
            elif entry.is_dir():
                if not extensions and not entry.name.startswith("."):
                    files.append(str(entry) + "/")
    except PermissionError:
        return [], f"Permission denied: {path}"
    except Exception as e:
        return [], str(e)
    return files, None


ALLOWED_APPS = {
    "notepad": Action(
        name="Notepad",
        action_type=ActionType.APP,
        command="notepad.exe",
        description="Open Notepad text editor",
        patterns=[
            r"\bopen notepad\b",
            r"\blaunch notepad\b",
            r"\bstart notepad\b",
            r"\bnotepad\b",
        ],
    ),
    "calculator": Action(
        name="Calculator",
        action_type=ActionType.APP,
        command="calc.exe",
        description="Open Windows Calculator",
        patterns=[
            r"\bopen calculator\b",
            r"\blaunch calculator\b",
            r"\bstart calculator\b",
            r"\bcalculator\b",
            r"\bcalc\b",
        ],
    ),
    "chrome": Action(
        name="Google Chrome",
        action_type=ActionType.APP,
        command=_resolve_app_path("chrome") or "chrome.exe",
        description="Open Google Chrome browser",
        patterns=[
            r"\bopen chrome\b",
            r"\blaunch chrome\b",
            r"\bstart chrome\b",
            r"\bchrome\b",
            r"\bopen browser\b",
            r"\blaunch browser\b",
        ],
    ),
    "explorer": Action(
        name="File Explorer",
        action_type=ActionType.APP,
        command="explorer.exe",
        description="Open File Explorer",
        patterns=[
            r"\bopen file explorer\b",
            r"\blaunch file explorer\b",
            r"\bstart file explorer\b",
            r"\bopen explorer\b",
            r"\bfile explorer\b",
            r"\bexplorer\b",
        ],
    ),
    "cmd": Action(
        name="Command Prompt",
        action_type=ActionType.APP,
        command="cmd.exe",
        description="Open Command Prompt",
        patterns=[
            r"\bopen command prompt\b",
            r"\blaunch command prompt\b",
            r"\bstart command prompt\b",
            r"\bopen cmd\b",
            r"\bcmd\b",
            r"\bcommand prompt\b",
        ],
    ),
    "powershell": Action(
        name="PowerShell",
        action_type=ActionType.APP,
        command="powershell.exe",
        description="Open PowerShell",
        patterns=[
            r"\bopen powershell\b",
            r"\blaunch powershell\b",
            r"\bstart powershell\b",
            r"\bpowershell\b",
        ],
    ),
}

ALLOWED_WEBSITES = {
    "google": Action(
        name="Google",
        action_type=ActionType.WEBSITE,
        command="https://www.google.com",
        description="Open Google search",
        patterns=[
            r"\bopen google\b",
            r"\bgo to google\b",
            r"\bgoogle\b",
        ],
    ),
    "youtube": Action(
        name="YouTube",
        action_type=ActionType.WEBSITE,
        command="https://www.youtube.com",
        description="Open YouTube",
        patterns=[
            r"\bopen youtube\b",
            r"\bgo to youtube\b",
            r"\byoutube\b",
        ],
    ),
    "github": Action(
        name="GitHub",
        action_type=ActionType.WEBSITE,
        command="https://github.com",
        description="Open GitHub",
        patterns=[
            r"\bopen github\b",
            r"\bgo to github\b",
            r"\bgithub\b",
        ],
    ),
    "saba_world": Action(
        name="Saba's World",
        action_type=ActionType.WEBSITE,
        command="https://sabaworld.onrender.com",
        description="Open Saba's World website",
        patterns=[
            r"(open\s+)?saba'?s?\s*world",
            r"(open\s+)?sabaworld",
        ],
    ),
}

ALLOWED_FOLDERS = {
    "desktop": Action(
        name="Desktop",
        action_type=ActionType.FOLDER,
        command=_get_desktop_path(),
        description="Open Desktop folder",
        patterns=[
            r"\bopen desktop\b",
            r"\bgo to desktop\b",
            r"\bdesktop\b",
        ],
    ),
    "documents": Action(
        name="Documents",
        action_type=ActionType.FOLDER,
        command=str(Path.home() / "Documents"),
        description="Open Documents folder",
        patterns=[
            r"\bopen documents\b",
            r"\bgo to documents\b",
            r"\bdocuments\b",
            r"\bmy documents\b",
        ],
    ),
    "downloads": Action(
        name="Downloads",
        action_type=ActionType.FOLDER,
        command=str(Path.home() / "Downloads"),
        description="Open Downloads folder",
        patterns=[
            r"\bopen downloads\b",
            r"\bgo to downloads\b",
            r"\bdownloads\b",
            r"\bmy downloads\b",
        ],
    ),
    "project": Action(
        name="Meuton Project",
        action_type=ActionType.FOLDER,
        command=_get_project_path(),
        description="Open Meuton project folder",
        patterns=[
            r"\bopen my project\b",
            r"\bopen meuton\b",
            r"\bopen project\b",
            r"\bmy project\b",
            r"\bmeuton project\b",
        ],
    ),
}

SPECIAL_ACTIONS = {
    "list_files": Action(
        name="List Files",
        action_type=ActionType.FILE_LIST,
        command=_get_project_path(),
        description="List Python files in Meuton project",
        patterns=[
            r"\bshow me the files in my project\b",
            r"\blist files\b",
            r"\bshow files\b",
            r"\blist project files\b",
            r"\bshow project files\b",
            r"\bwhat files are in.*project\b",
        ],
        requires_owner=False,
    ),
}

ALL_ACTIONS = {**ALLOWED_APPS, **ALLOWED_WEBSITES, **ALLOWED_FOLDERS}
ALL_SPECIAL_ACTIONS = {**SPECIAL_ACTIONS}


def discover_app_name(executable_name: str) -> Optional[str]:
    """Try to find an executable by name using PATH search. Returns resolved path or None."""
    # Try shutil.which first ( searches PATH environment variable )
    resolved = shutil.which(executable_name)
    if resolved:
        return resolved
    # Not found in PATH; no hardcoded fallbacks to avoid incorrect matches
    return None


def discover_website_url(name: str) -> Optional[str]:
    """Check if a name maps to a known website URL or a valid URL string.

    Returns a full URL string if the name is a known website or looks like a
    valid website URL, otherwise returns None.
    """
    # Map known website names to URLs
    website_map = {
        "google": "https://www.google.com",
        "youtube": "https://www.youtube.com",
        "github": "https://github.com",
        "saba world": "https://sabaworld.onrender.com",
        "bing": "https://bing.com",
        "duck duck go": "https://duckduckgo.com",
        "yah": "https://yah.com",
    }
    lower = name.lower().strip()
    if lower in website_map:
        return website_map[lower]
    # If the name contains dots and looks like a URL, return it as-is (with https:// prefix if needed)
    if "." in lower:
        # Strip any leading www.
        stripped = lower.removeprefix("www.")
        # Basic validation: should have at least one dot after stripping www
        if "." in stripped:
            # Return with https:// prefix if not already present
            if not stripped.startswith(("http://", "https://")):
                return f"https://{stripped}"
            return stripped
    return None


def resolve_folder_path(path: str) -> Optional[str]:
    """Resolve a folder path. Returns absolute path if valid, None otherwise."""
    p = Path(path)
    # Absolute path that exists
    if p.is_absolute() and p.exists():
        return str(p)
    # Relative path resolved against home directory
    if not p.is_absolute():
        home_home = Path.home() / path
        if home_home.exists():
            return str(home_home)
    # Try common folder names relative to home
    common_folders = {
        "desktop": Path.home() / "Desktop",
        "documents": Path.home() / "Documents",
        "downloads": Path.home() / "Downloads",
    }
    if path.lower() in common_folders:
        common = common_folders[path.lower()]
        if common.exists():
            return str(common)
    return None


class ActionEngine:
    """Execute safe, allowlisted Windows actions."""

    def __init__(self, owner_mode: bool = True):
        self.owner_mode = owner_mode

    def parse_command(self, user_input: str) -> Optional[Action]:
        """Match user input to an allowed action."""
        lower = user_input.lower().strip()

        for action in ALL_SPECIAL_ACTIONS.values():
            for pattern in action.patterns:
                if re.search(pattern, lower):
                    return action
        for action in ALL_ACTIONS.values():
            for pattern in action.patterns:
                if re.search(pattern, lower):
                    return action

        # Discovery fallback: try to open unknown apps, websites, or folders
        # when the input is a natural language command not in the static allowlist.
        if lower.startswith(("open ", "launch ", "go to ", "start ")):
            # Extract the target name after the command prefix
            target = lower
            for prefix in ("open ", "launch ", "go to ", "start "):
                if lower.startswith(prefix):
                    target = lower[len(prefix):].strip()
                    break

            # Try to discover as an app (executable)
            discovered_path = discover_app_name(target)
            if discovered_path:
                # Verify the discovered path exists before returning an Action
                if Path(discovered_path).exists():
                    # Find a matching action name from allowlist or use the target name
                    app_name = target.capitalize()
                    # Check if any allowed app has a similar name
                    matched_allowed = False
                    for allowed_name, allowed_action in ALLOWED_APPS.items():
                        if allowed_name.lower() == target.lower() or target.lower() in allowed_name.lower():
                            matched_allowed = True
                            app_name = allowed_name.capitalize()
                            break
                    if not matched_allowed:
                        app_name = target.capitalize()
                    app_action = Action(
                        name=app_name,
                        action_type=ActionType.APP,
                        command=discovered_path,
                        description=f"Open {target} (discovered)",
                        patterns=[],
                        requires_owner=True,
                    )
                    return app_action

            # Try to discover as a website
            website_url = discover_website_url(target)
            if website_url:
                website_action = Action(
                    name=target.capitalize(),
                    action_type=ActionType.WEBSITE,
                    command=website_url,
                    description=f"Open {target} (discovered)",
                    patterns=[],
                    requires_owner=True,
                )
                return website_action

            # Try to discover as a folder
            folder_path = resolve_folder_path(target)
            if folder_path:
                folder_action = Action(
                    name=target.capitalize(),
                    action_type=ActionType.FOLDER,
                    command=folder_path,
                    description=f"Open {target} (discovered)",
                    patterns=[],
                    requires_owner=True,
                )
                return folder_action

        return None

    def execute(self, action: Action, confirm: bool = True) -> ActionResult:
        """Execute an allowed action."""
        if action.requires_owner and not self.owner_mode:
            return ActionResult(
                status=ActionStatus.UNAUTHORIZED,
                message=f"Action '{action.name}' requires owner authorization.",
                action_type=action.action_type,
                target=action.name,
            )

        if action.requires_owner and not confirm:
            return ActionResult(
                status=ActionStatus.FAILURE,
                message=f"Action '{action.name}' requires explicit confirmation.",
                action_type=action.action_type,
                target=action.name,
            )

        try:
            if action.action_type == ActionType.APP:
                return self._run_app(action)
            elif action.action_type == ActionType.WEBSITE:
                return self._open_website(action)
            elif action.action_type == ActionType.FOLDER:
                return self._open_folder(action)
            elif action.action_type == ActionType.FILE_LIST:
                return self._list_files(action)
            else:
                return ActionResult(
                    status=ActionStatus.INVALID,
                    message=f"Unknown action type: {action.action_type}",
                    action_type=action.action_type,
                    target=action.name,
                )
        except Exception as e:
            return ActionResult(
                status=ActionStatus.FAILURE,
                message=f"Failed to execute '{action.name}': {e}",
                action_type=action.action_type,
                target=action.name,
            )

    def _run_app(self, action: Action) -> ActionResult:
        try:
            subprocess.Popen(action.command, shell=False)
            return ActionResult(
                status=ActionStatus.SUCCESS,
                message=f"Opened {action.name}.",
                action_type=action.action_type,
                target=action.name,
            )
        except FileNotFoundError:
            return ActionResult(
                status=ActionStatus.NOT_FOUND,
                message=f"{action.name} not found on this system.",
                action_type=action.action_type,
                target=action.name,
            )
        except Exception as e:
            return ActionResult(
                status=ActionStatus.FAILURE,
                message=f"Failed to open {action.name}: {e}",
                action_type=action.action_type,
                target=action.name,
            )

    def _list_files(self, action: Action) -> ActionResult:
        extensions = [".py"] if "python" in action.name.lower() else None
        files, error = _safe_list_files(action.command, extensions)

        if error:
            return ActionResult(
                status=ActionStatus.FAILURE,
                message=error,
                action_type=action.action_type,
                target=action.name,
            )

        if not files:
            return ActionResult(
                status=ActionStatus.SUCCESS,
                message=f"No files found in {action.name}.",
                action_type=action.action_type,
                target=action.name,
            )

        file_list = "\n".join(f"  {f}" for f in files[:30])
        suffix = "\n  ... (truncated)" if len(files) > 30 else ""
        return ActionResult(
            status=ActionStatus.SUCCESS,
            message=f"Files in {action.name}:\n{file_list}{suffix}",
            action_type=action.action_type,
            target=action.name,
        )

    def _open_website(self, action: Action) -> ActionResult:
        try:
            webbrowser.open(action.command)
            return ActionResult(
                status=ActionStatus.SUCCESS,
                message=f"Opened {action.name} in browser.",
                action_type=action.action_type,
                target=action.name,
            )
        except Exception as e:
            return ActionResult(
                status=ActionStatus.FAILURE,
                message=f"Failed to open {action.name}: {e}",
                action_type=action.action_type,
                target=action.name,
            )

    def _open_folder(self, action: Action) -> ActionResult:
        path = Path(action.command)
        if not path.exists():
            return ActionResult(
                status=ActionStatus.NOT_FOUND,
                message=f"Folder not found: {path}",
                action_type=action.action_type,
                target=action.name,
            )
        try:
            os.startfile(str(path))
            return ActionResult(
                status=ActionStatus.SUCCESS,
                message=f"Opened {action.name} folder.",
                action_type=action.action_type,
                target=action.name,
            )
        except Exception as e:
            return ActionResult(
                status=ActionStatus.FAILURE,
                message=f"Failed to open {action.name}: {e}",
                action_type=action.action_type,
                target=action.name,
            )

    def list_actions(self) -> list[Action]:
        """Return all available actions."""
        return list(ALL_ACTIONS.values())

    def list_special_actions(self) -> list[Action]:
        """Return all special actions (file ops, coding, etc.)."""
        return list(ALL_SPECIAL_ACTIONS.values())

    def get_action_help(self) -> str:
        """Generate help text for available actions."""
        lines = ["Available Actions:"]
        lines.append("  Apps:")
        for action in ALLOWED_APPS.values():
            lines.append(f"    - {action.name}: {action.description}")
        lines.append("  Websites:")
        for action in ALLOWED_WEBSITES.values():
            lines.append(f"    - {action.name}: {action.description}")
        lines.append("  Folders:")
        for action in ALLOWED_FOLDERS.values():
            lines.append(f"    - {action.name}: {action.description}")
        lines.append("  Special:")
        for action in ALL_SPECIAL_ACTIONS.values():
            lines.append(f"    - {action.name}: {action.description}")
        return "\n".join(lines)


def create_action_engine(owner_mode: bool = True) -> ActionEngine:
    """Factory function to create ActionEngine."""
    return ActionEngine(owner_mode=owner_mode)