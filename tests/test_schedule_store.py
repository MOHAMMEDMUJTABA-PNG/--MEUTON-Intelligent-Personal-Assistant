"""
MEUTON Test Suite for Schedule Store
Run with: python -m pytest tests/test_schedule_store.py -v
Or: python tests/test_schedule_store.py
"""
import os
import sys
import sqlite3
import tempfile
import shutil
import pytest
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.schedule_store import (
    ScheduleStore, TimeTableTemplate, TimeBlock, Task, DailySchedule,
    ScheduleEntry, Reminder, Setting, Document, DocumentPage
)


@pytest.fixture
def temp_store():
    """Create a ScheduleStore with a temporary database for each test."""
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_schedule.db")
    store = ScheduleStore(db_path)
    yield store, db_path, temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


class TestScheduleStoreInitialization:
    """Tests for ScheduleStore initialization and database setup."""

    def test_initialization_creates_tables(self, temp_store):
        store, db_path, temp_dir = temp_store
        conn = sqlite3.connect(db_path)
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        conn.close()

        table_names = [t[0] for t in tables]
        expected_tables = [
            'document_pages', 'documents', 'daily_schedules', 'reminders',
            'schema_version', 'schedule_entries', 'settings', 'tasks',
            'time_blocks', 'timetable_templates'
        ]
        for table in expected_tables:
            assert table in table_names

    def test_initialization_creates_indexes(self, temp_store):
        store, db_path, temp_dir = temp_store
        conn = sqlite3.connect(db_path)
        indexes = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
        ).fetchall()
        conn.close()

        index_names = [i[0] for i in indexes]
        expected_indexes = [
            'idx_time_blocks_template',
            'idx_time_blocks_day_time',
            'idx_tasks_status',
            'idx_tasks_due_date',
            'idx_daily_schedules_date',
            'idx_schedule_entries_daily',
            'idx_schedule_entries_time',
            'idx_reminders_time',
            'idx_reminders_active',
            'idx_document_pages_doc',
        ]
        for idx in expected_indexes:
            assert idx in index_names

    def test_schema_version_inserted(self, temp_store):
        store, db_path, temp_dir = temp_store
        conn = sqlite3.connect(db_path)
        version = conn.execute("SELECT version FROM schema_version").fetchone()
        conn.close()
        assert version is not None
        assert version[0] == 1

    def test_repeat_initialization_idempotent(self, temp_store):
        store, db_path, temp_dir = temp_store
        # Initialize again - should not fail or corrupt data
        store2 = ScheduleStore(db_path)
        conn = sqlite3.connect(db_path)
        version = conn.execute("SELECT version FROM schema_version").fetchone()
        conn.close()
        assert version[0] == 1

    def test_foreign_keys_enabled(self, temp_store):
        store, _, _ = temp_store
        # Check foreign keys are enabled via store's connection
        conn = store._get_connection()
        result = conn.execute("PRAGMA foreign_keys").fetchone()
        conn.close()
        assert result[0] == 1  # Foreign keys enabled by default in our connections


