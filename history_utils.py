import json
import os
from datetime import datetime

HISTORY_FILE = "chat_history.json"

def load_all_sessions() -> dict:
    if not os.path.exists(HISTORY_FILE):
        return {}
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_session(session_id: str, topic: str, messages: list):
    if not session_id or not messages:
        return
    all_data = load_all_sessions()
    all_data[session_id] = {
        "topic": topic,
        "updated_at": datetime.now().strftime("%d %b %Y, %I:%M %p"),
        "messages": messages
    }
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(all_data, f, indent=2, ensure_ascii=False)

def delete_session(session_id: str):
    all_data = load_all_sessions()
    if session_id in all_data:
        del all_data[session_id]
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(all_data, f, indent=2, ensure_ascii=False)