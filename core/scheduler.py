"""
MEUTON Intelligent Scheduling Engine - Phase 3 Step 3

Deterministic Python logic for generating daily schedules from templates,
fitting tasks into available time, and rescheduling unfinished tasks.

Time Convention:
- All times are local time in 24-hour format (HH:MM)
- Time calculations use minutes since midnight (0-1439)
- Activities spanning midnight are split into two parts
- Current time uses system local time
- Date format: YYYY-MM-DD
"""

import datetime
from typing import List, Optional, Tuple, Dict, Any
from dataclasses import dataclass, field
from core.schedule_store import (
    ScheduleStore, TimeTableTemplate, TimeBlock, Task, DailySchedule,
    ScheduleEntry
)
from core.timetables import TimetableManager


@dataclass
class TimeSlot:
    """Represents a time range in minutes since midnight."""
    start_minutes: int  # 0-1439
    end_minutes: int    # 0-1439
    start_time: str     # HH:MM
    end_time: str       # HH:MM

    @property
    def duration_minutes(self) -> int:
        return self.end_minutes - self.start_minutes


@dataclass
class ScheduledActivity:
    """Represents an activity in the daily schedule."""
    id: int
    title: str
    start_time: str
    end_time: str
    start_minutes: int
    end_minutes: int
    type: str  # 'timetable_block' or 'task'
    subject: Optional[str] = None
    location: Optional[str] = None
    notes: Optional[str] = None
    task_id: Optional[int] = None
    completed: bool = False
    priority: Optional[int] = None
    deadline: Optional[str] = None  # YYYY-MM-DD


@dataclass
class FreeInterval:
    """Represents an available free-time interval."""
    start_time: str
    end_time: str
    start_minutes: int
    end_minutes: int

    @property
    def duration_minutes(self) -> int:
        return self.end_minutes - self.start_minutes


@dataclass
class SchedulingResult:
    """Result of a scheduling operation."""
    success: bool
    message: str
    scheduled_tasks: List[dict] = field(default_factory=list)
    unscheduled_tasks: List[dict] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)


