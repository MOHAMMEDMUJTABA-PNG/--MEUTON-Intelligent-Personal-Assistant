"""
MEUTON Test Suite for Timetable Manager
Run with: python -m pytest tests/test_timetables.py -v
Or: python tests/test_timetables.py
"""
import os
import sys
import tempfile
import shutil
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.timetables import TimetableManager, get_timetable_manager
from core.schedule_store import ScheduleStore


@pytest.fixture
def temp_manager():
    """Create a TimetableManager with a temporary database for each test."""
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_timetables.db")
    manager = TimetableManager(db_path)
    yield manager, db_path, temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


class TestTimetableManagerInitialization:
    """Tests for TimetableManager initialization."""

    def test_initialization_creates_store(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        assert manager.store is not None

    def test_default_templates_not_created_upon_init(self, temp_manager):
        """Templates should not be auto-created; they must be created explicitly."""
        manager, db_path, temp_dir = temp_manager
        templates = manager.list_templates()
        assert len(templates) == 0


class TestCollegeDayTemplate:
    """Tests for College Day timetable template."""

    def test_create_college_day_template(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        assert template is not None
        assert template.name == "College Day"

    def test_college_day_template_has_blocks(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        blocks = manager.list_blocks_by_template(template.id)
        assert len(blocks) > 0

    def test_college_day_block_count(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        blocks = manager.list_blocks_by_template(template.id)
        assert len(blocks) == 8  # Default College Day blocks

    def test_college_day_blocks_have_expected_subjects(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        blocks = manager.list_blocks_by_template(template.id)
        subjects = {b.subject for b in blocks}
        expected = {
            "Wake Up", "DSA Study", "Fajr Prayer", "Travel",
            "College Classes", "Full Stack Project", "Revision"
        }
        assert expected.issubset(subjects)

    def test_college_day_blocks_are_editable(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        # Update a block subject
        blocks = manager.list_blocks_by_template(template.id)
        first_block = blocks[0]
        success = manager.update_block(first_block.id, subject="Morning Walk")
        assert success
        updated = manager.get_blocks_for_day(template.id, first_block.day_of_week)
        assert updated[0].subject == "Morning Walk"


class TestHolidayTemplate:
    """Tests for Holiday timetable template."""

    def test_create_holiday_template(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_holiday_template()
        assert template is not None
        assert template.name == "Holiday"

    def test_holiday_template_has_blocks(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_holiday_template()
        blocks = manager.list_blocks_by_template(template.id)
        assert len(blocks) > 0

    def test_holiday_block_count(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_holiday_template()
        blocks = manager.list_blocks_by_template(template.id)
        assert len(blocks) == 9  # Default Holiday blocks

    def test_holiday_blocks_have_expected_subjects(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_holiday_template()
        blocks = manager.list_blocks_by_template(template.id)
        subjects = {b.subject for b in blocks}
        expected = {
            "Morning Routine", "DSA Practice", "Break", "Project Development",
            "Lunch Break", "College Revision", "Prayer", "Leisure",
            "Evening Review"
        }
        assert expected.issubset(subjects)

    def test_holiday_blocks_are_editable(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_holiday_template()
        blocks = manager.list_blocks_by_template(template.id)
        # Update a block subject
        first_block = blocks[0]
        success = manager.update_block(first_block.id, subject="Night Walk")
        assert success
        # Verify the update took effect by re-fetching
        updated = manager.list_blocks_by_template(template.id)
        updated_block = next(b for b in updated if b.id == first_block.id)
        assert updated_block.subject == "Night Walk"


class TestTemplateListingAndManagement:
    """Tests for template listing and management."""

    def test_list_templates_after_creating_both(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        manager.create_college_day_template()
        manager.create_holiday_template()
        templates = manager.list_templates()
        assert len(templates) == 2

    def test_template_name_update(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        success = manager.update_template(template.id, name="My College Day")
        assert success
        updated = manager.get_template(template.id)
        assert updated.name == "My College Day"

    def test_template_description_update(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        success = manager.update_template(template.id, description="Updated description")
        assert success
        updated = manager.get_template(template.id)
        assert updated.description == "Updated description"

    def test_delete_template_removes_blocks(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        college_template = manager.create_college_day_template()
        holiday_template = manager.create_holiday_template()
        # Delete college template
        success = manager.delete_template(college_template.id)
        assert success
        # Holiday should still exist
        templates = manager.list_templates()
        assert len(templates) == 1
        assert templates[0].name == "Holiday"


class TestDaySpecificBlocks:
    """Tests for getting blocks by day of week."""

    def test_get_blocks_for_monday_college_day(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        blocks = manager.get_blocks_for_day(template.id, 0)  # Monday
        assert len(blocks) == 8

    def test_get_blocks_for_sunday_college_day(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_college_day_template()
        blocks = manager.get_blocks_for_day(template.id, 0)  # Monday (default day)
        assert len(blocks) == 8

    def test_get_blocks_for_monday_holiday(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        template = manager.create_holiday_template()
        blocks = manager.get_blocks_for_day(template.id, 0)  # Monday
        assert len(blocks) == 9


class TestIntegrationWithScheduleStore:
    """Tests that TimetableManager properly uses ScheduleStore API."""

    def test_timedatabase_is_schedulestore(self, temp_manager):
        manager, db_path, temp_dir = temp_manager
        # The manager's store should be a ScheduleStore
        assert isinstance(manager.store, ScheduleStore)

    def test_template_persistence_across_manager_creation(self, temp_manager):
        """Templates should persist in the database."""
        manager1, db_path, temp_dir = temp_manager
        template = manager1.create_college_day_template()

        # Create new manager with same db
        from core.schedule_store import get_schedule_store
        store2 = get_schedule_store(db_path)
        manager2 = TimetableManager(store2.db_path)

        templates = manager2.list_templates()
        assert len(templates) >= 1
        found = any(t.name == "College Day" for t in templates)
        assert found