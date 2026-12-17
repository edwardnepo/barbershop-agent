"""FastAPI app: the chat endpoint and static files."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import agent
import db

db.init_db()

app = FastAPI()


class ChatRequest(BaseModel):
    session_id: str
    message: str


@app.post("/api/chat")
def chat(req: ChatRequest):
    reply = agent.handle_message(req.session_id, req.message)
    return {"reply": reply}


app.mount("/", StaticFiles(directory="static", html=True), name="static")
