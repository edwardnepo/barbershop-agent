"""FastAPI app: the chat endpoint, the activity feed for the admin page, and static files."""

import json
from datetime import date, datetime

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import agent
import db

db.init_db()

app = FastAPI()

ACTION_LABELS = {
    "check_availability": "בדיקת זמינות",
    "book_appointment": "קביעת תור",
    "none": "ללא פעולה",
}

STATUS_LABELS = {
    "completed": "הושלם",
    "failed": "נכשל",
    "no_action": "שיחה",
}

REASON_LABELS = {
    "slot_taken": "השעה תפוסה",
    "closed_day": "יום סגור",
    "past_date": "תאריך שעבר",
    "past_time": "השעה כבר עברה",
    "invalid_date": "תאריך לא תקין",
    "invalid_time": "שעה לא תקינה",
    "missing_name": "שם חסר",
    "system_error": "שגיאת מערכת",
    "unknown_tool": "כלי לא מוכר",
}


class ChatRequest(BaseModel):
    session_id: str
    message: str


@app.post("/api/chat")
def chat(req: ChatRequest):
    reply = agent.handle_message(req.session_id, req.message)
    return {"reply": reply}


def _display_date(date_str):
    try:
        d = date.fromisoformat(date_str)
    except (ValueError, TypeError):
        return date_str or ""
    return d.strftime("%d.%m.%Y")


def _display_datetime(iso_str):
    try:
        dt = datetime.fromisoformat(iso_str)
    except (ValueError, TypeError):
        return iso_str or ""
    return dt.strftime("%d.%m.%Y %H:%M:%S")


def _business_details(details):
    if not details:
        return {"date": "", "time": "", "name": "", "reason": ""}
    args = details.get("args", {})
    result = details.get("result", {})
    reason = result.get("reason", "")
    return {
        "date": _display_date(args.get("date", "")),
        "time": args.get("time", "") or "",
        "name": args.get("customer_name", "") or "",
        "reason": REASON_LABELS.get(reason, reason),
    }


def _format_row(row):
    details = json.loads(row["details_json"]) if row["details_json"] else None
    return {
        "id": row["id"],
        "created_at": _display_datetime(row["created_at"]),
        "action_label": ACTION_LABELS.get(row["action"], row["action"]),
        "status_label": STATUS_LABELS.get(row["status"], row["status"]),
        "status": row["status"],
        "business": _business_details(details),
        "user_message": row["user_message"],
        "agent_reply": row["agent_reply"] or "",
        "result": details.get("result") if details else None,
    }


@app.get("/api/activity")
def activity():
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM activity_log ORDER BY id DESC").fetchall()
        requests_count = conn.execute("SELECT COUNT(DISTINCT turn_id) FROM activity_log").fetchone()[0]
        completed_count = conn.execute(
            "SELECT COUNT(*) FROM activity_log WHERE status = 'completed'"
        ).fetchone()[0]
        failed_count = conn.execute(
            "SELECT COUNT(*) FROM activity_log WHERE status = 'failed'"
        ).fetchone()[0]

    return {
        "metrics": {
            "requests": requests_count,
            "completed": completed_count,
            "failed": failed_count,
        },
        "rows": [_format_row(row) for row in rows],
    }


app.mount("/", StaticFiles(directory="static", html=True), name="static")
