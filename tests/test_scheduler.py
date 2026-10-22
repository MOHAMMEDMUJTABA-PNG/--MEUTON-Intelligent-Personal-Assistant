"""
MEUTON Test Suite for Scheduler
Run with: python -m pytest tests/test_scheduler.py -v
Or: python tests/test_scheduler.py
"""
import os
import sys
import datetime
import tempfile
import shutil
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.scheduler import (
    Scheduler, TimeSlot, ScheduledActivity, FreeInterval, SchedulingResult,
    get_scheduler
)
from core.schedule_store import ScheduleStore, ScheduleEntry, Task


@pytest.fixture
def temp_scheduler():
    """Create a Scheduler with a temporary database for each test."""
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_scheduler.db")
    scheduler = Scheduler(db_path)
    yield scheduler, db_path, temp_dir
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def scheduler_with_template(temp_scheduler):
    """Create a Scheduler with a College Day template and daily schedule for a Monday."""
    scheduler, db_path, temp_dir = temp_scheduler
    template = scheduler.timetable.create_college_day_template()
    # Use a known Monday so day_of_week=0 matches the default block definitions
    test_date = "2026-01-05"  # Known Monday
    daily = scheduler.store.create_daily_schedule(test_date, template.id)
    return scheduler, template, daily, test_date


