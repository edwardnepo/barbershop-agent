"""All business rules for the single-barber shop: hours, slots, the two actions."""

import sqlite3
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import db

TZ = ZoneInfo("Asia/Jerusalem")

# Mon=0 .. Sun=6. Each value is (open_hour, close_hour); None means closed.
HOURS = {
    0: (9, 18),  # Monday
    1: (9, 18),
    2: (9, 18),
    3: (9, 18),
    4: (9, 13),  # Friday, short day
    5: None,  # Saturday, closed
    6: (9, 18),  # Sunday
}
SLOT_MINUTES = 30

# Indexed like HOURS: Mon=0 .. Sun=6.
WEEKDAY_NAMES_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def display_date(day):
    """A ready-to-show date string, e.g. 'יום ראשון 20.12' - the model should copy this verbatim."""
    return f"יום {WEEKDAY_NAMES_HE[day.weekday()]} {day.day:02d}.{day.month:02d}"


def today():
    return datetime.now(TZ).date()


def now_time():
    return datetime.now(TZ).time()


def next_open_day(start=None):
    """The next date (starting today) that the shop is open."""
    d = start or today()
    while HOURS[d.weekday()] is None:
        d += timedelta(days=1)
    return d


def _parse_date(date_str):
    try:
        return date.fromisoformat(date_str)
    except (ValueError, TypeError):
        return None


def _parse_time(time_str):
    try:
        return datetime.strptime(time_str, "%H:%M").time()
    except (ValueError, TypeError):
        return None


def _day_slots(day):
    """All slot start times ('HH:MM') for a date that is open, in order."""
    hours = HOURS[day.weekday()]
    if hours is None:
        return []
    open_h, close_h = hours
    slots = []
    t = datetime(day.year, day.month, day.day, open_h, 0)
    end = datetime(day.year, day.month, day.day, close_h, 0)
    while t < end:
        slots.append(t.strftime("%H:%M"))
        t += timedelta(minutes=SLOT_MINUTES)
    return slots


def check_availability(date_str, time_str=None):
    """
    Returns {ok, available, open, close, free_slots, taken_slots, date_display, reason}.
    ok=False means the request itself is invalid (bad date, past date, closed day) -> rejected.
    ok=True with available=False just means the specific time/day has no free slot - open/close/
    free_slots/taken_slots are always included so the model never has to guess why.
    """
    day = _parse_date(date_str)
    if day is None:
        return {"ok": False, "available": False, "reason": "invalid_date"}
    if day < today():
        return {"ok": False, "available": False, "reason": "past_date", "date_display": display_date(day)}

    hours = HOURS[day.weekday()]
    if hours is None:
        return {"ok": False, "available": False, "reason": "closed_day", "date_display": display_date(day)}

    slots = _day_slots(day)
    taken = db.booked_times(date_str)
    if day == today():
        now = now_time()
        expired = {s for s in slots if datetime.strptime(s, "%H:%M").time() <= now}
    else:
        expired = set()
    free = [s for s in slots if s not in taken and s not in expired]

    base = {
        "open": f"{hours[0]:02d}:00",
        "close": f"{hours[1]:02d}:00",
        "free_slots": free,
        "taken_slots": [s for s in slots if s in taken],
        "date_display": display_date(day),
    }

    if time_str is not None:
        t = _parse_time(time_str)
        if t is None or time_str not in slots:
            return {"ok": True, "available": False, "reason": "invalid_time", **base}
        if time_str in expired:
            return {"ok": True, "available": False, "reason": "past_time", **base}
        if time_str in taken:
            return {"ok": True, "available": False, "reason": "slot_taken", **base}
        return {"ok": True, "available": True, **base}

    return {"ok": True, "available": len(free) > 0, **base}


def _closest_free_times(date_str, time_str, limit=3):
    """The `limit` free slots closest to the requested time, same day first,
    then the following open days if the day doesn't have enough."""
    day = _parse_date(date_str)
    target = _parse_time(time_str)

    def distance(slot_time):
        t = _parse_time(slot_time)
        return abs((datetime.combine(day, t) - datetime.combine(day, target)).total_seconds())

    same_day = sorted(check_availability(date_str).get("free_slots", []), key=distance)
    found = [{"date": date_str, "date_display": display_date(day), "time": s} for s in same_day]

    d = day
    while len(found) < limit:
        d = next_open_day(d + timedelta(days=1))
        if d > day + timedelta(days=14):
            break
        found += [
            {"date": d.isoformat(), "date_display": display_date(d), "time": s}
            for s in check_availability(d.isoformat()).get("free_slots", [])
        ]

    return found[:limit]


def _rejection(check, date_str, time_str, reason=None):
    """A rejected booking, carrying every field check_availability already worked out
    (date_display, open, close, free_slots) so the model never has to guess why."""
    rejection = {key: value for key, value in check.items() if key != "available"}
    rejection["ok"] = False
    if reason is not None:
        rejection["reason"] = reason
    if rejection["reason"] in ("slot_taken", "past_time"):
        rejection["closest_free_times"] = _closest_free_times(date_str, time_str)
    return rejection


def book_appointment(date_str, time_str, customer_name):
    """Returns {ok, appointment_id, reason, closest_free_times} plus, on a rejection,
    the same explanatory fields check_availability returns."""
    if not customer_name or not customer_name.strip():
        return {"ok": False, "reason": "missing_name"}

    check = check_availability(date_str, time_str)
    if not check["ok"] or not check["available"]:
        return _rejection(check, date_str, time_str)

    try:
        appointment_id = db.add_appointment(customer_name.strip(), date_str, time_str)
    except sqlite3.IntegrityError:
        # Someone took the slot between the check and the insert.
        return _rejection(check_availability(date_str, time_str), date_str, time_str, "slot_taken")

    return {"ok": True, "appointment_id": appointment_id, "date_display": check["date_display"]}
