"""
MEUTON Schedule Storage - Schedule and timetable management using SQLite.
"""
import os
import sqlite3
from datetime import datetime, date, time
from typing import List, Optional, Tuple, Dict, Any
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TimeTableTemplate:
    id: int
    name: str
    description: Optional[str]
    created_at: str
    updated_at: Optional[str]


@dataclass
class TimeBlock:
    id: int
    template_id: int
    day_of_week: int  # 0=Monday, 6=Sunday
    start_time: str  # HH:MM format
    end_time: str    # HH:MM format
    subject: str
    location: Optional[str]
    notes: Optional[str]
    created_at: str
    updated_at: Optional[str]


@dataclass
class Task:
    id: int
    title: str
    description: Optional[str]
    priority: int  # 1=low, 2=medium, 3=high
    status: str    # pending, in_progress, completed, cancelled
    due_date: Optional[str]  # YYYY-MM-DD
    created_at: str
    updated_at: Optional[str]


@dataclass
class DailySchedule:
    id: int
    schedule_date: str  # YYYY-MM-DD
    template_id: Optional[int]
    notes: Optional[str]
    created_at: str
    updated_at: Optional[str]


@dataclass
class ScheduleEntry:
    id: int
    daily_schedule_id: int
    time_block_id: Optional[int]
    task_id: Optional[int]
    title: str
    description: Optional[str]
    actual_start_time: Optional[str]  # HH:MM
    actual_end_time: Optional[str]    # HH:MM
    completed: bool
    created_at: str
    updated_at: Optional[str]


@dataclass
class Reminder:
    id: int
    title: str
    description: Optional[str]
    reminder_time: str  # ISO format datetime
    is_recurring: bool
    recurrence_pattern: Optional[str]  # e.g., "daily", "weekly", "monthly"
    is_active: bool
    created_at: str
    updated_at: Optional[str]


@dataclass
class Setting:
    id: int
    key: str
    value: str
    description: Optional[str]
    updated_at: str


@dataclass
class Document:
    id: int
    title: str
    content: Optional[str]
    created_at: str
    updated_at: Optional[str]


@dataclass
class DocumentPage:
    id: int
    document_id: int
    page_number: int
    content: str
    created_at: str
    updated_at: Optional[str]


