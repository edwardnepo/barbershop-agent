"""The chat agent: system prompt, tool schemas, the tool-calling loop, and logging.

Business rules are never decided here - every status in activity_log comes
straight from the dict that business.py returned.
"""

import json
import logging
import os

from dotenv import load_dotenv
from openai import OpenAI

import business
import db

load_dotenv()

missing_env = [
    name for name in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL") if not os.environ.get(name, "").strip()
]
if missing_env:
    raise SystemExit(
        "Missing in .env: " + ", ".join(missing_env) + ".\n"
        "Copy .env.example to .env and fill in LLM_API_KEY "
        "(a free key: https://aistudio.google.com/apikey)."
    )

client = OpenAI(
    api_key=os.environ["LLM_API_KEY"],
    base_url=os.environ["LLM_BASE_URL"],
    timeout=20,
    max_retries=1,
)
MODEL = os.environ["LLM_MODEL"]

MAX_TOOL_ITERATIONS = 4

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Check which appointment slots are free on a given date, "
            "or whether one specific time is free. Do not call this when the customer has "
            "already given a date, time and name together and wants to book - call "
            "book_appointment directly in that case.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "Date as YYYY-MM-DD."},
                    "time": {
                        "type": "string",
                        "description": "The specific time the customer asked about, as HH:MM. "
                        "Empty string \"\" if the customer did not ask about a specific time, only "
                        "about the day in general.",
                    },
                },
                "required": ["date", "time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": "Book an appointment for a customer at a specific date and time. "
            "Call this directly, without calling check_availability first, as soon as the date, "
            "time and customer name are all known - this tool itself checks availability and "
            "reports back if the slot is taken, closed or in the past.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "Date as YYYY-MM-DD."},
                    "time": {"type": "string", "description": "Time as HH:MM."},
                    "customer_name": {
                        "type": "string",
                        "description": "The exact name the customer themselves typed in the "
                        "conversation. Never a placeholder like 'guest' or 'customer', and never "
                        "invented - if the customer has not given their name yet, do not call "
                        "this tool at all.",
                    },
                },
                "required": ["date", "time", "customer_name"],
            },
        },
    },
]

def _hours_text():
    mon_thu = business.HOURS[0]
    friday = business.HOURS[4]
    return (
        f"ראשון עד חמישי: {mon_thu[0]:02d}:00-{mon_thu[1]:02d}:00\n"
        f"שישי: {friday[0]:02d}:00-{friday[1]:02d}:00\n"
        "שבת: סגור"
    )


def _system_prompt():
    today = business.today()
    weekday = business.WEEKDAY_NAMES_HE[today.weekday()]
    return (
        "אתה פקיד הקבלה של מספרה עם ספר אחד, ואתה עונה ללקוחות בצ'אט.\n\n"
        "סגנון:\n"
        "- עברית תקנית, פשוטה ומנומסת, כמו פקיד קבלה אדיב. בלי סלנג ובלי רשמיות מוגזמת.\n"
        "- משפט או שניים.\n"
        "- כשאפשר, נסח בלי לפנות בלשון זכר או נקבה.\n"
        "- לתאריך מול הלקוח, העתק בדיוק את date_display שמחזיר הכלי (למשל 'יום שישי 18.12'). "
        "לעולם אל תכתוב תאריך בפורמט 2026-12-18.\n"
        "- דוגמאות לסגנון בלבד (את הפרטים לוקחים מהכלים): "
        "'על איזה שם לרשום את התור?' | 'התור נקבע. להתראות.' | "
        "'בשבת המספרה סגורה. אפשר לקבוע ליום אחר?'\n\n"
        f"היום {today.isoformat()}, יום {weekday}.\n"
        "שעות הפעילות (למידע כללי):\n"
        f"{_hours_text()}\n\n"
        "כללים:\n"
        "- בכל בקשה על תאריך או שעה מסוימים, קרא לכלי וענה לפי התוצאה, גם אם זו שבת או תאריך שעבר. "
        "הסיבה לכך שמועד מסוים לא פנוי (סגור, תפוס, או שעבר) נלקחת אך ורק מהשדות reason/open/close/"
        "taken_slots שהכלי מחזיר - אסור לנחש או להניח סיבה בעצמך.\n"
        "- לקביעת תור צריך תאריך, שעה ושם. אם חסר פרט, שאל עליו ואל תקרא ל-book_appointment. אסור לנחש או להמציא.\n"
        "- ברגע שיש את שלושת הפרטים (תאריך, שעה ושם), קרא ל-book_appointment ישירות - בלי לקרוא "
        "קודם ל-check_availability - גם אם נראה לך שהשעה תפוסה או שעברה. הכלי עצמו בודק זמינות.\n"
        "- אם השעה תפוסה, הצע את השעות מ-closest_free_times.\n"
        "- אמור שהתור נקבע רק אם book_appointment החזיר הצלחה.\n"
        "- אל תגלה מי קבע תור. אם שואלים אילו שעות תפוסות, בדוק עם check_availability והצג את השעות הפנויות."
    )


