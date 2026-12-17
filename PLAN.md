# Plan — barbershop agent + admin page

Source of truth: ASSIGNMENT.md. Product: a barbershop with one barber.
Exactly two actions: `check_availability`, `book_appointment`.

## Files

```
db.py              sqlite3 connection, schema, seed, queries
business.py        opening hours, slots, the two actions (all business rules)
agent.py           LLM loop: system prompt, tool schemas, tool dispatch, logging
app.py             FastAPI routes + static mount
static/index.html  chat window (Hebrew, RTL)
static/admin.html  admin page: 3 metrics + activity table
.env.example       LLM_API_KEY= / LLM_BASE_URL= / LLM_MODEL=
requirements.txt
README.md
barbershop.db      gitignored
```

No `models.py` / `schemas.py` — plain dicts are enough at this size.

## DB tables

**appointments**
`id, customer_name, slot_date, slot_time, created_at`
Unique index on `(slot_date, slot_time)` — this is what actually prevents
double-booking; `book_appointment` catches the IntegrityError and returns
`slot_taken`.

No phone number. A booking needs date, time and name only.

**activity_log** — one row per action, the admin page's only source
`id, turn_id, created_at, action, status, failure_reason, user_message,
 agent_reply, details_json`

- `turn_id` — uuid generated once per user message, shared by every row that
  message produces.
- `action` — `check_availability` | `book_appointment` | `none`
- `status` — `completed` | `failed` | `no_action`
- `failure_reason` — the reason returned by the tool (`slot_taken`, `past_time`,
  `closed_day`, `past_date`, `invalid_date`, `invalid_time`, `missing_name`) |
  `system_error` | NULL
- `user_message` / `agent_reply` — the original request and the result, shown
  per row as the assignment requires. Denormalized across a turn's rows on
  purpose, so any row renders standalone without a join.
- `details_json` — tool arguments and tool result (date, time, name, free slots,
  rejection reason).

Conversation history lives in an in-process dict keyed by `session_id`.
Multi-user support is not required, and the admin page reads the log, not the
history.

### When rows are written

Each row is written **right after its tool runs**, not at the end of the turn.
`agent_reply` is filled in at the end of the turn for every row of that
`turn_id`. A completed booking therefore stays `completed` even if the LLM call
after it fails; that failure is its own row (`action='none'`,
`status='failed'`, `failure_reason='system_error'`).

A turn that called no tool — the agent asked for a missing detail, or chatted —
writes one row with `action='none'`, `status='no_action'`.

### Status comes from the tool result, never from the model

`agent.py` maps the Python return value to a status; the model never labels its
own work.

| Tool result | status | failure_reason |
|---|---|---|
| `check_availability` on a valid open date, no specific time asked (`time=""`) | `completed` | — (even with zero free slots) |
| `check_availability` on a valid open date, a specific time asked and it is free | `completed` | — |
| `check_availability` on a valid open date, a specific time asked and it is NOT free | `failed` | the tool's `reason` |
| `check_availability` on a past date or closed day | `failed` | the tool's `reason` |
| `book_appointment` succeeds | `completed` | — |
| `book_appointment` rejected (taken / past time-of-day today / closed / past date / invalid) | `failed` | the tool's `reason` |
| exception anywhere in the turn | `failed` | `system_error` |

This status does not come from the model's wording and does not trust the
model to call the right tool either: `check_availability`'s `time` parameter
is required (empty string `""` means "no specific time asked"), so `agent.py`
can always tell, from the arguments alone, whether a specific time was
requested and failed - even if the model only calls `check_availability` and
never gets to `book_appointment`.

## Tool definitions

```
check_availability(date: "YYYY-MM-DD", time: "HH:MM" | "")
  -> {ok, available, open, close, free_slots: ["09:00", ...], taken_slots,
      date_display, reason?}

book_appointment(date: "YYYY-MM-DD", time: "HH:MM", customer_name: str)
  -> {ok, appointment_id?, date_display?, reason?}
```

