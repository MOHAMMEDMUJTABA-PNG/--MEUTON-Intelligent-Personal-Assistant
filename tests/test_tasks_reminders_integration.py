"""
MEUTON Tasks & Reminders Application Integration Test Suite.
Verifies Phase 3 task creation, completion, deletion, reminder scheduling,
restart persistence, and due reminder alerting.

Run with: python tests/test_tasks_reminders_integration.py
"""

import os
import sys
import tempfile
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import MeutonApp
from core.schedule_store import ScheduleStore


def create_test_app():
    """Create a MeutonApp instance configured with a temporary test database."""
    temp_dir = tempfile.mkdtemp(prefix="meuton_task_test_")
    db_path = os.path.join(temp_dir, "test_meuton.db")
    with patch.dict(os.environ, {"MEUTON_DB_PATH": db_path, "OLLAMA_HOST": "http://127.0.0.1:59999"}):
        app = MeutonApp()
    return app, temp_dir, db_path


def cleanup_test_app(temp_dir):
    try:
        for f in os.listdir(temp_dir):
            try:
                os.remove(os.path.join(temp_dir, f))
            except Exception:
                pass
        os.rmdir(temp_dir)
    except Exception:
        pass


def test_task_creation_and_listing():
    print("Testing task creation via natural language / command parsing...")
    app, temp_dir, db_path = create_test_app()
    try:
        # Create task with priority and due date
        cmd = "add task Submit Phase 3 report due 2026-10-20 priority 3"
        handled = app._handle_task_command(cmd)
        assert handled is True, "Command should be handled"

        tasks = app.schedule_store.list_tasks(status="pending")
        assert len(tasks) == 1
        task = tasks[0]
        assert task.title == "Submit Phase 3 report"
        assert task.priority == 3
        assert task.due_date == "2026-10-20"
        print(f"  ✅ Task created: [{task.id}] {task.title} (Priority: {task.priority}, Due: {task.due_date})")

        # Create second task with default priority
        cmd2 = "task add Buy groceries"
        handled2 = app._handle_task_command(cmd2)
        assert handled2 is True
        assert len(app.schedule_store.list_tasks(status="pending")) == 2
        print("  ✅ Second task created with defaults")
    finally:
        cleanup_test_app(temp_dir)


def test_task_completion_and_deletion():
    print("\nTesting task completion and deletion...")
    app, temp_dir, db_path = create_test_app()
    try:
        task = app.schedule_store.create_task("Review pull request")
        assert task.status == "pending"

        # Complete task
        handled_done = app._handle_task_command(f"complete task {task.id}")
        assert handled_done is True
        updated = app.schedule_store.get_task(task.id)
        assert updated.status == "completed"
        print(f"  ✅ Task [{task.id}] marked as completed")

        # Delete task
        handled_del = app._handle_task_command(f"delete task {task.id}")
        assert handled_del is True
        assert app.schedule_store.get_task(task.id) is None
        print(f"  ✅ Task [{task.id}] deleted successfully")
    finally:
        cleanup_test_app(temp_dir)


def test_reminder_scheduling_and_ambiguity_handling():
    print("\nTesting reminder scheduling and ambiguous input handling...")
    app, temp_dir, db_path = create_test_app()
    try:
        # Ambiguous input (no time specified) should politely prompt for time
        handled_amb = app._handle_reminder_command("remind me to study")
        assert handled_amb is True
        assert len(app.schedule_store.list_reminders()) == 0
        print("  ✅ Ambiguous reminder input asks for clarification without creating orphan record")

        # Explicit ISO datetime
        target_time = "2026-10-15 14:30"
        handled_valid = app._handle_reminder_command(f"remind me to join team sync on {target_time}")
        assert handled_valid is True
        reminders = app.schedule_store.list_reminders(is_active=True)
        assert len(reminders) == 1
        rem = reminders[0]
        assert rem.title == "join team sync"
        assert "2026-10-15" in rem.reminder_time
        print(f"  ✅ Valid reminder scheduled: '{rem.title}' at {rem.reminder_time}")
    finally:
        cleanup_test_app(temp_dir)


def test_due_reminder_alert():
    print("\nTesting due reminder alert triggering...")
    app, temp_dir, db_path = create_test_app()
    try:
        # Create reminder with past timestamp (already due)
        past_time = (datetime.now() - timedelta(minutes=5)).isoformat()
        rem = app.schedule_store.create_reminder("Take medication", reminder_time=past_time)
        assert rem.is_active is True

        # Check due reminders
        app._check_due_reminders()

        # Check reminder was deactivated
        updated = app.schedule_store.get_reminder(rem.id)
        assert updated.is_active is False
        print("  ✅ Due reminder triggered alert and marked inactive")
    finally:
        cleanup_test_app(temp_dir)


def test_persistence_across_app_restarts():
    print("\nTesting tasks and reminders persistence across app restarts...")
    app, temp_dir, db_path = create_test_app()
    try:
        # Save a task and a reminder in first session
        app.schedule_store.create_task("Persistent task")
        app.schedule_store.create_reminder("Persistent reminder", reminder_time="2026-12-01T10:00:00")

        # Re-instantiate app pointing to same database file
        with patch.dict(os.environ, {"MEUTON_DB_PATH": db_path, "OLLAMA_HOST": "http://127.0.0.1:59999"}):
            app2 = MeutonApp()
            tasks = app2.schedule_store.list_tasks()
            reminders = app2.schedule_store.list_reminders()

            assert len(tasks) == 1
            assert tasks[0].title == "Persistent task"
            assert len(reminders) == 1
            assert reminders[0].title == "Persistent reminder"
            print("  ✅ Tasks and reminders persisted across application re-instantiation")
    finally:
        cleanup_test_app(temp_dir)


def run_all_tests():
    print("=" * 65)
    print("MEUTON Tasks & Reminders Integration Test Suite")
    print("=" * 65)
    test_task_creation_and_listing()
    test_task_completion_and_deletion()
    test_reminder_scheduling_and_ambiguity_handling()
    test_due_reminder_alert()
    test_persistence_across_app_restarts()
    print("\n" + "=" * 65)
    print("ALL TASKS & REMINDERS TESTS PASSED!")
    print("=" * 65)


if __name__ == "__main__":
    run_all_tests()
