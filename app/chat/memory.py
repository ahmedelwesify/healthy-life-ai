"""Short, per-user conversation memory.

The chat endpoint is stateless: every request carries one message. That is fine
for "الكشري كام سعرة؟" and useless for "ساعدني", which only means something next
to the turn before it. This keeps the last few turns per user so a follow-up can
be read in context instead of as an empty query.

Deliberately in-process and short-lived: it is conversation, not a record. The
app backend owns the real history, and losing this on a restart costs at most one
unanswered follow-up. The deployment runs a single replica; with several, a
follow-up could land on a process that never saw the earlier turn.
"""

from __future__ import annotations

import time
from collections import deque
from threading import Lock

MAX_TURNS = 6
TTL_SECONDS = 30 * 60
MAX_SESSIONS = 2048

_sessions: dict[str, tuple[float, deque]] = {}
_lock = Lock()


def history(user_id: str) -> list[dict]:
    """The turns still worth remembering, oldest first."""

    now = time.time()
    with _lock:
        entry = _sessions.get(user_id)
        if not entry:
            return []
        touched, turns = entry
        if now - touched > TTL_SECONDS:
            _sessions.pop(user_id, None)
            return []
        return [dict(turn) for turn in turns]


def remember(user_id: str, user_message: str, assistant_reply: str) -> None:
    now = time.time()
    with _lock:
        entry = _sessions.get(user_id)
        if entry and now - entry[0] <= TTL_SECONDS:
            turns = entry[1]
        else:
            turns = deque(maxlen=MAX_TURNS * 2)
        turns.append({"role": "user", "content": user_message})
        turns.append({"role": "assistant", "content": assistant_reply})
        _sessions[user_id] = (now, turns)
        if len(_sessions) > MAX_SESSIONS:
            for key, (touched, _turns) in list(_sessions.items()):
                if now - touched > TTL_SECONDS:
                    _sessions.pop(key, None)


def forget(user_id: str) -> None:
    with _lock:
        _sessions.pop(user_id, None)


def clear() -> None:
    with _lock:
        _sessions.clear()
