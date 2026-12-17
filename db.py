"""SQLite access: schema, seed data and queries."""

import json
import os
import sqlite3
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

DB_PATH = os.path.join(os.path.dirname(__file__), "barbershop.db")
TZ = ZoneInfo("Asia/Jerusalem")  # same clock as business.py; duplicated to avoid a circular import

SCHEMA = """
CREATE TABLE IF NOT EXISTS appointments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name TEXT NOT NULL,
    slot_date     TEXT NOT NULL,
    slot_time     TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS appointments_slot
    ON appointments (slot_date, slot_time);

CREATE TABLE IF NOT EXISTS activity_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_id        TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    action         TEXT NOT NULL,
    status         TEXT NOT NULL,
    failure_reason TEXT,
    user_message   TEXT NOT NULL,
    agent_reply    TEXT,
    details_json   TEXT
);

CREATE INDEX IF NOT EXISTS activity_log_turn ON activity_log (turn_id);
"""


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the tables if needed, and seed an empty database."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        count = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
    if count == 0:
        seed()


def seed():
    """Book a few slots on the first open day after today, so they are never in the past."""
    import business  # imported here to avoid a circular import at module load
    from datetime import timedelta

    day = business.next_open_day(business.today() + timedelta(days=1)).isoformat()
    for name, time in [("דני כהן", "09:00"), ("יוסי לוי", "09:30"), ("אבי מזרחי", "11:00")]:
        add_appointment(name, day, time)


# --- appointments -----------------------------------------------------------


def booked_times(slot_date):
    """The times already taken on a given date."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT slot_time FROM appointments WHERE slot_date = ?", (slot_date,)
        ).fetchall()
    return {row["slot_time"] for row in rows}


def add_appointment(customer_name, slot_date, slot_time):
    """Insert an appointment. Raises sqlite3.IntegrityError if the slot is taken."""
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO appointments (customer_name, slot_date, slot_time, created_at)"
            " VALUES (?, ?, ?, ?)",
            (customer_name, slot_date, slot_time, datetime.now(TZ).isoformat(timespec="seconds")),
        )
        return cursor.lastrowid


# --- activity log -----------------------------------------------------------


def new_turn_id():
    return str(uuid.uuid4())


def log_action(turn_id, action, status, user_message, failure_reason=None, details=None):
    """Write one activity row. Called right after the tool it describes has run."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO activity_log (turn_id, created_at, action, status, failure_reason,"
            " user_message, agent_reply, details_json) VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
            (
                turn_id,
                datetime.now(TZ).isoformat(timespec="seconds"),
                action,
                status,
                failure_reason,
                user_message,
                json.dumps(details, ensure_ascii=False) if details is not None else None,
            ),
        )


def set_agent_reply(turn_id, reply):
    """Fill in the reply on every row of a turn, once the turn is over."""
    with connect() as conn:
        conn.execute("UPDATE activity_log SET agent_reply = ? WHERE turn_id = ?", (reply, turn_id))


def turn_row_count(turn_id):
    with connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM activity_log WHERE turn_id = ?", (turn_id,)
        ).fetchone()[0]