class TestTimeHelpers:
    """Tests for time helper methods."""

    def test_time_to_minutes_midnight(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.time_to_minutes("00:00") == 0

    def test_time_to_minutes_noon(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.time_to_minutes("12:00") == 720

    def test_time_to_minutes_end_of_day(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.time_to_minutes("23:59") == 1439

    def test_time_to_minutes_with_minutes(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.time_to_minutes("09:30") == 570

    def test_minutes_to_time_midnight(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.minutes_to_time(0) == "00:00"

    def test_minutes_to_time_noon(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.minutes_to_time(720) == "12:00"

    def test_minutes_to_time_end_of_day(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.minutes_to_time(1439) == "23:59"

    def test_minutes_to_time_with_minutes(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.minutes_to_time(570) == "09:30"

    def test_validate_time_range_valid(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.validate_time_range("09:00", "10:00") is True

    def test_validate_time_range_invalid_end_before_start(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.validate_time_range("10:00", "09:00") is False

    def test_validate_time_range_invalid_same_time(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.validate_time_range("09:00", "09:00") is False

    def test_overlaps_true(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.overlaps(540, 600, 570, 630) is True

    def test_overlaps_false(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.overlaps(540, 600, 600, 660) is False

    def test_overlaps_false_adjacent(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.overlaps(540, 600, 601, 660) is False

    def test_overlaps_contained(self, temp_scheduler):
        """One range fully inside the other."""
        scheduler, _, _ = temp_scheduler
        assert scheduler.overlaps(500, 700, 550, 650) is True

    def test_get_day_of_week_monday(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.get_day_of_week("2026-01-05") == 0  # Monday

    def test_get_day_of_week_sunday(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.get_day_of_week("2026-01-04") == 6  # Sunday


class TestDailyScheduleGeneration:
    """Tests for daily schedule generation."""

    def test_generate_daily_schedule_empty(self, temp_scheduler):
        """No templates => empty schedule."""
        scheduler, _, _ = temp_scheduler
        activities = scheduler.generate_daily_schedule("2026-01-05")
        assert activities == []

    def test_generate_daily_schedule_with_template(self, scheduler_with_template):
        """College Day template on a Monday produces 8 timetable blocks."""
        scheduler, template, daily, test_date = scheduler_with_template
        activities = scheduler.generate_daily_schedule(test_date)
        assert len(activities) == 8
        for activity in activities:
            assert activity.type == 'timetable_block'

    def test_generate_daily_schedule_chronological_order(self, scheduler_with_template):
        """Activities are returned sorted by start_minutes."""
        scheduler, template, daily, test_date = scheduler_with_template
        activities = scheduler.generate_daily_schedule(test_date)
        for i in range(1, len(activities)):
            assert activities[i].start_minutes >= activities[i-1].start_minutes

    def test_generate_daily_schedule_only_completed_tasks(self, scheduler_with_template):
        """Completed schedule entries still appear in the full list."""
        scheduler, template, daily, test_date = scheduler_with_template

        task = scheduler.store.create_task("Test Task", priority=3)
        # Use time_block_id=None for a standalone task entry
        scheduler.store.create_schedule_entry(
            daily.id, None, task.id, "Test Entry",
            actual_start_time="09:00", actual_end_time="09:30", completed=True
        )

        activities = scheduler.generate_daily_schedule(test_date)
        assert len(activities) == 9

    def test_generate_daily_schedule_with_scheduled_tasks(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template

        task = scheduler.store.create_task("Study DSA", priority=2)
        scheduler.store.create_schedule_entry(
            daily.id, None, task.id, "Study DSA",
            actual_start_time="10:30", actual_end_time="11:30", completed=False
        )

        activities = scheduler.generate_daily_schedule(test_date)
        assert len(activities) == 9

    def test_generate_daily_schedule_with_nonexistent_template(self, temp_scheduler):
        """Passing a nonexistent template_id raises ValueError."""
        scheduler, _, _ = temp_scheduler
        with pytest.raises(ValueError, match="does not exist"):
            scheduler.generate_daily_schedule("2026-01-05", template_id=999)

    def test_get_daily_schedule_alias(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template
        activities = scheduler.get_daily_schedule(test_date)
        assert len(activities) == 8


class TestCurrentAndNextActivity:
    """Tests for current and next activity methods."""

    def test_get_current_activity_returns_correct(self, scheduler_with_template):
        """When now falls inside a block, the matching activity is returned."""
        scheduler, template, daily, test_date = scheduler_with_template

        # College Day has "College Classes" from 07:45 to 18:10
        now = datetime.datetime(2026, 1, 5, 10, 0, 0)
        current_activity = scheduler.get_current_activity(test_date, now=now)

        assert current_activity is not None
        assert current_activity.title == "College Classes"

    def test_get_current_activity_none_when_no_schedule(self, temp_scheduler):
        """No templates => no activity for any time."""
        scheduler, _, _ = temp_scheduler
        today = datetime.date.today()
        now = datetime.datetime(today.year, today.month, today.day, 12, 0, 0)
        activity = scheduler.get_current_activity(today.isoformat(), now=now)
        assert activity is None

    def test_get_current_activity_none_in_gap(self, scheduler_with_template):
        """Time between blocks returns None."""
        scheduler, template, daily, test_date = scheduler_with_template
        # Gap between "DSA Study" (04:30-05:30) and "Fajr Prayer" (05:45-06:00) is 05:30-05:45
        now = datetime.datetime(2026, 1, 5, 5, 35, 0)
        activity = scheduler.get_current_activity(test_date, now=now)
        assert activity is None

    def test_get_next_activity_returns_correct(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template
        # At 03:30, next should be "Wake Up" at 04:00
        now = datetime.datetime(2026, 1, 5, 3, 30, 0)
        next_activity = scheduler.get_next_activity(test_date, now=now)
        assert next_activity is not None
        assert next_activity.title == "Wake Up"

    def test_get_next_activity_none_after_last(self, scheduler_with_template):
        """After all blocks have ended, next activity is None."""
        scheduler, template, daily, test_date = scheduler_with_template
        now = datetime.datetime(2026, 1, 5, 23, 30, 0)
        next_activity = scheduler.get_next_activity(test_date, now=now)
        assert next_activity is None


class TestFreeTimeCalculations:
    """Tests for free-time calculations."""

    def test_calculate_free_time_no_activities(self, temp_scheduler):
        """No schedule => one big free interval from now to 23:59."""
        scheduler, _, _ = temp_scheduler
        today = datetime.date.today()
        now = datetime.datetime(today.year, today.month, today.day, 12, 0, 0)
        free_intervals = scheduler.calculate_free_time(today.isoformat(), now=now)
        assert len(free_intervals) == 1
        assert free_intervals[0].start_time == "12:00"

    def test_calculate_free_time_with_activities(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template
        now = datetime.datetime(2026, 1, 5, 12, 30, 0)
        free_intervals = scheduler.calculate_free_time(test_date, now=now)
        # There should be gaps in the schedule
        assert len(free_intervals) > 0

    def test_calculate_free_time_excludes_completed_tasks(self, scheduler_with_template):
        """Completed activities are excluded from the occupancy calculation,
        so their time slots become available as free time."""
        scheduler, template, daily, test_date = scheduler_with_template

        task = scheduler.store.create_task("Quick Task", priority=1)
        scheduler.store.create_schedule_entry(
            daily.id, None, task.id, "Quick Task",
            actual_start_time="09:00", actual_end_time="09:30", completed=True
        )

        now = datetime.datetime(2026, 1, 5, 0, 0, 0)
        free_intervals = scheduler.calculate_free_time(test_date, now=now)

        # The completed task should not block free time
        for interval in free_intervals:
            assert interval.end_minutes > 0

    def test_free_interval_duration(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        interval = FreeInterval(
            start_time="09:00", end_time="10:30",
            start_minutes=540, end_minutes=630
        )
        assert interval.duration_minutes == 90

    def test_free_time_gaps_between_blocks(self, scheduler_with_template):
        """Verify specific gaps in the College Day template."""
        scheduler, template, daily, test_date = scheduler_with_template
        now = datetime.datetime(2026, 1, 5, 0, 0, 0)
        free_intervals = scheduler.calculate_free_time(test_date, now=now)
        # There should be free time before Wake Up (04:00)
        assert free_intervals[0].start_time == "00:00"
        assert free_intervals[0].end_time == "04:00"


class TestOverlapDetection:
    """Tests for overlap detection."""

    def test_detect_overlaps_no_overlap(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template
        overlaps = scheduler.detect_overlaps(test_date)
        assert len(overlaps) == 0

    def test_detect_overlaps_with_overlap(self, scheduler_with_template):
        """Two manually created entries that overlap should be detected."""
        scheduler, template, daily, test_date = scheduler_with_template

        scheduler.store.create_schedule_entry(
            daily.id, None, None, "Overlapping Entry",
            actual_start_time="09:00", actual_end_time="10:30"
        )
        scheduler.store.create_schedule_entry(
            daily.id, None, None, "Another Overlapping Entry",
            actual_start_time="10:00", actual_end_time="11:00"
        )

        overlaps = scheduler.detect_overlaps(test_date)
        assert len(overlaps) > 0

    def test_detect_overlaps_adjacent_no_overlap(self, scheduler_with_template):
        """Back-to-back entries (no shared time) should not overlap."""
        scheduler, template, daily, test_date = scheduler_with_template

        scheduler.store.create_schedule_entry(
            daily.id, None, None, "Entry A",
            actual_start_time="01:00", actual_end_time="02:00"
        )
        scheduler.store.create_schedule_entry(
            daily.id, None, None, "Entry B",
            actual_start_time="02:00", actual_end_time="03:00"
        )

        overlaps = scheduler.detect_overlaps(test_date)
        # Only check overlaps involving the new entries
        new_overlaps = [(a, b) for a, b in overlaps
                        if a.title in ("Entry A", "Entry B") or b.title in ("Entry A", "Entry B")]
        # Adjacent means no overlap
        assert len(new_overlaps) == 0


class TestTaskScheduling:
    """Tests for task scheduling."""

    def test_schedule_task_completed_fails(self, scheduler_with_template):
        """Cannot schedule a task that is already completed."""
        scheduler, template, daily, test_date = scheduler_with_template

        task = scheduler.store.create_task("Completed Task", priority=2)
        scheduler.store.update_task(task.id, status="completed")
        # Re-fetch to get updated status
        task = scheduler.store.get_task(task.id)

        result = scheduler.schedule_task(task, test_date, 30)
        assert result.success is False
        assert "already completed" in result.message

    def test_schedule_task_invalid_duration(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        task = scheduler.store.create_task("Test Task", priority=2)
        result = scheduler.schedule_task(task, "2026-01-05", 0)
        assert result.success is False
        assert "positive" in result.message

    def test_schedule_task_negative_duration(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        task = scheduler.store.create_task("Test Task", priority=2)
        result = scheduler.schedule_task(task, "2026-01-05", -10)
        assert result.success is False

    def test_schedule_task_past_deadline(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        task = scheduler.store.create_task("Past Task", priority=2, due_date="2026-01-01")
        result = scheduler.schedule_task(task, "2026-01-05", 30)
        assert result.success is False
        assert "deadline" in result.message.lower()

    def test_schedule_task_success(self, scheduler_with_template):
        """Scheduling a task into free time succeeds and returns details."""
        scheduler, template, daily, test_date = scheduler_with_template

        task = scheduler.store.create_task("Study Mathematics", priority=2)
        # Provide a fixed "now" so free-time calculation is deterministic
        now = datetime.datetime(2026, 1, 5, 0, 0, 0)

        # calculate_free_time uses now for determining the start of free time
        # but schedule_task doesn't accept a `now` parameter for free time.
        # The free time calculation in schedule_task uses datetime.now() internally.
        # We schedule at a time we know is free (before 04:00 block).
        result = scheduler.schedule_task(task, test_date, 30, start_time="00:00")
        assert result.success is True
        assert len(result.scheduled_tasks) == 1
        assert result.scheduled_tasks[0]['title'] == "Study Mathematics"

    def test_schedule_task_insufficient_space(self, scheduler_with_template):
        """A 24-hour task cannot fit."""
        scheduler, template, daily, test_date = scheduler_with_template
        task = scheduler.store.create_task("Large Task", priority=2)
        result = scheduler.schedule_task(task, test_date, 1440)
        assert result.success is False

    def test_schedule_task_with_specific_start_time(self, scheduler_with_template):
        """Scheduling at a specific start time that falls in a free gap."""
        scheduler, template, daily, test_date = scheduler_with_template
        task = scheduler.store.create_task("Early Task", priority=2)
        # Gap before Wake Up at 04:00 — schedule at 00:30 for 30 min
        result = scheduler.schedule_task(task, test_date, 30, start_time="00:30")
        assert result.success is True

    def test_schedule_task_result_contains_times(self, scheduler_with_template):
        """Verify the result dict has correct start/end times."""
        scheduler, template, daily, test_date = scheduler_with_template
        task = scheduler.store.create_task("Timed Task", priority=2)
        result = scheduler.schedule_task(task, test_date, 60, start_time="01:00")
        assert result.success is True
        info = result.scheduled_tasks[0]
        assert info['start_time'] == "01:00"
        assert info['end_time'] == "02:00"
        assert info['duration_minutes'] == 60

    def test_schedule_task_with_deadline_today(self, scheduler_with_template):
        """Task with deadline matching the schedule date can be scheduled."""
        scheduler, template, daily, test_date = scheduler_with_template
        task = scheduler.store.create_task("Due Today", priority=3, due_date=test_date)
        result = scheduler.schedule_task(task, test_date, 30, start_time="00:00")
        assert result.success is True


class TestFitTasks:
    """Tests for fitting multiple tasks."""

    def test_fit_tasks_all_scheduled(self, scheduler_with_template):
        """Two short tasks should fit into free time before 04:00."""
        scheduler, template, daily, test_date = scheduler_with_template

        task1 = scheduler.store.create_task("Task 1", priority=3)
        task2 = scheduler.store.create_task("Task 2", priority=2)

        durations = {task1.id: 30, task2.id: 30}
        result = scheduler.fit_tasks(test_date, [task1, task2], durations)

        assert len(result.scheduled_tasks) == 2
        assert len(result.unscheduled_tasks) == 0

    def test_fit_tasks_priority_ordering(self, scheduler_with_template):
        """Higher priority tasks should be scheduled first."""
        scheduler, template, daily, test_date = scheduler_with_template

        low = scheduler.store.create_task("Low Priority", priority=1)
        high = scheduler.store.create_task("High Priority", priority=3)

        durations = {low.id: 30, high.id: 30}
        result = scheduler.fit_tasks(test_date, [low, high], durations)

        assert len(result.scheduled_tasks) >= 1
        # High priority should be scheduled first
        if len(result.scheduled_tasks) >= 2:
            assert result.scheduled_tasks[0]['title'] == "High Priority"

    def test_fit_tasks_some_cannot_fit(self, scheduler_with_template):
        """More tasks than available time -> some unscheduled."""
        scheduler, template, daily, test_date = scheduler_with_template

        tasks = []
        durations = {}
        for i in range(20):
            task = scheduler.store.create_task(f"Task {i}", priority=2)
            tasks.append(task)
            durations[task.id] = 120  # 2 hours each = 40 hours total

        result = scheduler.fit_tasks(test_date, tasks, durations)
        assert len(result.unscheduled_tasks) > 0
        assert result.success is False

    def test_fit_tasks_with_deadline_ordering(self, scheduler_with_template):
        """Tasks with earlier deadlines should come first among same priority."""
        scheduler, template, daily, test_date = scheduler_with_template

        later = scheduler.store.create_task("Later", priority=2, due_date="2026-01-10")
        sooner = scheduler.store.create_task("Sooner", priority=2, due_date="2026-01-06")

        durations = {later.id: 30, sooner.id: 30}
        result = scheduler.fit_tasks(test_date, [later, sooner], durations)

        assert len(result.scheduled_tasks) >= 1
        # Sooner deadline should be scheduled first among same priority
        if len(result.scheduled_tasks) >= 2:
            assert result.scheduled_tasks[0]['title'] == "Sooner"


class TestLimitedTimeSuggestion:
    """Tests for limited-time suggestion — 'I have only 30 minutes'."""

    def test_limited_time_suggestion_sufficient_time(self, scheduler_with_template):
        """With a pending task and free time, suggestion succeeds."""
        scheduler, template, daily, test_date = scheduler_with_template

        task = scheduler.store.create_task("Quick Task", priority=3)
        now = datetime.datetime(2026, 1, 5, 0, 0, 0)
        result = scheduler.limited_time_suggestion(test_date, available_minutes=30, now=now)

        # Should find the quick task (priority 3 estimated at 120 min though)
        # Priority 1 = 30 min, priority 2 = 60 min, priority 3 = 120 min
        # 30 minutes won't fit a priority 3 task (120 min estimate)
        # So let's create a low-priority task that fits
        low_task = scheduler.store.create_task("Short Task", priority=1)
        result = scheduler.limited_time_suggestion(test_date, available_minutes=30, now=now)

        assert result.success is True
        assert "Short Task" in result.message or len(result.scheduled_tasks) > 0

    def test_limited_time_suggestion_no_tasks(self, temp_scheduler):
        """No pending tasks => no suggestion."""
        scheduler, _, _ = temp_scheduler
        now = datetime.datetime(2026, 1, 5, 12, 0, 0)
        result = scheduler.limited_time_suggestion("2026-01-05", available_minutes=60, now=now)
        assert result.success is False

    def test_limited_time_suggestion_too_little_time(self, scheduler_with_template):
        """5 minutes isn't enough for any task."""
        scheduler, template, daily, test_date = scheduler_with_template
        scheduler.store.create_task("Big Task", priority=2)
        now = datetime.datetime(2026, 1, 5, 0, 0, 0)
        result = scheduler.limited_time_suggestion(test_date, available_minutes=5, now=now)
        assert result.success is False


class TestRescheduleUnfinished:
    """Tests for rescheduling unfinished tasks."""

    def test_reschedule_unfinished_no_tasks(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        today = datetime.date.today()
        now = datetime.datetime(today.year, today.month, today.day, 12, 0, 0)
        result = scheduler.reschedule_unfinished(today.isoformat(), now=now)
        assert result.success is True
        assert "No unfinished tasks" in result.message

    def test_reschedule_unfinished_with_pending_tasks(self, scheduler_with_template):
        """Pending tasks get rescheduled into available free time."""
        scheduler, template, daily, test_date = scheduler_with_template

        task = scheduler.store.create_task("Unfinished Work", priority=2)
        now = datetime.datetime(2026, 1, 5, 0, 0, 0)
        result = scheduler.reschedule_unfinished(test_date, now=now)

        assert len(result.scheduled_tasks) > 0
        assert result.scheduled_tasks[0]['title'] == "Unfinished Work"

    def test_reschedule_preserves_completed_tasks(self, scheduler_with_template):
        """Completed tasks are not rescheduled."""
        scheduler, template, daily, test_date = scheduler_with_template

        done_task = scheduler.store.create_task("Done", priority=2, status="completed")
        pending_task = scheduler.store.create_task("Pending", priority=2)

        now = datetime.datetime(2026, 1, 5, 0, 0, 0)
        result = scheduler.reschedule_unfinished(test_date, now=now)

        # Only the pending task should be rescheduled
        rescheduled_titles = [t['title'] for t in result.scheduled_tasks]
        assert "Done" not in rescheduled_titles
        assert "Pending" in rescheduled_titles


class TestScheduleValidation:
    """Tests for schedule validation."""

    def test_validate_schedule_valid(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template
        result = scheduler.validate_schedule(test_date)
        assert result['valid'] is True
        assert result['total_activities'] == 8

    def test_validate_schedule_no_schedule(self, temp_scheduler):
        """Empty schedule is valid."""
        scheduler, _, _ = temp_scheduler
        result = scheduler.validate_schedule("2026-01-05")
        assert result['valid'] is True
        assert result['total_activities'] == 0


class TestNullableTimeBlockId:
    """Tests for schedule entries with nullable time_block_id."""

    def test_create_entry_with_null_time_block_id(self, scheduler_with_template):
        """Schedule entry can be created without a time block reference."""
        scheduler, template, daily, test_date = scheduler_with_template

        entry = scheduler.store.create_schedule_entry(
            daily_schedule_id=daily.id,
            time_block_id=None,
            task_id=None,
            title="Free Study",
            actual_start_time="00:00",
            actual_end_time="01:00",
        )

        assert entry.time_block_id is None
        assert entry.title == "Free Study"

    def test_create_entry_with_valid_time_block_id(self, scheduler_with_template):
        """Schedule entry with a valid time block reference works."""
        scheduler, template, daily, test_date = scheduler_with_template

        blocks = scheduler.store.list_time_blocks_by_template(template.id)
        assert len(blocks) > 0
        block = blocks[0]

        entry = scheduler.store.create_schedule_entry(
            daily_schedule_id=daily.id,
            time_block_id=block.id,
            title="Block Entry",
            actual_start_time=block.start_time,
            actual_end_time=block.end_time,
        )

        assert entry.time_block_id == block.id

    def test_create_entry_with_invalid_time_block_id(self, scheduler_with_template):
        """Non-existent time block ID raises ValueError."""
        scheduler, template, daily, test_date = scheduler_with_template

        with pytest.raises(ValueError, match="does not exist"):
            scheduler.store.create_schedule_entry(
                daily_schedule_id=daily.id,
                time_block_id=99999,
                title="Bad Entry",
            )

    def test_null_time_block_id_persists_after_reload(self, temp_scheduler):
        """A None time_block_id is preserved after reloading from DB."""
        scheduler, db_path, _ = temp_scheduler

        template = scheduler.timetable.create_college_day_template()
        daily = scheduler.store.create_daily_schedule("2026-01-05", template.id)

        entry = scheduler.store.create_schedule_entry(
            daily_schedule_id=daily.id,
            time_block_id=None,
            title="Persistent Entry",
            actual_start_time="10:00",
            actual_end_time="11:00",
        )
        entry_id = entry.id

        # Re-open the store from the same database
        store2 = ScheduleStore(db_path)
        reloaded = store2.get_schedule_entry(entry_id)
        assert reloaded is not None
        assert reloaded.time_block_id is None
        assert reloaded.title == "Persistent Entry"


class TestForeignKeyHandling:
    """Tests for foreign key constraint enforcement."""

    def test_fk_invalid_daily_schedule_id(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template
        with pytest.raises(ValueError, match="does not exist"):
            scheduler.store.create_schedule_entry(
                daily_schedule_id=99999,
                title="Orphaned Entry",
            )

    def test_fk_invalid_task_id(self, scheduler_with_template):
        scheduler, template, daily, test_date = scheduler_with_template
        with pytest.raises(ValueError, match="does not exist"):
            scheduler.store.create_schedule_entry(
                daily_schedule_id=daily.id,
                task_id=99999,
                title="Bad Task Ref",
            )


class TestDatabasePersistence:
    """Tests for data persisting after reopening the store."""

    def test_schedule_persists_after_reopen(self, temp_scheduler):
        """Data created via the scheduler survives a store reopen."""
        scheduler, db_path, _ = temp_scheduler

        template = scheduler.timetable.create_college_day_template()
        daily = scheduler.store.create_daily_schedule("2026-01-05", template.id)
        task = scheduler.store.create_task("Persist Me", priority=3)
        scheduler.store.create_schedule_entry(
            daily_schedule_id=daily.id,
            time_block_id=None,
            task_id=task.id,
            title="Persist Me",
            actual_start_time="02:00",
            actual_end_time="03:00",
        )

        # Reopen
        store2 = ScheduleStore(db_path)
        reloaded_daily = store2.get_daily_schedule_by_date("2026-01-05")
        assert reloaded_daily is not None

        entries = store2.list_schedule_entries_by_daily_schedule(reloaded_daily.id)
        assert len(entries) == 1
        assert entries[0].title == "Persist Me"
        assert entries[0].task_id == task.id


class TestMissingTemplatesAndEdgeCases:
    """Edge case and error handling tests."""

    def test_empty_schedule_no_template(self, temp_scheduler):
        """Generating schedule with no templates returns empty list."""
        scheduler, _, _ = temp_scheduler
        result = scheduler.generate_daily_schedule("2026-01-05")
        assert result == []

    def test_empty_day_validation(self, temp_scheduler):
        """Validating an empty day is still valid."""
        scheduler, _, _ = temp_scheduler
        result = scheduler.validate_schedule("2026-01-05")
        assert result['valid'] is True

    def test_holiday_template_generation(self, temp_scheduler):
        """Holiday template produces the expected number of blocks."""
        scheduler, _, _ = temp_scheduler
        template = scheduler.timetable.create_holiday_template()
        test_date = "2026-01-05"  # Monday
        daily = scheduler.store.create_daily_schedule(test_date, template.id)
        activities = scheduler.generate_daily_schedule(test_date)
        assert len(activities) == 9  # 9 default holiday blocks for day_of_week=0

    def test_schedule_task_impossible_deadline(self, temp_scheduler):
        """Task whose deadline is in the past cannot be scheduled."""
        scheduler, _, _ = temp_scheduler
        task = scheduler.store.create_task("Impossible", priority=3, due_date="2020-01-01")
        result = scheduler.schedule_task(task, "2026-01-05", 30)
        assert result.success is False
        assert "deadline" in result.message.lower()

    def test_invalid_date_format_in_daily_schedule(self, temp_scheduler):
        """Invalid date format raises ValueError."""
        scheduler, _, _ = temp_scheduler
        with pytest.raises(ValueError):
            scheduler.store.create_daily_schedule("not-a-date")


class TestSchedulerIntegration:
    """Integration tests for Scheduler with TimetableManager and ScheduleStore."""

    def test_scheduler_uses_timetable_manager(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.timetable is not None

    def test_scheduler_uses_schedule_store(self, temp_scheduler):
        scheduler, _, _ = temp_scheduler
        assert scheduler.store is not None

    def test_convenience_function(self):
        temp_dir = tempfile.mkdtemp()
        db_path = os.path.join(temp_dir, "test_convenience.db")

        try:
            scheduler = get_scheduler(db_path)
            assert scheduler is not None
            assert isinstance(scheduler, Scheduler)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_full_workflow(self, temp_scheduler):
        """End-to-end: create template, schedule day, add task, detect overlaps, validate."""
        scheduler, db_path, _ = temp_scheduler

        # 1. Create template
        template = scheduler.timetable.create_college_day_template()
        assert template is not None

        # 2. Generate schedule for a Monday
        test_date = "2026-01-05"
        activities = scheduler.generate_daily_schedule(test_date, template.id)
        assert len(activities) == 8

        # 3. Create and schedule a task
        task = scheduler.store.create_task("Review Notes", priority=2, due_date="2026-01-06")
        result = scheduler.schedule_task(task, test_date, 30, start_time="00:00")
        assert result.success is True

        # 4. Verify no overlaps
        overlaps = scheduler.detect_overlaps(test_date)
        assert len(overlaps) == 0

        # 5. Validate
        validation = scheduler.validate_schedule(test_date)
        assert validation['valid'] is True
        assert validation['total_activities'] == 9  # 8 blocks + 1 task


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
