from __future__ import annotations

import json
import os
from pathlib import Path
from threading import RLock
from uuid import uuid4


_SESSION_LOCK = RLock()
_SESSION_FILE = "runtime-session.json"


def get_or_create_runtime_session_id(data_dir: Path) -> str:
    """Return a stable local session id so a backend restart sees its data."""

    root = Path(data_dir).expanduser().resolve()
    path = root / _SESSION_FILE
    with _SESSION_LOCK:
        if path.is_file():
            try:
                with path.open("r", encoding="utf-8") as stream:
                    value = json.load(stream).get("runtime_session_id")
                if isinstance(value, str) and value.startswith("runtime-"):
                    return value
            except (OSError, TypeError, ValueError, AttributeError):
                pass

        root.mkdir(parents=True, exist_ok=True)
        session_id = f"runtime-{uuid4().hex}"
        temporary = path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump({"runtime_session_id": session_id}, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        return session_id