# in-memory conversation history per session; the admin page reads activity_log, not this
_sessions = {}


def _error_text(exc):
    """A short description of an exception for the log, with the API key masked."""
    text = f"{type(exc).__name__}: {exc}"
    return text.replace(os.environ["LLM_API_KEY"], "***")[:500]


def _run_tool(name, args):
    if name == "check_availability":
        return business.check_availability(args.get("date"), args.get("time") or None)
    if name == "book_appointment":
        return business.book_appointment(args.get("date"), args.get("time"), args.get("customer_name"))
    return {"ok": False, "reason": "unknown_tool"}


def _log_tool_result(turn_id, name, args, result, user_message):
    # A specific time was asked about (check_availability's "time" is "" when it wasn't) and it
    # turned out unavailable - that is a failure of the actual request, not just a successful
    # lookup. With "" nothing changes: completed as long as the day itself is valid.
    asked_unavailable_time = (
        name == "check_availability" and args.get("time") and not result.get("available")
    )
    if result.get("ok") and not asked_unavailable_time:
        db.log_action(turn_id, name, "completed", user_message, details={"args": args, "result": result})
    else:
        db.log_action(
            turn_id,
            name,
            "failed",
            user_message,
            failure_reason=result.get("reason"),
            details={"args": args, "result": result},
        )


def handle_message(session_id, user_message):
    """Run one user turn: the tool-calling loop, logging, and the final Hebrew reply."""
    history = _sessions.setdefault(session_id, [{"role": "system", "content": _system_prompt()}])
    history.append({"role": "user", "content": user_message})

    turn_id = db.new_turn_id()
    reply = None

    for _ in range(MAX_TOOL_ITERATIONS):
        try:
            response = client.chat.completions.create(model=MODEL, messages=history, tools=TOOLS)
        except Exception as exc:
            logging.exception("LLM call failed")
            db.log_action(
                turn_id,
                "none",
                "failed",
                user_message,
                failure_reason="system_error",
                details={"error": _error_text(exc)},
            )
            reply = "מצטער, יש כרגע תקלה טכנית. נסה/י שוב בעוד רגע."
            break

        message = response.choices[0].message
        history.append(message.model_dump(exclude_none=True))

        if not message.tool_calls:
            reply = message.content or ""
            break

        for call in message.tool_calls:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            try:
                result = _run_tool(call.function.name, args)
            except Exception as exc:
                logging.exception("tool %s failed", call.function.name)
                result = {"ok": False, "reason": "system_error"}
                db.log_action(
                    turn_id,
                    "none",
                    "failed",
                    user_message,
                    failure_reason="system_error",
                    details={"tool": call.function.name, "args": args, "error": _error_text(exc)},
                )
            else:
                _log_tool_result(turn_id, call.function.name, args, result, user_message)

            history.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )
    else:
        reply = "מצטער, לא הצלחתי להשלים את הבקשה. אפשר לנסח אותה שוב?"

    if db.turn_row_count(turn_id) == 0:
        db.log_action(turn_id, "none", "no_action", user_message)
    db.set_agent_reply(turn_id, reply)

    return reply
