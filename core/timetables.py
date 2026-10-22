"""
MEUTON Timetable Management - College Day and Holiday timetable templates.

Provides a high-level manager for reusable College Day and Holiday timetable
templates using the existing ScheduleStore API. Templates contain editable time
block suggestions that users can modify.
"""

from typing import Optional, List
from core.schedule_store import (
    ScheduleStore, TimeTableTemplate, TimeBlock
)


class TimetableManager:
    """Manages reusable College Day and Holiday timetable templates.

    Uses the ScheduleStore backend for persistence. All time blocks are
    editable suggestions, not fixed rules.
    """

    DEFAULT_COLLEGE_DAY_NAME = "College Day"
    DEFAULT_HOLIDAY_NAME = "Holiday"

    # Default College Day time blocks (editable suggestions)
    DEFAULT_COLLEGE_DAY_BLOCKS = [
        {"day_of_week": 0, "start_time": "04:00", "end_time": "04:30",
         "subject": "Wake Up", "notes": "Start the day"},
        {"day_of_week": 0, "start_time": "04:30", "end_time": "05:30",
         "subject": "DSA Study", "notes": "Data Structures and Algorithms practice"},
        {"day_of_week": 0, "start_time": "05:45", "end_time": "06:00",
         "subject": "Fajr Prayer", "notes": "Morning prayer"},
        {"day_of_week": 0, "start_time": "06:00", "end_time": "07:00",
         "subject": "DSA Study", "notes": "Continue DSA practice"},
        {"day_of_week": 0, "start_time": "07:00", "end_time": "07:45",
         "subject": "Travel", "notes": "Commute to college"},
        {"day_of_week": 0, "start_time": "07:45", "end_time": "18:10",
         "subject": "College Classes", "notes": "Full day of classes"},
        {"day_of_week": 0, "start_time": "18:10", "end_time": "21:00",
         "subject": "Full Stack Project", "notes": "Evening coding project"},
        {"day_of_week": 0, "start_time": "21:00", "end_time": "23:00",
         "subject": "Revision", "notes": "Evening review"},
    ]

    # Default Holiday time blocks (editable suggestions)
    DEFAULT_HOLIDAY_BLOCKS = [
        {"day_of_week": 0, "start_time": "08:00", "end_time": "09:00",
         "subject": "Morning Routine", "notes": "Relaxed start to the day"},
        {"day_of_week": 0, "start_time": "09:00", "end_time": "11:00",
         "subject": "DSA Practice", "notes": "Data Structures and Algorithms practice"},
        {"day_of_week": 0, "start_time": "11:00", "end_time": "11:30",
         "subject": "Break", "notes": "Coffee/tea break"},
        {"day_of_week": 0, "start_time": "11:30", "end_time": "13:30",
         "subject": "Project Development", "notes": "Personal coding project"},
        {"day_of_week": 0, "start_time": "13:30", "end_time": "14:00",
         "subject": "Lunch Break", "notes": "Meal and rest"},
        {"day_of_week": 0, "start_time": "14:00", "end_time": "16:00",
         "subject": "College Revision", "notes": "Review course materials"},
        {"day_of_week": 0, "start_time": "16:00", "end_time": "16:30",
         "subject": "Prayer", "notes": "Afternoon prayer"},
        {"day_of_week": 0, "start_time": "16:30", "end_time": "18:00",
         "subject": "Leisure", "notes": "Rest and relaxation"},
        {"day_of_week": 0, "start_time": "20:00", "end_time": "22:00",
         "subject": "Evening Review", "notes": "Daily wrap-up"},
    ]

    def __init__(self, db_path: str = "data/meuton_memory.db"):
        self.store = ScheduleStore(db_path)

    # ---- Timetable Template CRUD ----

    def create_college_day_template(self) -> TimeTableTemplate:
        """Create the default 'College Day' timetable template with starter blocks."""
        template = self.store.create_timetable_template(
            self.DEFAULT_COLLEGE_DAY_NAME,
            "Default college day schedule with typical time blocks"
        )
        self._seed_default_blocks(template.id, self.DEFAULT_COLLEGE_DAY_BLOCKS)
        return template

    def create_holiday_template(self) -> TimeTableTemplate:
        """Create the default 'Holiday' timetable template with starter blocks."""
        template = self.store.create_timetable_template(
            self.DEFAULT_HOLIDAY_NAME,
            "Default holiday schedule with flexible time blocks"
        )
        self._seed_default_blocks(template.id, self.DEFAULT_HOLIDAY_BLOCKS)
        return template

    def get_template(self, template_id: int) -> Optional[TimeTableTemplate]:
        return self.store.get_timetable_template(template_id)

    def list_templates(self) -> list:
        return self.store.list_timetable_templates()

    def update_template(self, template_id: int, name: str = None,
                        description: str = None) -> bool:
        return self.store.update_timetable_template(template_id, name, description)

    def delete_template(self, template_id: int) -> bool:
        return self.store.delete_timetable_template(template_id)

    # ---- Time Block CRUD ----

    def list_blocks_by_template(self, template_id: int) -> list:
        return self.store.list_time_blocks_by_template(template_id)

    def update_block(self, block_id: int, **kwargs) -> bool:
        return self.store.update_time_block(block_id, **kwargs)

    def delete_block(self, block_id: int) -> bool:
        return self.store.delete_time_block(block_id)

    # ---- Seeding ----

    def _seed_default_blocks(self, template_id: int, blocks: list) -> None:
        """Seed default time blocks for a template, replacing any existing ones."""
        # Delete existing blocks for this template
        existing = self.list_blocks_by_template(template_id)
        for block in existing:
            self.delete_block(block.id)

        # Create new default blocks
        for block_data in blocks:
            self.store.create_time_block(
                template_id=template_id,
                day_of_week=block_data["day_of_week"],
                start_time=block_data["start_time"],
                end_time=block_data["end_time"],
                subject=block_data["subject"],
                location=None,
                notes=block_data.get("notes"),
            )

    def reset_template_to_defaults(self, template_id: int) -> None:
        """Remove all blocks and re-seed with default blocks for a template."""
        template = self.get_template(template_id)
        if template is None:
            raise ValueError(f"Template with ID {template_id} does not exist")
        if template.name == self.DEFAULT_COLLEGE_DAY_NAME:
            self._seed_default_blocks(template_id, self.DEFAULT_COLLEGE_DAY_BLOCKS)
        else:
            self._seed_default_blocks(template_id, self.DEFAULT_HOLIDAY_BLOCKS)

    # ---- Convenience: get blocks for a specific day ----

    def get_blocks_for_day(self, template_id: int, day_of_week: int) -> list:
        """Return all time blocks for a given day of week (0=Monday, 6=Sunday)."""
        all_blocks = self.list_blocks_by_template(template_id)
        return [b for b in all_blocks if b.day_of_week == day_of_week]


# Convenience function
def get_timetable_manager(db_path: Optional[str] = None) -> TimetableManager:
    """Get a TimetableManager instance with optional custom database path."""
    if db_path is None:
        return TimetableManager()
    return TimetableManager(db_path)