A rejected booking carries the same explanatory fields the check produced
(`date_display`, `open`, `close`, `free_slots`), so the model never invents a
date or a reason; `slot_taken` and `past_time` also carry `closest_free_times`.
The only rejection without them is `missing_name`, which never reaches the
check.

Everything is validated in Python, not in the prompt: opening hours, past
dates, slot alignment, already-taken slots. The model only decides when to call
and how to phrase the Hebrew reply.

## Business rules (`business.py`)

```python
HOURS = {6: (9, 18), 0: (9, 18), 1: (9, 18), 2: (9, 18), 3: (9, 18),
         4: (9, 13), 5: None}          # Mon=0 … Sun=6; Fri short, Sat closed
SLOT_MINUTES = 30
```

Today is resolved in `Asia/Jerusalem` (hence `tzdata` in requirements.txt).
On today's date, slots already past are simply filtered out — that is still a
`completed` check. A date entirely in the past, or a closed day, is rejected.

Seed on first init: 3 appointments on the **next open day** — computed from
today's Jerusalem date, skipping Saturday — so `check_availability` has gaps to
report and the "slot is taken" rejection is reproducible on a fresh clone.

## Flow of one user message

1. `POST /api/chat {session_id, message}` → append to history.
2. Loop, max ~4 iterations: `chat.completions.create(messages, tools=TOOLS)`.
3. Tool calls present → append the model's tool-call message to history
   **exactly as received**, run each Python function, write its activity_log
   row, append the tool result message, loop again.
4. No tool calls → that text is the final Hebrew reply.
5. Fill `agent_reply` on every row of this `turn_id`; if no row was written,
   insert the `no_action` row.
6. Return `{reply}`.

Exceptions around the LLM call or inside a tool are caught, logged as
`system_error` with the error text (API key masked) in `details_json`, printed
with their traceback to the server console, and answered with a Hebrew apology.
A 429 from the free Gemini tier arrives this way.

## Metrics behind the admin page

| Metric | Query | Unit |
|---|---|---|
| פניות | `COUNT(DISTINCT turn_id)` | turns |
| פעולות שהושלמו | `COUNT(*) WHERE status='completed'` | actions |
| כשלים | `COUNT(*) WHERE status='failed'` | actions |

A request is one user message. Completed and failed count actions, so the three
do not sum to the total — one message can produce two rows, and a `no_action`
turn counts as a request but as neither of the other two. Noted in the README.

The admin page auto-refreshes every few seconds and escapes all user text
before inserting it into the DOM.

## Requirement → implementation

| ASSIGNMENT.md | Where |
|---|---|
| understands natural language | `agent.py` — system prompt + tool-calling loop |
| two business actions | `business.py` |
| reads and updates a data source | `db.py` + SQLite `appointments` |
| at least one edge case | two: a missing detail → the agent asks (`no_action`); a taken slot or closed day → `rejected` |
| logs every action and its result | an `activity_log` row per action, written in `agent.py` |
| chat surface | `static/index.html` → `POST /api/chat` |
| 3 metrics | `GET /api/activity` |
| activity table with request and result per row | same endpoint; a row click expands `user_message` / `agent_reply` / `details_json` |
| data updates per agent actions | admin page polls every few seconds |
| README, .env.example | `README.md`, `.env.example` |

## Stages

1. `db.py` + `business.py` — the two actions, no LLM. **Done.**
2. `agent.py` + `app.py` — LLM loop, tool dispatch, logging, chat UI. **Done.**
3. Admin page: metrics, activity table, auto-refresh. **Done.**
4. README + .env.example. **Done.**

## Review fixes (after stage 4)

A read of the finished code found one real bug and some loose ends; all are
fixed:

- `book_appointment` used to drop the check's explanatory fields on a
  rejection, so on a closed day the model invented the weekday name
  ("יום שישי 19.12" for a Saturday). It now returns them.
- `sqlite3.IntegrityError` is caught specifically, not every `Exception`.
- `failure_reason` stores the real reason instead of the constant `rejected`.
- Missing `.env` values stop the server with a one-line message instead of a
  `KeyError` traceback; `requirements.txt` is pinned.
- The chat window shows a Hebrew message if a reply ever comes back empty.
