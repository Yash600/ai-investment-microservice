import time
from threading import Lock
from src.models.schemas import SessionTurn, Session

# ---------------------------------------------------------------------------
# In-memory session store
# ---------------------------------------------------------------------------
# Simple dict: session_id -> Session object
# Justified in README: assignment scope is a demo; a production system
# would use Redis or Postgres-backed storage.
# ---------------------------------------------------------------------------

_store: dict[str, Session] = {}
_lock = Lock()

SESSION_TTL_SECONDS = 7200  # 2 hours


def get_history(session_id: str) -> list[SessionTurn]:
    """
    Return conversation history for a session.
    Empty list if session does not exist.
    """
    with _lock:
        session = _store.get(session_id)
        if session is None:
            return []
        return session.turns.copy()


def add_turn(session_id: str, role: str, content: str) -> None:
    """
    Append a turn to the session.
    role: "user" or "assistant"
    content: the message text
    Creates the session automatically if it does not exist.
    """
    with _lock:
        if session_id not in _store:
            _store[session_id] = Session(
                turns=[],
                created_at=time.time(),
            )
        _store[session_id].turns.append(SessionTurn(
            role=role,
            content=content,
            timestamp=time.time(),
        ))


def clear_session(session_id: str) -> None:
    """Explicitly clear a session."""
    with _lock:
        _store.pop(session_id, None)


def cleanup_expired() -> None:
    """
    Remove sessions older than SESSION_TTL_SECONDS.
    Called at the start of every request to free memory.
    """
    now = time.time()
    with _lock:
        expired = [
            sid for sid, data in _store.items()
            if now - data.created_at > SESSION_TTL_SECONDS
        ]
        for sid in expired:
            del _store[sid]