class Scheduler:
    """Intelligent scheduling engine using ScheduleStore and TimetableManager."""

    def __init__(self, db_path: str = "data/meuton_memory.db"):
        self.store = ScheduleStore(db_path)
        self.timetable = TimetableManager(db_path)

    # ---- Time Helpers ----

    @staticmethod
    def time_to_minutes(time_str: str) -> int:
        """Convert HH:MM to minutes since midnight."""
        parts = time_str.split(':')
        return int(parts[0]) * 60 + int(parts[1])

    @staticmethod
    def minutes_to_time(minutes: int) -> str:
        """Convert minutes since midnight to HH:MM."""
        hours = minutes // 60
        mins = minutes % 60
        return f"{hours:02d}:{mins:02d}"

    @staticmethod
    def validate_time_range(start_time: str, end_time: str) -> bool:
        """Validate that end_time is after start_time."""
        start = Scheduler.time_to_minutes(start_time)
        end = Scheduler.time_to_minutes(end_time)
        return end > start

    @staticmethod
    def overlaps(start1: int, end1: int, start2: int, end2: int) -> bool:
        """Check if two time ranges overlap."""
        return start1 < end2 and start2 < end1

    @staticmethod
    def get_day_of_week(date_str: str) -> int:
        """Get day of week (0=Monday, 6=Sunday) for a date string YYYY-MM-DD."""
        d = datetime.date.fromisoformat(date_str)
        return d.weekday()

    # ---- Daily Schedule Generation ----

    def generate_daily_schedule(self, date: str, template_id: Optional[int] = None) -> List[ScheduledActivity]:
        """Generate a daily schedule for the given date from a template."""
        activities = []

        # Get or create daily schedule
        daily = self.store.get_daily_schedule_by_date(date)
        if daily is None:
            if template_id is not None:
                # Verify template exists
                template = self.store.get_timetable_template(template_id)
                if template is None:
                    raise ValueError(f"Template with ID {template_id} does not exist")
                daily = self.store.create_daily_schedule(date, template_id)
            else:
                # Try to find a default template
                templates = self.store.list_timetable_templates()
                if templates:
                    daily = self.store.create_daily_schedule(date, templates[0].id)
                else:
                    return activities  # No template available

        # Get time blocks for the template
        if daily.template_id is not None:
            blocks = self.store.list_time_blocks_by_template(daily.template_id)
            day_of_week = self.get_day_of_week(date)
            day_blocks = [b for b in blocks if b.day_of_week == day_of_week]

            for block in day_blocks:
                activities.append(ScheduledActivity(
                    id=block.id,
                    title=block.subject,
                    start_time=block.start_time,
                    end_time=block.end_time,
                    start_minutes=self.time_to_minutes(block.start_time),
                    end_minutes=self.time_to_minutes(block.end_time),
                    type='timetable_block',
                    subject=block.subject,
                    location=block.location,
                    notes=block.notes,
                ))

        # Get existing schedule entries (tasks already scheduled)
        entries = self.store.list_schedule_entries_by_daily_schedule(daily.id)
        for entry in entries:
            task = self.store.get_task(entry.task_id) if entry.task_id else None
            if entry.actual_start_time and entry.actual_end_time:
                activities.append(ScheduledActivity(
                    id=entry.id,
                    title=entry.title,
                    start_time=entry.actual_start_time,
                    end_time=entry.actual_end_time,
                    start_minutes=self.time_to_minutes(entry.actual_start_time),
                    end_minutes=self.time_to_minutes(entry.actual_end_time),
                    type='task',
                    task_id=entry.task_id,
                    completed=entry.completed,
                    priority=task.priority if task else None,
                    deadline=task.due_date if task else None,
                ))

        # Sort by start time
        activities.sort(key=lambda a: a.start_minutes)
        return activities

    def get_daily_schedule(self, date: str, template_id: Optional[int] = None) -> List[ScheduledActivity]:
        """Alias for generate_daily_schedule."""
        return self.generate_daily_schedule(date, template_id)

    # ---- Current and Next Activity ----

    def get_current_activity(self, date: str, now: Optional[datetime.datetime] = None) -> Optional[ScheduledActivity]:
        """Get the current activity at the given time."""
        if now is None:
            now = datetime.datetime.now()

        current_time = now.strftime('%H:%M')
        current_minutes = self.time_to_minutes(current_time)

        activities = self.generate_daily_schedule(date)

        for activity in activities:
            if activity.start_minutes <= current_minutes < activity.end_minutes:
                return activity

        return None

    def get_next_activity(self, date: str, now: Optional[datetime.datetime] = None) -> Optional[ScheduledActivity]:
        """Get the next activity after the current time."""
        if now is None:
            now = datetime.datetime.now()

        current_time = now.strftime('%H:%M')
        current_minutes = self.time_to_minutes(current_time)

        activities = self.generate_daily_schedule(date)

        for activity in activities:
            if activity.start_minutes > current_minutes:
                return activity

        return None

    # ---- Free-Time Calculations ----

    def calculate_free_time(self, date: str, now: Optional[datetime.datetime] = None) -> List[FreeInterval]:
        """Calculate available free-time intervals between activities."""
        if now is not None:
            now_date = now.strftime('%Y-%m-%d')
            if date == now_date:
                current_minutes = self.time_to_minutes(now.strftime('%H:%M'))
            elif date < now_date:
                current_minutes = 1440
            else:
                current_minutes = 0
        else:
            current_minutes = 0

        activities = self.generate_daily_schedule(date)

        # Filter out completed tasks and sort
        active_activities = [a for a in activities if not a.completed]
        active_activities.sort(key=lambda a: a.start_minutes)

        free_intervals = []
        last_end = current_minutes

        for activity in active_activities:
            if activity.start_minutes > last_end:
                # There's a gap
                free_intervals.append(FreeInterval(
                    start_time=self.minutes_to_time(last_end),
                    end_time=self.minutes_to_time(activity.start_minutes),
                    start_minutes=last_end,
                    end_minutes=activity.start_minutes,
                ))
            last_end = max(last_end, activity.end_minutes)

        # Add free time after last activity until end of day
        if last_end < 1439:  # 23:59
            free_intervals.append(FreeInterval(
                start_time=self.minutes_to_time(last_end),
                end_time="23:59",
                start_minutes=last_end,
                end_minutes=1439,
            ))

        return free_intervals

    # ---- Overlap Detection ----

    def detect_overlaps(self, date: str) -> List[Tuple[ScheduledActivity, ScheduledActivity]]:
        """Detect overlapping activities in the daily schedule."""
        activities = self.generate_daily_schedule(date)
        overlaps = []

        for i in range(len(activities)):
            for j in range(i + 1, len(activities)):
                a1 = activities[i]
                a2 = activities[j]
                if self.overlaps(a1.start_minutes, a1.end_minutes, a2.start_minutes, a2.end_minutes):
                    overlaps.append((a1, a2))

        return overlaps

    # ---- Task Scheduling ----

    def schedule_task(self, task: Task, date: str, duration_minutes: int,
                     start_time: Optional[str] = None,
                     now: Optional[datetime.datetime] = None) -> SchedulingResult:
        """Schedule a task into available time on the given date."""
        if task.status == 'completed':
            return SchedulingResult(success=False, message="Task is already completed")

        if duration_minutes <= 0:
            return SchedulingResult(success=False, message="Duration must be positive")

        # Check deadline
        if task.due_date and task.due_date < date:
            return SchedulingResult(success=False, message="Task deadline has passed")

        activities = self.generate_daily_schedule(date)
        free_intervals = self.calculate_free_time(date, now=now)

        # If a specific start_time is provided
        if start_time is not None:
            start_minutes = self.time_to_minutes(start_time)
            end_minutes = start_minutes + duration_minutes

            # Check if requested slot fits in any free interval
            slot_fits = any(
                start_minutes >= interval.start_minutes and end_minutes <= interval.end_minutes
                for interval in free_intervals
            )

            if slot_fits:
                daily = self.store.get_daily_schedule_by_date(date)
                if daily is None:
                    templates = self.store.list_timetable_templates()
                    if templates:
                        daily = self.store.create_daily_schedule(date, templates[0].id)
                    else:
                        daily = self.store.create_daily_schedule(date)

                entry = self.store.create_schedule_entry(
                    daily_schedule_id=daily.id,
                    time_block_id=None,
                    task_id=task.id,
                    title=task.title,
                    description=task.description,
                    actual_start_time=start_time,
                    actual_end_time=self.minutes_to_time(end_minutes),
                    completed=False,
                )

                return SchedulingResult(
                    success=True,
                    message=f"Task '{task.title}' scheduled from {start_time} to {self.minutes_to_time(end_minutes)}",
                    scheduled_tasks=[{
                        'task_id': task.id,
                        'title': task.title,
                        'start_time': start_time,
                        'end_time': self.minutes_to_time(end_minutes),
                        'duration_minutes': duration_minutes,
                    }]
                )

            return SchedulingResult(
                success=False,
                message=f"Requested slot {start_time} (+{duration_minutes}m) is not free",
            )

        # Auto-find first suitable free interval
        for interval in free_intervals:
            if interval.duration_minutes >= duration_minutes:
                chosen_start_time = interval.start_time
                start_minutes = self.time_to_minutes(chosen_start_time)
                end_minutes = start_minutes + duration_minutes

                daily = self.store.get_daily_schedule_by_date(date)
                if daily is None:
                    templates = self.store.list_timetable_templates()
                    if templates:
                        daily = self.store.create_daily_schedule(date, templates[0].id)
                    else:
                        daily = self.store.create_daily_schedule(date)

                entry = self.store.create_schedule_entry(
                    daily_schedule_id=daily.id,
                    time_block_id=None,
                    task_id=task.id,
                    title=task.title,
                    description=task.description,
                    actual_start_time=chosen_start_time,
                    actual_end_time=self.minutes_to_time(end_minutes),
                    completed=False,
                )

                return SchedulingResult(
                    success=True,
                    message=f"Task '{task.title}' scheduled from {chosen_start_time} to {self.minutes_to_time(end_minutes)}",
                    scheduled_tasks=[{
                        'task_id': task.id,
                        'title': task.title,
                        'start_time': chosen_start_time,
                        'end_time': self.minutes_to_time(end_minutes),
                        'duration_minutes': duration_minutes,
                    }]
                )

        return SchedulingResult(
            success=False,
            message=f"Could not find a free slot of {duration_minutes} minutes for task '{task.title}'",
        )

    def fit_tasks(self, date: str, tasks: List[Task], durations: Dict[int, int],
                  now: Optional[datetime.datetime] = None) -> SchedulingResult:
        """Fit multiple tasks into available time slots."""
        scheduled = []
        unscheduled = []
        conflicts = []

        # Sort tasks by priority (high to low) and deadline
        sorted_tasks = sorted(tasks, key=lambda t: (-t.priority, t.due_date or '9999-99-99'))

        for task in sorted_tasks:
            duration = durations.get(task.id, 60)  # Default 60 minutes
            result = self.schedule_task(task, date, duration, now=now)

            if result.success:
                scheduled.extend(result.scheduled_tasks)
            else:
                unscheduled.append({
                    'task_id': task.id,
                    'title': task.title,
                    'reason': result.message,
                })

        return SchedulingResult(
            success=len(unscheduled) == 0,
            message=f"Scheduled {len(scheduled)} tasks, {len(unscheduled)} could not be scheduled",
            scheduled_tasks=scheduled,
            unscheduled_tasks=unscheduled,
            conflicts=conflicts,
        )

    # ---- Limited-Time Suggestion ----

    def limited_time_suggestion(self, date: str, available_minutes: int,
                               now: Optional[datetime.datetime] = None) -> SchedulingResult:
        """Suggest what to do in limited time."""
        if now is None:
            now = datetime.datetime.now()

        current_time = now.strftime('%H:%M')
        current_minutes = self.time_to_minutes(current_time)

        free_intervals = self.calculate_free_time(date, now)

        # Find tasks that could fit
        pending_tasks = self.store.list_tasks('pending')
        pending_tasks = [t for t in pending_tasks if t.status != 'completed']

        suitable_tasks = []
        for task in pending_tasks:
            # Simple heuristic: tasks with higher priority and earlier deadlines first
            suitable_tasks.append(task)

        suitable_tasks.sort(key=lambda t: (-t.priority, t.due_date or '9999-99-99'))

        # Find a task that fits
        for task in suitable_tasks:
            # Estimate duration based on task priority
            estimated_duration = 30 if task.priority == 1 else 60 if task.priority == 2 else 120

            if estimated_duration <= available_minutes:
                # Find a free slot
                for interval in free_intervals:
                    if interval.duration_minutes >= estimated_duration:
                        return SchedulingResult(
                            success=True,
                            message=f"Suggested: '{task.title}' for {estimated_duration} minutes",
                            scheduled_tasks=[{
                                'task_id': task.id,
                                'title': task.title,
                                'start_time': interval.start_time,
                                'end_time': self.minutes_to_time(self.time_to_minutes(interval.start_time) + estimated_duration),
                                'duration_minutes': estimated_duration,
                            }]
                        )

        return SchedulingResult(
            success=False,
            message=f"No suitable task found that fits in {available_minutes} minutes",
        )

    # ---- Reschedule Unfinished Tasks ----

    def reschedule_unfinished(self, date: str, now: Optional[datetime.datetime] = None) -> SchedulingResult:
        """Reschedule unfinished tasks into future free-time slots."""
        if now is None:
            now = datetime.datetime.now()

        # Get all pending and in-progress tasks
        all_tasks = self.store.list_tasks()
        unfinished = [t for t in all_tasks if t.status in ('pending', 'in_progress')]

        if not unfinished:
            return SchedulingResult(success=True, message="No unfinished tasks to reschedule")

        # Get today's schedule
        today_activities = self.generate_daily_schedule(date)
        free_intervals = self.calculate_free_time(date, now)

        rescheduled = []
        still_unscheduled = []

        for task in unfinished:
            # Estimate remaining duration
            estimated_duration = 60  # Default

            # Try to fit in today's free time
            scheduled = False
            for interval in free_intervals:
                if interval.duration_minutes >= estimated_duration:
                    # Schedule it
                    daily = self.store.get_daily_schedule_by_date(date)
                    if daily is None:
                        templates = self.store.list_timetable_templates()
                        if templates:
                            daily = self.store.create_daily_schedule(date, templates[0].id)
                        else:
                            daily = self.store.create_daily_schedule(date)

                    entry = self.store.create_schedule_entry(
                        daily_schedule_id=daily.id,
                        time_block_id=None,
                        task_id=task.id,
                        title=task.title,
                        description=task.description,
                        actual_start_time=interval.start_time,
                        actual_end_time=self.minutes_to_time(self.time_to_minutes(interval.start_time) + estimated_duration),
                        completed=False,
                    )

                    rescheduled.append({
                        'task_id': task.id,
                        'title': task.title,
                        'start_time': interval.start_time,
                        'end_time': self.minutes_to_time(self.time_to_minutes(interval.start_time) + estimated_duration),
                    })
                    scheduled = True
                    break

            if not scheduled:
                still_unscheduled.append({
                    'task_id': task.id,
                    'title': task.title,
                    'reason': 'No available time slot today',
                })

        return SchedulingResult(
            success=len(still_unscheduled) == 0,
            message=f"Rescheduled {len(rescheduled)} tasks, {len(still_unscheduled)} could not be rescheduled today",
            scheduled_tasks=rescheduled,
            unscheduled_tasks=still_unscheduled,
        )

    # ---- Validation ----

    def validate_schedule(self, date: str) -> Dict[str, Any]:
        """Validate the schedule for a given date."""
        activities = self.generate_daily_schedule(date)
        overlaps = self.detect_overlaps(date)

        invalid_ranges = []
        for activity in activities:
            if activity.start_minutes >= activity.end_minutes:
                invalid_ranges.append(activity)

        return {
            'valid': len(overlaps) == 0 and len(invalid_ranges) == 0,
            'overlaps': [(a1.title, a2.title) for a1, a2 in overlaps],
            'invalid_ranges': [a.title for a in invalid_ranges],
            'total_activities': len(activities),
        }


# Convenience function
def get_scheduler(db_path: Optional[str] = None) -> Scheduler:
    """Get a Scheduler instance with optional custom database path."""
    if db_path is None:
        return Scheduler()
    return Scheduler(db_path)