class ScheduleStore:
    def __init__(self, db_path: str = "data/meuton_memory.db"):
        self.db_path = db_path
        self._ensure_db_directory()
        self._init_database()

    def _ensure_db_directory(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")  # Enable foreign key constraints
        return conn

    def _init_database(self) -> None:
        with self._get_connection() as conn:
            # Schema version table
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )
            """)

            # Timetable templates
            conn.execute("""
                CREATE TABLE IF NOT EXISTS timetable_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    description TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                )
            """)

            # Time blocks
            conn.execute("""
                CREATE TABLE IF NOT EXISTS time_blocks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    template_id INTEGER NOT NULL,
                    day_of_week INTEGER NOT NULL CHECK(day_of_week BETWEEN 0 AND 6),
                    start_time TEXT NOT NULL CHECK(start_time GLOB '[0-9][0-9]:[0-9][0-9]'),
                    end_time TEXT NOT NULL CHECK(end_time GLOB '[0-9][0-9]:[0-9][0-9]'),
                    subject TEXT NOT NULL,
                    location TEXT,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    FOREIGN KEY (template_id) REFERENCES timetable_templates(id) ON DELETE CASCADE
                )
            """)

            # Tasks
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT,
                    priority INTEGER NOT NULL CHECK(priority BETWEEN 1 AND 3),
                    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'in_progress', 'completed', 'cancelled')),
                    due_date TEXT CHECK(due_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                )
            """)

            # Daily schedules
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_schedules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    schedule_date TEXT NOT NULL UNIQUE CHECK(schedule_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
                    template_id INTEGER,
                    notes TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    FOREIGN KEY (template_id) REFERENCES timetable_templates(id) ON DELETE SET NULL
                )
            """)

            # Schedule entries
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schedule_entries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    daily_schedule_id INTEGER NOT NULL,
                    time_block_id INTEGER,
                    task_id INTEGER,
                    title TEXT NOT NULL,
                    description TEXT,
                    actual_start_time TEXT CHECK(actual_start_time GLOB '[0-9][0-9]:[0-9][0-9]' OR actual_start_time IS NULL),
                    actual_end_time TEXT CHECK(actual_end_time GLOB '[0-9][0-9]:[0-9][0-9]' OR actual_end_time IS NULL),
                    completed BOOLEAN NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    FOREIGN KEY (daily_schedule_id) REFERENCES daily_schedules(id) ON DELETE CASCADE,
                    FOREIGN KEY (time_block_id) REFERENCES time_blocks(id) ON DELETE SET NULL,
                    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE SET NULL
                )
            """)

            # Reminders
            conn.execute("""
                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT,
                    reminder_time TEXT NOT NULL CHECK(reminder_time GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]'),
                    is_recurring BOOLEAN NOT NULL DEFAULT 0,
                    recurrence_pattern TEXT,
                    is_active BOOLEAN NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                )
            """)

            # Settings
            conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    key TEXT NOT NULL UNIQUE,
                    value TEXT NOT NULL,
                    description TEXT,
                    updated_at TEXT NOT NULL
                )
            """)

            # Documents
            conn.execute("""
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                )
            """)

            # Document pages
            conn.execute("""
                CREATE TABLE IF NOT EXISTS document_pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    page_number INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                    UNIQUE(document_id, page_number)
                )
            """)

            # Indexes for performance
            conn.execute("CREATE INDEX IF NOT EXISTS idx_time_blocks_template ON time_blocks(template_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_time_blocks_day_time ON time_blocks(day_of_week, start_time)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_daily_schedules_date ON daily_schedules(schedule_date)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_schedule_entries_daily ON schedule_entries(daily_schedule_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_schedule_entries_time ON schedule_entries(time_block_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reminders_time ON reminders(reminder_time)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reminders_active ON reminders(is_active)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_document_pages_doc ON document_pages(document_id)")

            # Insert initial schema version if not exists
            cursor = conn.execute("SELECT COUNT(*) FROM schema_version")
            if cursor.fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
                    (1, datetime.now().isoformat())
                )

            conn.commit()

    # ========== Timetable Template Methods ==========

    def create_timetable_template(self, name: str, description: Optional[str] = None) -> TimeTableTemplate:
        if not name or not name.strip():
            raise ValueError("Timetable template name cannot be empty")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                "INSERT INTO timetable_templates (name, description, created_at) VALUES (?, ?, ?)",
                (name.strip(), description, now)
            )
            conn.commit()
            template_id = cursor.lastrowid

        return TimeTableTemplate(
            id=template_id,
            name=name.strip(),
            description=description,
            created_at=now,
            updated_at=None
        )

    def get_timetable_template(self, template_id: int) -> Optional[TimeTableTemplate]:
        with self._get_connection() as conn:
            row = conn.execute(
                "SELECT id, name, description, created_at, updated_at FROM timetable_templates WHERE id = ?",
                (template_id,)
            ).fetchone()

        return self._row_to_timetable_template(row) if row else None

    def list_timetable_templates(self) -> List[TimeTableTemplate]:
        with self._get_connection() as conn:
            rows = conn.execute(
                "SELECT id, name, description, created_at, updated_at FROM timetable_templates ORDER BY name"
            ).fetchall()

        return [self._row_to_timetable_template(row) for row in rows]

    def update_timetable_template(self, template_id: int, name: Optional[str] = None,
                                 description: Optional[str] = None) -> bool:
        if name is not None and (not name or not name.strip()):
            raise ValueError("Timetable template name cannot be empty")

        updates = []
        params = []

        if name is not None:
            updates.append("name = ?")
            params.append(name.strip())

        if description is not None:
            updates.append("description = ?")
            params.append(description)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(template_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE timetable_templates SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_timetable_template(self, template_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM timetable_templates WHERE id = ?", (template_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Time Block Methods ==========

    def create_time_block(self, template_id: int, day_of_week: int, start_time: str,
                         end_time: str, subject: str, location: Optional[str] = None,
                         notes: Optional[str] = None) -> TimeBlock:
        if not (0 <= day_of_week <= 6):
            raise ValueError("Day of week must be between 0 (Monday) and 6 (Sunday)")

        if not (len(start_time) == 5 and start_time[2] == ':' and
                start_time[:2].isdigit() and start_time[3:].isdigit()):
            raise ValueError("Start time must be in HH:MM format")

        if not (len(end_time) == 5 and end_time[2] == ':' and
                end_time[:2].isdigit() and end_time[3:].isdigit()):
            raise ValueError("End time must be in HH:MM format")

        start_hour, start_min = map(int, start_time.split(':'))
        end_hour, end_min = map(int, end_time.split(':'))
        if start_hour * 60 + start_min >= end_hour * 60 + end_min:
            raise ValueError("End time must be after start time")

        if not subject or not subject.strip():
            raise ValueError("Subject cannot be empty")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO time_blocks
                   (template_id, day_of_week, start_time, end_time, subject, location, notes, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (template_id, day_of_week, start_time, end_time, subject.strip(), location, notes, now)
            )
            conn.commit()
            block_id = cursor.lastrowid

        return TimeBlock(
            id=block_id,
            template_id=template_id,
            day_of_week=day_of_week,
            start_time=start_time,
            end_time=end_time,
            subject=subject.strip(),
            location=location,
            notes=notes,
            created_at=now,
            updated_at=None
        )

    def get_time_block(self, block_id: int) -> Optional[TimeBlock]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, template_id, day_of_week, start_time, end_time, subject,
                          location, notes, created_at, updated_at
                   FROM time_blocks WHERE id = ?""",
                (block_id,)
            ).fetchone()

        return self._row_to_time_block(row) if row else None

    def list_time_blocks_by_template(self, template_id: int) -> List[TimeBlock]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT id, template_id, day_of_week, start_time, end_time, subject,
                          location, notes, created_at, updated_at
                   FROM time_blocks WHERE template_id = ?
                   ORDER BY day_of_week, start_time""",
                (template_id,)
            ).fetchall()

        return [self._row_to_time_block(row) for row in rows]

    def update_time_block(self, block_id: int, day_of_week: Optional[int] = None,
                         start_time: Optional[str] = None, end_time: Optional[str] = None,
                         subject: Optional[str] = None, location: Optional[str] = None,
                         notes: Optional[str] = None) -> bool:
        if day_of_week is not None and not (0 <= day_of_week <= 6):
            raise ValueError("Day of week must be between 0 (Monday) and 6 (Sunday)")

        if start_time is not None:
            if not (len(start_time) == 5 and start_time[2] == ':' and
                    start_time[:2].isdigit() and start_time[3:].isdigit()):
                raise ValueError("Start time must be in HH:MM format")

        if end_time is not None:
            if not (len(end_time) == 5 and end_time[2] == ':' and
                    end_time[:2].isdigit() and end_time[3:].isdigit()):
                raise ValueError("End time must be in HH:MM format")

        if start_time is not None and end_time is not None:
            start_hour, start_min = map(int, start_time.split(':'))
            end_hour, end_min = map(int, end_time.split(':'))
            if start_hour * 60 + start_min >= end_hour * 60 + end_min:
                raise ValueError("End time must be after start time")

        if subject is not None and (not subject or not subject.strip()):
            raise ValueError("Subject cannot be empty")

        updates = []
        params = []

        if day_of_week is not None:
            updates.append("day_of_week = ?")
            params.append(day_of_week)

        if start_time is not None:
            updates.append("start_time = ?")
            params.append(start_time)

        if end_time is not None:
            updates.append("end_time = ?")
            params.append(end_time)

        if subject is not None:
            updates.append("subject = ?")
            params.append(subject.strip())

        if location is not None:
            updates.append("location = ?")
            params.append(location)

        if notes is not None:
            updates.append("notes = ?")
            params.append(notes)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(block_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE time_blocks SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_time_block(self, block_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM time_blocks WHERE id = ?", (block_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Task Methods ==========

    def create_task(self, title: str, description: Optional[str] = None,
                   priority: int = 2, status: str = "pending",
                   due_date: Optional[str] = None) -> Task:
        if not title or not title.strip():
            raise ValueError("Task title cannot be empty")

        if priority not in [1, 2, 3]:
            raise ValueError("Priority must be 1 (low), 2 (medium), or 3 (high)")

        if status not in ['pending', 'in_progress', 'completed', 'cancelled']:
            raise ValueError("Status must be pending, in_progress, completed, or cancelled")

        if due_date is not None:
            if not (len(due_date) == 10 and due_date[4] == '-' and due_date[7] == '-' and
                    due_date[:4].isdigit() and due_date[5:7].isdigit() and due_date[8:].isdigit()):
                raise ValueError("Due date must be in YYYY-MM-DD format")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO tasks
                   (title, description, priority, status, due_date, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (title.strip(), description, priority, status, due_date, now)
            )
            conn.commit()
            task_id = cursor.lastrowid

        return Task(
            id=task_id,
            title=title.strip(),
            description=description,
            priority=priority,
            status=status,
            due_date=due_date,
            created_at=now,
            updated_at=None
        )

    def get_task(self, task_id: int) -> Optional[Task]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, title, description, priority, status, due_date,
                          created_at, updated_at
                   FROM tasks WHERE id = ?""",
                (task_id,)
            ).fetchone()

        return self._row_to_task(row) if row else None

    def list_tasks(self, status: Optional[str] = None) -> List[Task]:
        with self._get_connection() as conn:
            if status is not None:
                if status not in ['pending', 'in_progress', 'completed', 'cancelled']:
                    raise ValueError("Status must be pending, in_progress, completed, or cancelled")
                rows = conn.execute(
                    """SELECT id, title, description, priority, status, due_date,
                              created_at, updated_at
                       FROM tasks WHERE status = ?
                       ORDER BY created_at DESC""",
                    (status,)
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT id, title, description, priority, status, due_date,
                              created_at, updated_at
                       FROM tasks
                       ORDER BY created_at DESC"""
                ).fetchall()

        return [self._row_to_task(row) for row in rows]

    def update_task(self, task_id: int, title: Optional[str] = None,
                   description: Optional[str] = None, priority: Optional[int] = None,
                   status: Optional[str] = None, due_date: Optional[str] = None) -> bool:
        if title is not None and (not title or not title.strip()):
            raise ValueError("Task title cannot be empty")

        if priority is not None and priority not in [1, 2, 3]:
            raise ValueError("Priority must be 1 (low), 2 (medium), or 3 (high)")

        if status is not None and status not in ['pending', 'in_progress', 'completed', 'cancelled']:
            raise ValueError("Status must be pending, in_progress, completed, or cancelled")

        if due_date is not None:
            if not (len(due_date) == 10 and due_date[4] == '-' and due_date[7] == '-' and
                    due_date[:4].isdigit() and due_date[5:7].isdigit() and due_date[8:].isdigit()):
                raise ValueError("Due date must be in YYYY-MM-DD format")

        updates = []
        params = []

        if title is not None:
            updates.append("title = ?")
            params.append(title.strip())

        if description is not None:
            updates.append("description = ?")
            params.append(description)

        if priority is not None:
            updates.append("priority = ?")
            params.append(priority)

        if status is not None:
            updates.append("status = ?")
            params.append(status)

        if due_date is not None:
            updates.append("due_date = ?")
            params.append(due_date)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(task_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Daily Schedule Methods ==========

    def create_daily_schedule(self, schedule_date: str,
                             template_id: Optional[int] = None,
                             notes: Optional[str] = None) -> DailySchedule:
        if not (len(schedule_date) == 10 and schedule_date[4] == '-' and schedule_date[7] == '-' and
                schedule_date[:4].isdigit() and schedule_date[5:7].isdigit() and schedule_date[8:].isdigit()):
            raise ValueError("Schedule date must be in YYYY-MM-DD format")

        if template_id is not None:
            # Verify template exists
            template = self.get_timetable_template(template_id)
            if template is None:
                raise ValueError(f"Template with ID {template_id} does not exist")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            try:
                cursor = conn.execute(
                    """INSERT INTO daily_schedules
                       (schedule_date, template_id, notes, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (schedule_date, template_id, notes, now)
                )
                conn.commit()
                schedule_id = cursor.lastrowid
            except sqlite3.IntegrityError:
                raise ValueError(f"Schedule for date {schedule_date} already exists")

        return DailySchedule(
            id=schedule_id,
            schedule_date=schedule_date,
            template_id=template_id,
            notes=notes,
            created_at=now,
            updated_at=None
        )

    def get_daily_schedule(self, schedule_id: int) -> Optional[DailySchedule]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, schedule_date, template_id, notes, created_at, updated_at
                   FROM daily_schedules WHERE id = ?""",
                (schedule_id,)
            ).fetchone()

        return self._row_to_daily_schedule(row) if row else None

    def get_daily_schedule_by_date(self, schedule_date: str) -> Optional[DailySchedule]:
        if not (len(schedule_date) == 10 and schedule_date[4] == '-' and schedule_date[7] == '-' and
                schedule_date[:4].isdigit() and schedule_date[5:7].isdigit() and schedule_date[8:].isdigit()):
            raise ValueError("Schedule date must be in YYYY-MM-DD format")

        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, schedule_date, template_id, notes, created_at, updated_at
                   FROM daily_schedules WHERE schedule_date = ?""",
                (schedule_date,)
            ).fetchone()

        return self._row_to_daily_schedule(row) if row else None

    def list_daily_schedules(self, limit: int = 30) -> List[DailySchedule]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT id, schedule_date, template_id, notes, created_at, updated_at
                   FROM daily_schedules
                   ORDER BY schedule_date DESC
                   LIMIT ?""",
                (limit,)
            ).fetchall()

        return [self._row_to_daily_schedule(row) for row in rows]

    def update_daily_schedule(self, schedule_id: int,
                             template_id: Optional[int] = None,
                             notes: Optional[str] = None) -> bool:
        if template_id is not None:
            # Verify template exists
            template = self.get_timetable_template(template_id)
            if template is None:
                raise ValueError(f"Template with ID {template_id} does not exist")

        updates = []
        params = []

        if template_id is not None:
            updates.append("template_id = ?")
            params.append(template_id)

        if notes is not None:
            updates.append("notes = ?")
            params.append(notes)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(schedule_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE daily_schedules SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_daily_schedule(self, schedule_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM daily_schedules WHERE id = ?", (schedule_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Schedule Entry Methods ==========

    def create_schedule_entry(self, daily_schedule_id: int, time_block_id: Optional[int] = None,
                             task_id: Optional[int] = None, title: str = "",
                             description: Optional[str] = None,
                             actual_start_time: Optional[str] = None,
                             actual_end_time: Optional[str] = None,
                             completed: bool = False) -> ScheduleEntry:
        # Validate foreign keys
        daily_schedule = self.get_daily_schedule(daily_schedule_id)
        if daily_schedule is None:
            raise ValueError(f"Daily schedule with ID {daily_schedule_id} does not exist")

        if time_block_id is not None:
            time_block = self.get_time_block(time_block_id)
            if time_block is None:
                raise ValueError(f"Time block with ID {time_block_id} does not exist")

        if task_id is not None:
            task = self.get_task(task_id)
            if task is None:
                raise ValueError(f"Task with ID {task_id} does not exist")

        if not title or not title.strip():
            raise ValueError("Schedule entry title cannot be empty")

        if actual_start_time is not None:
            if not (len(actual_start_time) == 5 and actual_start_time[2] == ':' and
                    actual_start_time[:2].isdigit() and actual_start_time[3:].isdigit()):
                raise ValueError("Actual start time must be in HH:MM format")

        if actual_end_time is not None:
            if not (len(actual_end_time) == 5 and actual_end_time[2] == ':' and
                    actual_end_time[:2].isdigit() and actual_end_time[3:].isdigit()):
                raise ValueError("Actual end time must be in HH:MM format")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO schedule_entries
                   (daily_schedule_id, time_block_id, task_id, title, description,
                    actual_start_time, actual_end_time, completed, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (daily_schedule_id, time_block_id, task_id, title.strip(), description,
                 actual_start_time, actual_end_time, completed, now)
            )
            conn.commit()
            entry_id = cursor.lastrowid

        return ScheduleEntry(
            id=entry_id,
            daily_schedule_id=daily_schedule_id,
            time_block_id=time_block_id,
            task_id=task_id,
            title=title.strip(),
            description=description,
            actual_start_time=actual_start_time,
            actual_end_time=actual_end_time,
            completed=completed,
            created_at=now,
            updated_at=None
        )

    def get_schedule_entry(self, entry_id: int) -> Optional[ScheduleEntry]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, daily_schedule_id, time_block_id, task_id, title, description,
                          actual_start_time, actual_end_time, completed, created_at, updated_at
                   FROM schedule_entries WHERE id = ?""",
                (entry_id,)
            ).fetchone()

        return self._row_to_schedule_entry(row) if row else None

    def list_schedule_entries_by_daily_schedule(self, daily_schedule_id: int) -> List[ScheduleEntry]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT id, daily_schedule_id, time_block_id, task_id, title, description,
                          actual_start_time, actual_end_time, completed, created_at, updated_at
                   FROM schedule_entries WHERE daily_schedule_id = ?
                   ORDER BY id""",
                (daily_schedule_id,)
            ).fetchall()

        return [self._row_to_schedule_entry(row) for row in rows]

    def update_schedule_entry(self, entry_id: int,
                             daily_schedule_id: Optional[int] = None,
                             time_block_id: Optional[int] = None,
                             task_id: Optional[int] = None,
                             title: Optional[str] = None,
                             description: Optional[str] = None,
                             actual_start_time: Optional[str] = None,
                             actual_end_time: Optional[str] = None,
                             completed: Optional[bool] = None) -> bool:
        # Validate foreign keys if provided
        if daily_schedule_id is not None:
            daily_schedule = self.get_daily_schedule(daily_schedule_id)
            if daily_schedule is None:
                raise ValueError(f"Daily schedule with ID {daily_schedule_id} does not exist")

        if time_block_id is not None:
            time_block = self.get_time_block(time_block_id)
            if time_block is None:
                raise ValueError(f"Time block with ID {time_block_id} does not exist")

        if task_id is not None:
            task = self.get_task(task_id)
            if task is None:
                raise ValueError(f"Task with ID {task_id} does not exist")

        if title is not None and (not title or not title.strip()):
            raise ValueError("Schedule entry title cannot be empty")

        if actual_start_time is not None:
            if not (len(actual_start_time) == 5 and actual_start_time[2] == ':' and
                    actual_start_time[:2].isdigit() and actual_start_time[3:].isdigit()):
                raise ValueError("Actual start time must be in HH:MM format")

        if actual_end_time is not None:
            if not (len(actual_end_time) == 5 and actual_end_time[2] == ':' and
                    actual_end_time[:2].isdigit() and actual_end_time[3:].isdigit()):
                raise ValueError("Actual end time must be in HH:MM format")

        updates = []
        params = []

        if daily_schedule_id is not None:
            updates.append("daily_schedule_id = ?")
            params.append(daily_schedule_id)

        if time_block_id is not None:
            updates.append("time_block_id = ?")
            params.append(time_block_id)

        if task_id is not None:
            updates.append("task_id = ?")
            params.append(task_id)

        if title is not None:
            updates.append("title = ?")
            params.append(title.strip())

        if description is not None:
            updates.append("description = ?")
            params.append(description)

        if actual_start_time is not None:
            updates.append("actual_start_time = ?")
            params.append(actual_start_time)

        if actual_end_time is not None:
            updates.append("actual_end_time = ?")
            params.append(actual_end_time)

        if completed is not None:
            updates.append("completed = ?")
            params.append(1 if completed else 0)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(entry_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE schedule_entries SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_schedule_entry(self, entry_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM schedule_entries WHERE id = ?", (entry_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Reminder Methods ==========

    def create_reminder(self, title: str, description: Optional[str] = None,
                       reminder_time: str = "", is_recurring: bool = False,
                       recurrence_pattern: Optional[str] = None,
                       is_active: bool = True) -> Reminder:
        if not title or not title.strip():
            raise ValueError("Reminder title cannot be empty")

        is_valid_iso = False
        if isinstance(reminder_time, str) and len(reminder_time) >= 19:
            prefix = reminder_time[:19]
            if (prefix[4] == '-' and prefix[7] == '-' and
                prefix[10] == 'T' and prefix[13] == ':' and prefix[16] == ':' and
                prefix[:4].isdigit() and prefix[5:7].isdigit() and prefix[8:10].isdigit() and
                prefix[11:13].isdigit() and prefix[14:16].isdigit() and prefix[17:19].isdigit()):
                if len(reminder_time) == 19 or reminder_time[19] in ('.', '+', '-', 'Z'):
                    is_valid_iso = True
        if not is_valid_iso:
            raise ValueError("Reminder time must be in ISO format: YYYY-MM-DDTHH:MM:SS")
        reminder_time = reminder_time[:19]

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO reminders
                   (title, description, reminder_time, is_recurring, recurrence_pattern, is_active, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (title.strip(), description, reminder_time,
                 1 if is_recurring else 0, recurrence_pattern,
                 1 if is_active else 0, now)
            )
            conn.commit()
            reminder_id = cursor.lastrowid

        return Reminder(
            id=reminder_id,
            title=title.strip(),
            description=description,
            reminder_time=reminder_time,
            is_recurring=is_recurring,
            recurrence_pattern=recurrence_pattern,
            is_active=is_active,
            created_at=now,
            updated_at=None
        )

    def get_reminder(self, reminder_id: int) -> Optional[Reminder]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, title, description, reminder_time, is_recurring,
                          recurrence_pattern, is_active, created_at, updated_at
                   FROM reminders WHERE id = ?""",
                (reminder_id,)
            ).fetchone()

        return self._row_to_reminder(row) if row else None

    def list_reminders(self, active_only: bool = False, is_active: Optional[bool] = None) -> List[Reminder]:
        if is_active is not None:
            active_only = is_active
        with self._get_connection() as conn:
            if active_only:
                rows = conn.execute(
                    """SELECT id, title, description, reminder_time, is_recurring,
                              recurrence_pattern, is_active, created_at, updated_at
                       FROM reminders WHERE is_active = 1
                       ORDER BY reminder_time""",
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT id, title, description, reminder_time, is_recurring,
                              recurrence_pattern, is_active, created_at, updated_at
                       FROM reminders
                       ORDER BY reminder_time""",
                ).fetchall()

        return [self._row_to_reminder(row) for row in rows]

    def update_reminder(self, reminder_id: int, title: Optional[str] = None,
                       description: Optional[str] = None, reminder_time: Optional[str] = None,
                       is_recurring: Optional[bool] = None,
                       recurrence_pattern: Optional[str] = None,
                       is_active: Optional[bool] = None) -> bool:
        if title is not None and (not title or not title.strip()):
            raise ValueError("Reminder title cannot be empty")

        if reminder_time is not None:
            is_valid_iso = False
            if isinstance(reminder_time, str) and len(reminder_time) >= 19:
                prefix = reminder_time[:19]
                if (prefix[4] == '-' and prefix[7] == '-' and
                    prefix[10] == 'T' and prefix[13] == ':' and prefix[16] == ':' and
                    prefix[:4].isdigit() and prefix[5:7].isdigit() and prefix[8:10].isdigit() and
                    prefix[11:13].isdigit() and prefix[14:16].isdigit() and prefix[17:19].isdigit()):
                    if len(reminder_time) == 19 or reminder_time[19] in ('.', '+', '-', 'Z'):
                        is_valid_iso = True
            if not is_valid_iso:
                raise ValueError("Reminder time must be in ISO format: YYYY-MM-DDTHH:MM:SS")
            reminder_time = reminder_time[:19]

        updates = []
        params = []

        if title is not None:
            updates.append("title = ?")
            params.append(title.strip())

        if description is not None:
            updates.append("description = ?")
            params.append(description)

        if reminder_time is not None:
            updates.append("reminder_time = ?")
            params.append(reminder_time)

        if is_recurring is not None:
            updates.append("is_recurring = ?")
            params.append(1 if is_recurring else 0)

        if recurrence_pattern is not None:
            updates.append("recurrence_pattern = ?")
            params.append(recurrence_pattern)

        if is_active is not None:
            updates.append("is_active = ?")
            params.append(1 if is_active else 0)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(reminder_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE reminders SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_reminder(self, reminder_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Settings Methods ==========

    def set_setting(self, key: str, value: str, description: Optional[str] = None) -> Setting:
        if not key or not key.strip():
            raise ValueError("Settings key cannot be empty")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            # Try to update first
            cursor = conn.execute(
                "UPDATE settings SET value = ?, description = ?, updated_at = ? WHERE key = ?",
                (value, description, now, key.strip())
            )

            if cursor.rowcount == 0:
                # Insert if not exists
                cursor = conn.execute(
                    """INSERT INTO settings (key, value, description, updated_at)
                       VALUES (?, ?, ?, ?)""",
                    (key.strip(), value, description, now)
                )
                setting_id = cursor.lastrowid
            else:
                # Get the existing ID
                row = conn.execute(
                    "SELECT id FROM settings WHERE key = ?",
                    (key.strip(),)
                ).fetchone()
                setting_id = row[0] if row else None

            conn.commit()

        return Setting(
            id=setting_id,
            key=key.strip(),
            value=value,
            description=description,
            updated_at=now
        )

    def get_setting(self, key: str) -> Optional[Setting]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, key, value, description, updated_at
                   FROM settings WHERE key = ?""",
                (key.strip(),)
            ).fetchone()

        return self._row_to_setting(row) if row else None

    def list_settings(self) -> List[Setting]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT id, key, value, description, updated_at
                   FROM settings
                   ORDER BY key""",
            ).fetchall()

        return [self._row_to_setting(row) for row in rows]

    def delete_setting(self, key: str) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM settings WHERE key = ?", (key.strip(),))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Document Methods ==========

    def create_document(self, title: str, content: Optional[str] = None) -> Document:
        if not title or not title.strip():
            raise ValueError("Document title cannot be empty")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO documents (title, content, created_at)
                   VALUES (?, ?, ?)""",
                (title.strip(), content, now)
            )
            conn.commit()
            document_id = cursor.lastrowid

        return Document(
            id=document_id,
            title=title.strip(),
            content=content,
            created_at=now,
            updated_at=None
        )

    def get_document(self, document_id: int) -> Optional[Document]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, title, content, created_at, updated_at
                   FROM documents WHERE id = ?""",
                (document_id,)
            ).fetchone()

        return self._row_to_document(row) if row else None

    def list_documents(self) -> List[Document]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT id, title, content, created_at, updated_at
                   FROM documents
                   ORDER BY title""",
            ).fetchall()

        return [self._row_to_document(row) for row in rows]

    def update_document(self, document_id: int, title: Optional[str] = None,
                       content: Optional[str] = None) -> bool:
        if title is not None and (not title or not title.strip()):
            raise ValueError("Document title cannot be empty")

        updates = []
        params = []

        if title is not None:
            updates.append("title = ?")
            params.append(title.strip())

        if content is not None:
            updates.append("content = ?")
            params.append(content)

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(document_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE documents SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_document(self, document_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Document Page Methods ==========

    def create_document_page(self, document_id: int, page_number: int,
                            content: str) -> DocumentPage:
        if not content or not content.strip():
            raise ValueError("Document page content cannot be empty")

        # Verify document exists
        document = self.get_document(document_id)
        if document is None:
            raise ValueError(f"Document with ID {document_id} does not exist")

        now = datetime.now().isoformat()
        with self._get_connection() as conn:
            try:
                cursor = conn.execute(
                    """INSERT INTO document_pages
                       (document_id, page_number, content, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (document_id, page_number, content.strip(), now)
                )
                conn.commit()
                page_id = cursor.lastrowid
            except sqlite3.IntegrityError:
                raise ValueError(f"Page {page_number} already exists for document {document_id}")

        return DocumentPage(
            id=page_id,
            document_id=document_id,
            page_number=page_number,
            content=content.strip(),
            created_at=now,
            updated_at=None
        )

    def get_document_page(self, page_id: int) -> Optional[DocumentPage]:
        with self._get_connection() as conn:
            row = conn.execute(
                """SELECT id, document_id, page_number, content, created_at, updated_at
                   FROM document_pages WHERE id = ?""",
                (page_id,)
            ).fetchone()

        return self._row_to_document_page(row) if row else None

    def get_document_pages_by_document(self, document_id: int) -> List[DocumentPage]:
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT id, document_id, page_number, content, created_at, updated_at
                   FROM document_pages
                   WHERE document_id = ?
                   ORDER BY page_number""",
                (document_id,)
            ).fetchall()

        return [self._row_to_document_page(row) for row in rows]

    def update_document_page(self, page_id: int,
                            document_id: Optional[int] = None,
                            page_number: Optional[int] = None,
                            content: Optional[str] = None) -> bool:
        if content is not None and (not content or not content.strip()):
            raise ValueError("Document page content cannot be empty")

        # Verify document exists if provided
        if document_id is not None:
            document = self.get_document(document_id)
            if document is None:
                raise ValueError(f"Document with ID {document_id} does not exist")

        updates = []
        params = []

        if document_id is not None:
            updates.append("document_id = ?")
            params.append(document_id)

        if page_number is not None:
            updates.append("page_number = ?")
            params.append(page_number)

        if content is not None:
            updates.append("content = ?")
            params.append(content.strip())

        if not updates:
            return False

        updates.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(page_id)

        with self._get_connection() as conn:
            cursor = conn.execute(
                f"UPDATE document_pages SET {', '.join(updates)} WHERE id = ?",
                params
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_document_page(self, page_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM document_pages WHERE id = ?", (page_id,))
            conn.commit()
            return cursor.rowcount > 0

    # ========== Utility Methods ==========

    def get_stats(self) -> Dict[str, Any]:
        with self._get_connection() as conn:
            stats = {}

            # Count records in each table
            tables = ['timetable_templates', 'time_blocks', 'tasks', 'daily_schedules',
                     'schedule_entries', 'reminders', 'settings', 'documents', 'document_pages']

            for table in tables:
                count = conn.execute(f"SELECT COUNT(*) as count FROM {table}").fetchone()[0]
                stats[f"{table}_count"] = count

            # Additional stats
            stats["task_status_breakdown"] = dict(
                conn.execute("SELECT status, COUNT(*) as count FROM tasks GROUP BY status").fetchall()
            )

            stats["reminder_active_count"] = conn.execute(
                "SELECT COUNT(*) as count FROM reminders WHERE is_active = 1"
            ).fetchone()[0]

            return stats

    # ========== Row Conversion Methods ==========

    def _row_to_timetable_template(self, row: sqlite3.Row) -> TimeTableTemplate:
        return TimeTableTemplate(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_time_block(self, row: sqlite3.Row) -> TimeBlock:
        return TimeBlock(
            id=row["id"],
            template_id=row["template_id"],
            day_of_week=row["day_of_week"],
            start_time=row["start_time"],
            end_time=row["end_time"],
            subject=row["subject"],
            location=row["location"],
            notes=row["notes"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_task(self, row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            priority=row["priority"],
            status=row["status"],
            due_date=row["due_date"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_daily_schedule(self, row: sqlite3.Row) -> DailySchedule:
        return DailySchedule(
            id=row["id"],
            schedule_date=row["schedule_date"],
            template_id=row["template_id"],
            notes=row["notes"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_schedule_entry(self, row: sqlite3.Row) -> ScheduleEntry:
        return ScheduleEntry(
            id=row["id"],
            daily_schedule_id=row["daily_schedule_id"],
            time_block_id=row["time_block_id"],
            task_id=row["task_id"],
            title=row["title"],
            description=row["description"],
            actual_start_time=row["actual_start_time"],
            actual_end_time=row["actual_end_time"],
            completed=bool(row["completed"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_reminder(self, row: sqlite3.Row) -> Reminder:
        return Reminder(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            reminder_time=row["reminder_time"],
            is_recurring=bool(row["is_recurring"]),
            recurrence_pattern=row["recurrence_pattern"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_setting(self, row: sqlite3.Row) -> Setting:
        return Setting(
            id=row["id"],
            key=row["key"],
            value=row["value"],
            description=row["description"],
            updated_at=row["updated_at"]
        )

    def _row_to_document(self, row: sqlite3.Row) -> Document:
        return Document(
            id=row["id"],
            title=row["title"],
            content=row["content"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )

    def _row_to_document_page(self, row: sqlite3.Row) -> DocumentPage:
        return DocumentPage(
            id=row["id"],
            document_id=row["document_id"],
            page_number=row["page_number"],
            content=row["content"],
            created_at=row["created_at"],
            updated_at=row["updated_at"]
        )


# Convenience function for easy access
def get_schedule_store(db_path: Optional[str] = None) -> ScheduleStore:
    """Get a ScheduleStore instance with optional custom database path."""
    if db_path is None:
        # Try to get from environment, fallback to default
        db_path = os.getenv("MEUTON_DB_PATH", "data/meuton_memory.db")
    return ScheduleStore(db_path)


if __name__ == "__main__":
    # Simple test when run directly
    import tempfile
    import os

    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_schedule.db")

    try:
        store = ScheduleStore(db_path)
        print("ScheduleStore initialized successfully")

        # Test creating a timetable template
        template = store.create_timetable_template("Weekday Schedule", "Monday to Friday schedule")
        print(f"Created template: {template}")

        # Test creating a time block
        time_block = store.create_time_block(
            template.id, 0, "09:00", "17:00", "Work", "Office", "Regular work hours"
        )
        print(f"Created time block: {time_block}")

        # Test creating a task
        task = store.create_task("Complete project", "Finish the MEUTON project", 3, "pending")
        print(f"Created task: {task}")

        # Test creating a daily schedule
        today = date.today().isoformat()
        daily_schedule = store.create_daily_schedule(today, template.id, "Today's schedule")
        print(f"Created daily schedule: {daily_schedule}")

        # Test creating a schedule entry
        schedule_entry = store.create_schedule_entry(
            daily_schedule.id, time_block.id, task.id, "Work on MEUTON",
            "Implement schedule storage layer", "09:00", "12:00", False
        )
        print(f"Created schedule entry: {schedule_entry}")

        # Test getting stats
        stats = store.get_stats()
        print(f"Stats: {stats}")

        print("All tests passed!")

    finally:
        # Clean up
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)