# Project
Home assignment: AI chat agent + admin page.
ASSIGNMENT.md is the source of truth.

# Product
A barbershop with one barber.
Exactly two actions: check_availability, book_appointment.

# Stack
Python, FastAPI, SQLite (sqlite3), plain HTML/JS.
LLM via the openai Python library (Chat Completions + tools).
LLM_API_KEY, LLM_BASE_URL, LLM_MODEL come from .env. Default: Gemini
(https://generativelanguage.googleapis.com/v1beta/openai/, Gemini 3.5 Flash Lite).

# Rules
- Build only what ASSIGNMENT.md requires. No auth, deployment, Docker, automated tests or design polish.
- Simplest readable code, easy to explain and to change.
- Business rules live in Python, not in the prompt.
- No secrets in code. .env is never committed.
- UI and agent replies in Hebrew (RTL); code in English.
- One stage at a time. Then stop and say how to verify it.
