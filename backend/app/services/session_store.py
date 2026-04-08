import uuid
from datetime import datetime, timezone
from typing import Optional

LOG_DIR = "/tmp/spine-sessions"
MAX_SESSIONS = 10


class SessionStore:
    def __init__(self, max_sessions: int = MAX_SESSIONS):
        self._sessions: dict[str, dict] = {}
        self._max_sessions = max_sessions

    def create(self, session_type: str, exec_id: str) -> dict:
        if len(self._sessions) >= self._max_sessions:
            raise RuntimeError(f"Max sessions ({self._max_sessions}) exceeded")
        session_id = str(uuid.uuid4())[:8]
        session = {
            "id": session_id,
            "type": session_type,
            "status": "running",
            "exec_id": exec_id,
            "created_at": datetime.now(timezone.utc),
        }
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> Optional[dict]:
        return self._sessions.get(session_id)

    def list_all(self) -> list[dict]:
        return list(self._sessions.values())

    def delete(self, session_id: str) -> bool:
        return self._sessions.pop(session_id, None) is not None

    def update_status(self, session_id: str, status: str) -> None:
        session = self._sessions.get(session_id)
        if session:
            session["status"] = status

    def get_log_path(self, session_id: str) -> str:
        return f"{LOG_DIR}/{session_id}.log"

    def count(self) -> int:
        return len(self._sessions)