class TestTimetableTemplateCRUD:
    """Tests for timetable template CRUD operations."""

    def test_create_timetable_template(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Weekday Schedule", "Work days")

        assert template.id > 0
        assert template.name == "Weekday Schedule"
        assert template.description == "Work days"
        assert template.created_at is not None
        assert template.updated_at is None

    def test_create_timetable_template_empty_name_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="cannot be empty"):
            store.create_timetable_template("", "Description")

    def test_create_timetable_template_whitespace_name_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="cannot be empty"):
            store.create_timetable_template("   ", "Description")

    def test_get_timetable_template(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Template")

        found = store.get_timetable_template(template.id)
        assert found is not None
        assert found.name == "Test Template"

    def test_get_timetable_template_nonexistent(self, temp_store):
        store, _, _ = temp_store
        assert store.get_timetable_template(999) is None

    def test_list_timetable_templates(self, temp_store):
        store, _, _ = temp_store
        store.create_timetable_template("Template A")
        store.create_timetable_template("Template B")

        templates = store.list_timetable_templates()
        assert len(templates) == 2

    def test_update_timetable_template(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Old Name", "Old Description")

        result = store.update_timetable_template(template.id, name="New Name", description="New Description")
        assert result is True

        updated = store.get_timetable_template(template.id)
        assert updated.name == "New Name"
        assert updated.description == "New Description"
        assert updated.updated_at is not None

    def test_update_timetable_template_empty_name_raises(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test")

        with pytest.raises(ValueError, match="cannot be empty"):
            store.update_timetable_template(template.id, name="")

    def test_delete_timetable_template(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("To Delete")

        result = store.delete_timetable_template(template.id)
        assert result is True

        assert store.get_timetable_template(template.id) is None


class TestTimeBlockCRUD:
    """Tests for time block CRUD operations."""

    def test_create_time_block(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")

        block = store.create_time_block(template.id, 0, "09:00", "17:00", "Work", "Office")

        assert block.id > 0
        assert block.template_id == template.id
        assert block.day_of_week == 0
        assert block.start_time == "09:00"
        assert block.end_time == "17:00"
        assert block.subject == "Work"
        assert block.location == "Office"

    def test_create_time_block_invalid_day_raises(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")

        with pytest.raises(ValueError, match="Day of week"):
            store.create_time_block(template.id, -1, "09:00", "17:00", "Work")

        with pytest.raises(ValueError, match="Day of week"):
            store.create_time_block(template.id, 7, "09:00", "17:00", "Work")

    def test_create_time_block_invalid_time_format_raises(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")

        with pytest.raises(ValueError, match="Start time"):
            store.create_time_block(template.id, 0, "9:0", "17:00", "Work")

    def test_create_time_block_end_before_start_raises(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")

        with pytest.raises(ValueError, match="after start time"):
            store.create_time_block(template.id, 0, "17:00", "09:00", "Work")

    def test_create_time_block_empty_subject_raises(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")

        with pytest.raises(ValueError, match="Subject"):
            store.create_time_block(template.id, 0, "09:00", "17:00", "")

    def test_create_time_block_nonexistent_template_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(sqlite3.IntegrityError):
            store.create_time_block(999, 0, "09:00", "17:00", "Work")

    def test_get_time_block(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")
        block = store.create_time_block(template.id, 1, "10:00", "11:00", "Meeting")

        found = store.get_time_block(block.id)
        assert found is not None
        assert found.subject == "Meeting"
        assert found.day_of_week == 1

    def test_list_time_blocks_by_template(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")
        store.create_time_block(template.id, 0, "09:00", "10:00", "Class A")
        store.create_time_block(template.id, 0, "10:00", "11:00", "Class B")
        store.create_time_block(template.id, 1, "09:00", "10:00", "Class C")

        blocks = store.list_time_blocks_by_template(template.id)
        assert len(blocks) == 3

    def test_update_time_block(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")
        block = store.create_time_block(template.id, 0, "09:00", "10:00", "Old Subject")

        result = store.update_time_block(block.id, subject="New Subject")
        assert result is True

        updated = store.get_time_block(block.id)
        assert updated.subject == "New Subject"

    def test_delete_time_block(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")
        block = store.create_time_block(template.id, 0, "09:00", "10:00", "Work")

        result = store.delete_time_block(block.id)
        assert result is True
        assert store.get_time_block(block.id) is None

    def test_delete_time_block_cascade(self, temp_store):
        """Deleting a template should cascade to time blocks."""
        store, _, _ = temp_store
        template = store.create_timetable_template("Test Schedule")
        block = store.create_time_block(template.id, 0, "09:00", "10:00", "Work")

        store.delete_timetable_template(template.id)
        assert store.get_time_block(block.id) is None


class TestTaskCRUD:
    """Tests for task CRUD operations."""

    def test_create_task(self, temp_store):
        store, _, _ = temp_store
        task = store.create_task("Finish project", "Complete MEUTON", 3, "pending", "2026-10-15")

        assert task.id > 0
        assert task.title == "Finish project"
        assert task.description == "Complete MEUTON"
        assert task.priority == 3
        assert task.status == "pending"
        assert task.due_date == "2026-10-15"

    def test_create_task_empty_title_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="title cannot be empty"):
            store.create_task("", "Description")

    def test_create_task_invalid_priority_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="Priority must be"):
            store.create_task("Test", priority=99)

    def test_create_task_invalid_status_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="Status must be"):
            store.create_task("Test", status="invalid")

    def test_create_task_invalid_due_date_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="Due date"):
            store.create_task("Test", due_date="10/15/2026")

    def test_get_task(self, temp_store):
        store, _, _ = temp_store
        task = store.create_task("My Task")

        found = store.get_task(task.id)
        assert found is not None
        assert found.title == "My Task"

    def test_get_task_nonexistent(self, temp_store):
        store, _, _ = temp_store
        assert store.get_task(999) is None

    def test_list_tasks_all(self, temp_store):
        store, _, _ = temp_store
        store.create_task("Task 1", priority=1)
        store.create_task("Task 2", priority=2)
        store.create_task("Task 3", priority=3)

        tasks = store.list_tasks()
        assert len(tasks) == 3

    def test_list_tasks_by_status(self, temp_store):
        store, _, _ = temp_store
        store.create_task("Task 1", status="pending")
        store.create_task("Task 2", status="in_progress")
        store.create_task("Task 3", status="pending")

        tasks = store.list_tasks(status="pending")
        assert len(tasks) == 2

    def test_list_tasks_invalid_status_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="Status must be"):
            store.list_tasks(status="invalid")

    def test_update_task(self, temp_store):
        store, _, _ = temp_store
        task = store.create_task("Old Title", "Old Desc", 1, "pending")

        result = store.update_task(task.id, title="New Title", status="completed", priority=2)
        assert result is True

        updated = store.get_task(task.id)
        assert updated.title == "New Title"
        assert updated.status == "completed"
        assert updated.priority == 2

    def test_delete_task(self, temp_store):
        store, _, _ = temp_store
        task = store.create_task("To Delete")

        result = store.delete_task(task.id)
        assert result is True
        assert store.get_task(task.id) is None


class TestDailyScheduleCRUD:
    """Tests for daily schedule CRUD operations."""

    def test_create_daily_schedule(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Weekday")

        today = date.today().isoformat()
        daily = store.create_daily_schedule(today, template.id, "Today's plan")

        assert daily.id > 0
        assert daily.schedule_date == today
        assert daily.template_id == template.id
        assert daily.notes == "Today's plan"

    def test_create_daily_schedule_no_template(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today, None, None)

        assert daily.id > 0
        assert daily.template_id is None

    def test_create_daily_schedule_invalid_date_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="date must be in YYYY-MM-DD"):
            store.create_daily_schedule("10/15/2026")

    def test_create_daily_schedule_nonexistent_template_raises(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        with pytest.raises(ValueError, match="does not exist"):
            store.create_daily_schedule(today, 999)

    def test_create_daily_schedule_duplicate_date_raises(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        store.create_daily_schedule(today)

        with pytest.raises(ValueError, match="already exists"):
            store.create_daily_schedule(today)

    def test_get_daily_schedule(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today, notes="Test")

        found = store.get_daily_schedule(daily.id)
        assert found is not None
        assert found.schedule_date == today
        assert found.notes == "Test"

    def test_get_daily_schedule_by_date(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        store.create_daily_schedule(today, notes="Test")

        found = store.get_daily_schedule_by_date(today)
        assert found is not None
        assert found.notes == "Test"

    def test_get_daily_schedule_by_date_nonexistent(self, temp_store):
        store, _, _ = temp_store
        assert store.get_daily_schedule_by_date("2026-01-01") is None

    def test_list_daily_schedules(self, temp_store):
        store, _, _ = temp_store
        store.create_daily_schedule("2026-10-01")
        store.create_daily_schedule("2026-10-02")

        schedules = store.list_daily_schedules()
        assert len(schedules) == 2

    def test_update_daily_schedule(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today)
        template = store.create_timetable_template("Updated Plan")

        result = store.update_daily_schedule(daily.id, template_id=template.id, notes="Updated")
        assert result is True

        updated = store.get_daily_schedule(daily.id)
        assert updated.template_id == template.id
        assert updated.notes == "Updated"

    def test_delete_daily_schedule(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today)

        result = store.delete_daily_schedule(daily.id)
        assert result is True
        assert store.get_daily_schedule(daily.id) is None


class TestScheduleEntryCRUD:
    """Tests for schedule entry CRUD operations."""

    def _setup_dependencies(self, store):
        template = store.create_timetable_template("Test Schedule")
        time_block = store.create_time_block(template.id, 0, "09:00", "10:00", "Subject")
        task = store.create_task("Test Task")
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today)
        return template, time_block, task, daily

    def test_create_schedule_entry(self, temp_store):
        store, _, _ = temp_store
        _, time_block, task, daily = self._setup_dependencies(store)

        entry = store.create_schedule_entry(
            daily.id, time_block.id, task.id, "Entry Title", "Description",
            "09:00", "09:30", True
        )

        assert entry.id > 0
        assert entry.daily_schedule_id == daily.id
        assert entry.time_block_id == time_block.id
        assert entry.task_id == task.id
        assert entry.title == "Entry Title"
        assert entry.description == "Description"
        assert entry.actual_start_time == "09:00"
        assert entry.actual_end_time == "09:30"
        assert entry.completed is True

    def test_create_schedule_entry_without_task(self, temp_store):
        store, _, _ = temp_store
        _, time_block, _, daily = self._setup_dependencies(store)

        entry = store.create_schedule_entry(
            daily.id, time_block.id, None, "Simple Entry"
        )

        assert entry.task_id is None

    def test_create_schedule_entry_nonexistent_daily_schedule_raises(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test")
        time_block = store.create_time_block(template.id, 0, "09:00", "10:00", "Subject")

        with pytest.raises(ValueError, match="Daily schedule.*does not exist"):
            store.create_schedule_entry(999, time_block.id, None, "Entry")

    def test_create_schedule_entry_nonexistent_time_block_raises(self, temp_store):
        store, _, _ = temp_store
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today)

        with pytest.raises(ValueError, match="Time block.*does not exist"):
            store.create_schedule_entry(daily.id, 999, None, "Entry")

    def test_create_schedule_entry_nonexistent_task_raises(self, temp_store):
        store, _, _ = temp_store
        template = store.create_timetable_template("Test")
        time_block = store.create_time_block(template.id, 0, "09:00", "10:00", "Subject")
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today)

        with pytest.raises(ValueError, match="Task.*does not exist"):
            store.create_schedule_entry(daily.id, time_block.id, 999, "Entry")

    def test_create_schedule_entry_empty_title_raises(self, temp_store):
        store, _, _ = temp_store
        _, time_block, _, daily = self._setup_dependencies(store)

        with pytest.raises(ValueError, match="title cannot be empty"):
            store.create_schedule_entry(daily.id, time_block.id, None, "")

    def test_create_schedule_entry_invalid_time_format_raises(self, temp_store):
        store, _, _ = temp_store
        _, time_block, _, daily = self._setup_dependencies(store)

        with pytest.raises(ValueError, match="Actual start time"):
            store.create_schedule_entry(
                daily.id, time_block.id, None, "Entry", actual_start_time="9:00"
            )

    def test_get_schedule_entry(self, temp_store):
        store, _, _ = temp_store
        _, time_block, task, daily = self._setup_dependencies(store)

        entry = store.create_schedule_entry(daily.id, time_block.id, task.id, "Entry")
        found = store.get_schedule_entry(entry.id)

        assert found is not None
        assert found.title == "Entry"

    def test_list_schedule_entries_by_daily_schedule(self, temp_store):
        store, _, _ = temp_store
        _, time_block, task, daily = self._setup_dependencies(store)

        store.create_schedule_entry(daily.id, time_block.id, task.id, "Entry 1")
        store.create_schedule_entry(daily.id, time_block.id, task.id, "Entry 2")
        store.create_schedule_entry(daily.id, time_block.id, task.id, "Entry 3")

        entries = store.list_schedule_entries_by_daily_schedule(daily.id)
        assert len(entries) == 3

    def test_update_schedule_entry(self, temp_store):
        store, _, _ = temp_store
        _, time_block, _, daily = self._setup_dependencies(store)
        entry = store.create_schedule_entry(daily.id, time_block.id, None, "Old Title")

        result = store.update_schedule_entry(entry.id, title="New Title", completed=True)
        assert result is True

        updated = store.get_schedule_entry(entry.id)
        assert updated.title == "New Title"
        assert updated.completed is True

    def test_delete_schedule_entry(self, temp_store):
        store, _, _ = temp_store
        _, time_block, _, daily = self._setup_dependencies(store)
        entry = store.create_schedule_entry(daily.id, time_block.id, None, "Delete Me")

        result = store.delete_schedule_entry(entry.id)
        assert result is True
        assert store.get_schedule_entry(entry.id) is None

    def test_delete_schedule_entry_cascade_from_daily_schedule(self, temp_store):
        store, _, _ = temp_store
        _, time_block, task, daily = self._setup_dependencies(store)
        entry = store.create_schedule_entry(daily.id, time_block.id, task.id, "Entry")

        store.delete_daily_schedule(daily.id)
        assert store.get_schedule_entry(entry.id) is None


class TestReminderCRUD:
    """Tests for reminder CRUD operations."""

    def test_create_reminder(self, temp_store):
        store, _, _ = temp_store
        reminder = store.create_reminder(
            "Buy groceries", "Milk and bread", "2026-10-15T09:00:00"
        )

        assert reminder.id > 0
        assert reminder.title == "Buy groceries"
        assert reminder.description == "Milk and bread"
        assert reminder.reminder_time == "2026-10-15T09:00:00"
        assert reminder.is_recurring is False
        assert reminder.is_active is True

    def test_create_reminder_empty_title_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="title cannot be empty"):
            store.create_reminder("", reminder_time="2026-10-15T09:00:00")

    def test_create_reminder_invalid_time_format_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="ISO format"):
            store.create_reminder("Test", reminder_time="2026-10-15 09:00")

    def test_get_reminder(self, temp_store):
        store, _, _ = temp_store
        reminder = store.create_reminder("Test", reminder_time="2026-10-15T09:00:00")

        found = store.get_reminder(reminder.id)
        assert found is not None
        assert found.title == "Test"

    def test_get_reminder_nonexistent(self, temp_store):
        store, _, _ = temp_store
        assert store.get_reminder(999) is None

    def test_list_reminders_all(self, temp_store):
        store, _, _ = temp_store
        store.create_reminder("R1", reminder_time="2026-10-15T09:00:00")
        store.create_reminder("R2", reminder_time="2026-10-16T09:00:00")

        reminders = store.list_reminders()
        assert len(reminders) == 2

    def test_list_reminders_active_only(self, temp_store):
        store, _, _ = temp_store
        r1 = store.create_reminder("Active", reminder_time="2026-10-15T09:00:00", is_active=True)
        r2 = store.create_reminder("Inactive", reminder_time="2026-10-16T09:00:00", is_active=False)

        active = store.list_reminders(active_only=True)
        assert len(active) == 1
        assert active[0].title == "Active"

    def test_update_reminder(self, temp_store):
        store, _, _ = temp_store
        reminder = store.create_reminder("Test", reminder_time="2026-10-15T09:00:00")

        result = store.update_reminder(reminder.id, title="Updated", is_active=False)
        assert result is True

        updated = store.get_reminder(reminder.id)
        assert updated.title == "Updated"
        assert updated.is_active is False

    def test_delete_reminder(self, temp_store):
        store, _, _ = temp_store
        reminder = store.create_reminder("Test", reminder_time="2026-10-15T09:00:00")

        result = store.delete_reminder(reminder.id)
        assert result is True
        assert store.get_reminder(reminder.id) is None


class TestSettingsCRUD:
    """Tests for settings CRUD operations."""

    def test_set_and_get_setting(self, temp_store):
        store, _, _ = temp_store
        setting = store.set_setting("language", "en-US", "User language preference")

        assert setting.id > 0
        assert setting.key == "language"
        assert setting.value == "en-US"

    def test_set_setting_empty_key_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="key cannot be empty"):
            store.set_setting("", "value")

    def test_set_setting_updates_existing(self, temp_store):
        store, _, _ = temp_store
        store.set_setting("language", "en-US")

        # Update the same key
        updated = store.set_setting("language", "ar-SA")

        assert updated.id is not None
        found = store.get_setting("language")
        assert found.value == "ar-SA"

    def test_get_setting_nonexistent(self, temp_store):
        store, _, _ = temp_store
        assert store.get_setting("nonexistent") is None

    def test_list_settings(self, temp_store):
        store, _, _ = temp_store
        store.set_setting("lang", "en")
        store.set_setting("theme", "dark")

        settings = store.list_settings()
        assert len(settings) == 2

    def test_delete_setting(self, temp_store):
        store, _, _ = temp_store
        store.set_setting("lang", "en")

        result = store.delete_setting("lang")
        assert result is True
        assert store.get_setting("lang") is None


class TestDocumentCRUD:
    """Tests for document CRUD operations."""

    def test_create_document(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Meeting Notes", "Some content here")

        assert doc.id > 0
        assert doc.title == "Meeting Notes"
        assert doc.content == "Some content here"

    def test_create_document_empty_title_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="title cannot be empty"):
            store.create_document("")

    def test_get_document(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")

        found = store.get_document(doc.id)
        assert found is not None
        assert found.title == "Test Doc"

    def test_list_documents(self, temp_store):
        store, _, _ = temp_store
        store.create_document("Doc A")
        store.create_document("Doc B")

        docs = store.list_documents()
        assert len(docs) == 2

    def test_update_document(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Old Title", "Old content")

        result = store.update_document(doc.id, title="New Title", content="New content")
        assert result is True

        updated = store.get_document(doc.id)
        assert updated.title == "New Title"
        assert updated.content == "New content"

    def test_delete_document(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("To Delete")

        result = store.delete_document(doc.id)
        assert result is True
        assert store.get_document(doc.id) is None

    def test_delete_document_cascades_pages(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Doc With Pages")
        page = store.create_document_page(doc.id, 1, "Page content")

        store.delete_document(doc.id)
        assert store.get_document_page(page.id) is None


class TestDocumentPageCRUD:
    """Tests for document page CRUD operations."""

    def test_create_document_page(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")
        page = store.create_document_page(doc.id, 1, "Page content")

        assert page.id > 0
        assert page.document_id == doc.id
        assert page.page_number == 1
        assert page.content == "Page content"

    def test_create_document_page_empty_content_raises(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")

        with pytest.raises(ValueError, match="content cannot be empty"):
            store.create_document_page(doc.id, 1, "")

    def test_create_document_page_nonexistent_doc_raises(self, temp_store):
        store, _, _ = temp_store
        with pytest.raises(ValueError, match="Document.*does not exist"):
            store.create_document_page(999, 1, "Content")

    def test_create_duplicate_page_number_raises(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")
        store.create_document_page(doc.id, 1, "First page")

        with pytest.raises(ValueError, match="already exists"):
            store.create_document_page(doc.id, 1, "Second page")

    def test_get_document_page(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")
        page = store.create_document_page(doc.id, 1, "Content")

        found = store.get_document_page(page.id)
        assert found is not None
        assert found.content == "Content"

    def test_get_document_pages_by_document(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")
        store.create_document_page(doc.id, 1, "Page 1")
        store.create_document_page(doc.id, 2, "Page 2")
        store.create_document_page(doc.id, 3, "Page 3")

        pages = store.get_document_pages_by_document(doc.id)
        assert len(pages) == 3
        assert pages[0].page_number == 1
        assert pages[2].page_number == 3

    def test_update_document_page(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")
        page = store.create_document_page(doc.id, 1, "Old content")

        result = store.update_document_page(page.id, content="New content")
        assert result is True

        updated = store.get_document_page(page.id)
        assert updated.content == "New content"

    def test_delete_document_page(self, temp_store):
        store, _, _ = temp_store
        doc = store.create_document("Test Doc")
        page = store.create_document_page(doc.id, 1, "Content")

        result = store.delete_document_page(page.id)
        assert result is True
        assert store.get_document_page(page.id) is None


class TestForeignKeys:
    """Tests for foreign key constraints."""

    def test_foreign_key_enforced_on_time_blocks(self, temp_store):
        """Time blocks referencing non-existent templates should fail."""
        store, db_path, _ = temp_store
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON")

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO time_blocks (template_id, day_of_week, start_time, end_time, subject, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (999, 0, "09:00", "10:00", "Subject", "2026-01-01")
            )
        conn.close()

    def test_foreign_key_cascade_delete_template(self, temp_store):
        """Deleting a template should cascade delete its time blocks."""
        store, _, _ = temp_store
        template = store.create_timetable_template("Template")
        block = store.create_time_block(template.id, 0, "09:00", "10:00", "Subject")

        store.delete_timetable_template(template.id)
        assert store.get_time_block(block.id) is None

    def test_foreign_key_cascade_delete_document(self, temp_store):
        """Deleting a document should cascade delete its pages."""
        store, _, _ = temp_store
        doc = store.create_document("Doc")
        page = store.create_document_page(doc.id, 1, "Content")

        store.delete_document(doc.id)
        assert store.get_document_page(page.id) is None

    def test_foreign_key_cascade_delete_daily_schedule(self, temp_store):
        """Deleting a daily schedule should cascade delete entries."""
        store, _, _ = temp_store
        template = store.create_timetable_template("T")
        block = store.create_time_block(template.id, 0, "09:00", "10:00", "Subject")
        task = store.create_task("Task")
        today = date.today().isoformat()
        daily = store.create_daily_schedule(today)
        entry = store.create_schedule_entry(daily.id, block.id, task.id, "Entry")

        store.delete_daily_schedule(daily.id)
        assert store.get_schedule_entry(entry.id) is None


class TestTransactionRollback:
    """Tests for transaction handling and rollback."""

    def test_invalid_time_block_rolls_back(self, temp_store):
        """Invalid time block insertion should rollback and not leave partial transactions."""
        store, _, _ = temp_store
        template = store.create_timetable_template("Template")

        # This should raise an error and rollback
        with pytest.raises(ValueError):
            store.create_time_block(template.id, 0, "10:00", "09:00", "Subject")  # end before start

        # Template should still exist
        assert store.get_timetable_template(template.id) is not None

    def test_cascade_delete_in_transaction(self, temp_store):
        """Cascade delete should work reliably within transactions."""
        store, _, _ = temp_store
        template = store.create_timetable_template("Template")
        block1 = store.create_time_block(template.id, 0, "09:00", "10:00", "Subject 1")
        block2 = store.create_time_block(template.id, 1, "11:00", "12:00", "Subject 2")

        store.delete_timetable_template(template.id)

        assert store.get_timetable_template(template.id) is None
        assert store.get_time_block(block1.id) is None
        assert store.get_time_block(block2.id) is None


class TestScheduleStoreStats:
    """Tests for statistics and utility methods."""

    def test_get_stats_empty(self, temp_store):
        store, _, _ = temp_store
        stats = store.get_stats()

        assert "timetable_templates_count" in stats
        assert "time_blocks_count" in stats
        assert "tasks_count" in stats
        assert "daily_schedules_count" in stats
        assert "schedule_entries_count" in stats
        assert "reminders_count" in stats
        assert "settings_count" in stats
        assert "documents_count" in stats
        assert "document_pages_count" in stats
        assert all(v == 0 for k, v in stats.items() if k.endswith('_count'))

    def test_get_stats_with_data(self, temp_store):
        store, _, _ = temp_store
        store.create_timetable_template("T1")
        store.create_timetable_template("T2")
        store.create_task("Task 1")
        store.create_reminder("R1", reminder_time="2026-10-15T09:00:00")

        stats = store.get_stats()

        assert stats["timetable_templates_count"] == 2
        assert stats["tasks_count"] == 1
        assert stats["reminders_count"] == 1
        assert stats["reminder_active_count"] == 1


class TestMemoriesCompatibility:
    """Test that ScheduleStore does not interfere with the existing memories table."""

    def test_memories_table_not_dropped(self, temp_store):
        """ScheduleStore initialization must not drop existing memories table."""
        store, db_path, _ = temp_store

        # Simulate existing memories table with data
        conn = sqlite3.connect(db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)
        conn.execute(
            "INSERT INTO memories (content, category, created_at) VALUES (?, ?, ?)",
            ("Existing memory", "general", "2026-01-01T00:00:00")
        )
        conn.commit()
        conn.close()

        # Reinitialize ScheduleStore - should not affect memories table
        store2 = ScheduleStore(db_path)

        conn = sqlite3.connect(db_path)
        memories = conn.execute("SELECT content FROM memories").fetchall()
        conn.close()

        assert len(memories) == 1
        assert memories[0][0] == "Existing memory"

    def test_schedule_store_works_alongside_memories(self, temp_store):
        """ScheduleStore and MemoryStore should work independently on the same database."""
        store, db_path, _ = temp_store

        # Create memories table
        conn = sqlite3.connect(db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'general',
                created_at TEXT NOT NULL,
                updated_at TEXT
            )
        """)
        conn.execute(
            "INSERT INTO memories (content, category, created_at) VALUES (?, ?, ?)",
            ("Memory 1", "general", "2026-01-01")
        )
        conn.commit()
        conn.close()

        # Use ScheduleStore
        store.create_timetable_template("Template")
        store.create_task("Task 1")

        # Verify memories still exist
        conn = sqlite3.connect(db_path)
        memory_count = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        schedule_count = conn.execute("SELECT COUNT(*) FROM timetable_templates").fetchone()[0]
        task_count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        conn.close()

        assert memory_count == 1
        assert schedule_count == 1
        assert task_count == 1


def run_tests():
    import subprocess
    result = subprocess.run(
        [sys.executable, "-m", "pytest", __file__, "-v"],
        capture_output=True,
        text=True
    )
    print(result.stdout)
    if result.stderr:
        print(result.stderr)
    return result.returncode == 0


if __name__ == "__main__":
    print("Running MEUTON Schedule Store Tests...")
    print("=" * 50)

    test_instance = TestScheduleStore()

    # Run all test methods from all test classes
    import inspect
    test_classes = [
        TestScheduleStoreInitialization,
        TestTimetableTemplateCRUD,
        TestTimeBlockCRUD,
        TestTaskCRUD,
        TestDailyScheduleCRUD,
        TestScheduleEntryCRUD,
        TestReminderCRUD,
        TestSettingsCRUD,
        TestDocumentCRUD,
        TestDocumentPageCRUD,
        TestForeignKeys,
        TestTransactionRollback,
        TestScheduleStoreStats,
        TestMemoriesCompatibility,
    ]

    passed = 0
    failed = 0

    for test_class in test_classes:
        for method_name in dir(test_class):
            if method_name.startswith("test_"):
                method = getattr(test_class, method_name)
                if callable(method):
                    # Handle fixtures manually for __main__ execution
                    if method_name == "test_foreign_key_enforced_on_time_blocks":
                        temp_dir = tempfile.mkdtemp()
                        db_path = os.path.join(temp_dir, "test_schedule.db")
                        store = ScheduleStore(db_path)
                        try:
                            conn = sqlite3.connect(db_path)
                            conn.execute("PRAGMA foreign_keys = ON")
                            try:
                                conn.execute(
                                    "INSERT INTO time_blocks (template_id, day_of_week, start_time, end_time, subject, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                                    (999, 0, "09:00", "10:00", "Subject", "2026-01-01")
                                )
                                conn.close()
                                print(f"[FAIL] {method_name}: Should have raised IntegrityError")
                                failed += 1
                            except sqlite3.IntegrityError:
                                conn.close()
                                print(f"[PASS] {method_name}")
                                passed += 1
                        finally:
                            shutil.rmtree(temp_dir, ignore_errors=True)
                    else:
                        # Use pytest for proper fixture handling
                        continue

    print("=" * 50)
    print(f"Manual test results: {passed} passed, {failed} failed")
    print("For full test suite with fixtures, run: python -m pytest tests/test_schedule_store.py -v")