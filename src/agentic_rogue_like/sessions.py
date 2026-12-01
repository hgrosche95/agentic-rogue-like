"""In-memory run storage for the web API.

The CLI needed no session concept - one process, one run, state on the
stack. The API serves possibly-concurrent runs over stateless HTTP requests,
so each run's `RunState`, its `random.Random` (must persist between requests
to keep a seed's outcomes reproducible) and any event awaiting a player
choice live here, keyed by run_id. A dict is enough for now: runs are only
ever needed while the process is up, and losing them on restart is fine for
a single-player hobby project.

What a dict alone is not fine for is a long-running container: nobody ever
tells the server a run was abandoned, so without eviction every run ever
started stays in memory. Sessions therefore expire after SESSION_TTL_SECONDS
without a request, and MAX_SESSIONS caps how many live at once - beyond it
the least recently used one makes room. The dict is kept in access order
(OrderedDict + move_to_end), so both checks only ever look at its front.

With SESSION_DIR set, runs also survive a restart of the server: every
answered request writes its session to <SESSION_DIR>/<run_id>.json
(save_session) - run, fight, pending event and the rng's state - and a run
the memory doesn't know is read back from there (get_session). Writes are
atomic (a temporary file, then a rename), so a crash mid-write leaves the
last good copy. A file that can't be read is treated as no run at all, and a
run idle longer than SESSION_TTL_SECONDS is deleted on disk too. The prefetch
is not stored: a loaded run warms a fresh one. Without SESSION_DIR nothing
touches the disk. On Azure Container Apps the directory has to be a mounted
volume - the container's own disk is gone with every restart.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from .combat import CombatState
from .events import GameEvent
from .models import RunState
from .prefetch import Prefetch

# Env-configurable so the same image can be tuned per deployment without a
# rebuild, like FRONTEND_ORIGINS in api.py.
SESSION_TTL_SECONDS = float(os.environ.get("SESSION_TTL_SECONDS", 2 * 60 * 60))
MAX_SESSIONS = int(os.environ.get("MAX_SESSIONS", 500))


logger = logging.getLogger(__name__)

# What create_session hands out (uuid4().hex) - nothing else is ever turned
# into a file name, so a run_id can't reach outside SESSION_DIR.
_RUN_ID = re.compile(r"[0-9a-f]{32}")


def _now() -> float:
    # Indirection so tests can move the clock without sleeping.
    return time.monotonic()


def _wall() -> float:
    # The disk copy's age is wall-clock time: the monotonic clock starts over
    # with every process, and the file outlives it.
    return time.time()


def _session_dir() -> Path | None:
    """Where runs are stored, None to keep them in memory only. Read on every
    call, so a deployment (or a test) can switch it without a reimport."""
    value = os.environ.get("SESSION_DIR", "").strip()
    return Path(value) if value else None


def _session_file(run_id: str) -> Path | None:
    directory = _session_dir()
    if directory is None or not _RUN_ID.fullmatch(run_id):
        return None
    return directory / f"{run_id}.json"


@dataclass
class RunSession:
    run: RunState
    rng: random.Random
    pending_event: GameEvent | None = field(default=None)
    combat: CombatState | None = field(default=None)
    prefetch: Prefetch = field(default_factory=Prefetch)
    last_seen: float = field(default_factory=_now)


_sessions: OrderedDict[str, RunSession] = OrderedDict()
# FastAPI runs the (sync) endpoints in a thread pool, so two requests can
# touch the dict at once.
_lock = threading.Lock()


def _drop(run_id: str) -> None:
    # Queued LLM calls for a run nobody will finish are wasted quota.
    _sessions.pop(run_id).prefetch.cancel_all()


def _evict_expired(now: float) -> None:
    while _sessions:
        oldest_id, oldest = next(iter(_sessions.items()))
        if now - oldest.last_seen < SESSION_TTL_SECONDS:
            return
        _drop(oldest_id)
        # expired is expired: it is not loaded back from disk either
        _delete_file(oldest_id)


def _delete_file(run_id: str) -> None:
    path = _session_file(run_id)
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("could not delete the stored run %s", run_id, exc_info=True)


def _sweep_disk() -> None:
    """Delete stored runs nobody has touched for SESSION_TTL_SECONDS - also
    those of an earlier process, which the memory never knew."""
    directory = _session_dir()
    if directory is None or not directory.is_dir():
        return
    cutoff = _wall() - SESSION_TTL_SECONDS
    for path in directory.glob("*.json"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        except OSError:
            continue


def _encode(session: RunSession) -> str:
    version, internal, gauss = session.rng.getstate()
    return json.dumps(
        {
            "run": session.run.model_dump(mode="json"),
            "combat": None if session.combat is None else session.combat.model_dump(mode="json"),
            "pending_event": None
            if session.pending_event is None
            else session.pending_event.model_dump(mode="json"),
            "rng": [version, list(internal), gauss],
            "saved_at": _wall(),
        }
    )


def _decode(text: str) -> RunSession:
    data = json.loads(text)
    version, internal, gauss = data["rng"]
    rng = random.Random()
    rng.setstate((version, tuple(internal), gauss))
    return RunSession(
        run=RunState.model_validate(data["run"]),
        rng=rng,
        combat=None if data["combat"] is None else CombatState.model_validate(data["combat"]),
        pending_event=None
        if data["pending_event"] is None
        else GameEvent.model_validate(data["pending_event"]),
    )


def save_session(run_id: str, session: RunSession) -> None:
    """Write the session to SESSION_DIR (if set) - atomically, so a reader
    or a crash never sees half a file. A failed write is logged, never
    raised: the run goes on in memory."""
    path = _session_file(run_id)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = _encode(session)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{run_id}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                file.write(text)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    except Exception:  # noqa: BLE001 - storage is a convenience, the run must go on
        logger.warning("could not store run %s", run_id, exc_info=True)


def _load(run_id: str) -> RunSession | None:
    """The run as stored on disk - None if there is none, it is expired or
    it can't be read (a broken file is no run, not a crash)."""
    path = _session_file(run_id)
    if path is None:
        return None
    try:
        text = path.read_text(encoding="utf-8")
        if _wall() - json.loads(text).get("saved_at", 0) > SESSION_TTL_SECONDS:
            path.unlink(missing_ok=True)
            return None
        return _decode(text)
    except FileNotFoundError:
        return None
    except Exception:  # noqa: BLE001 - whatever is wrong with the file, it is no run
        logger.warning("could not read the stored run %s", run_id, exc_info=True)
        return None


def create_session(run: RunState, rng: random.Random) -> str:
    run_id = uuid.uuid4().hex
    with _lock:
        now = _now()
        _evict_expired(now)
        while len(_sessions) >= MAX_SESSIONS:
            _drop(next(iter(_sessions)))
        _sessions[run_id] = RunSession(run=run, rng=rng, last_seen=now)
    _sweep_disk()
    return run_id


def get_session(run_id: str) -> RunSession | None:
    """The run's session, refreshing its expiry - or None if unknown or expired.
    A run the memory doesn't hold is read back from SESSION_DIR (a restart,
    or pushed out by MAX_SESSIONS), with a fresh prefetch warmed for it."""
    with _lock:
        now = _now()
        _evict_expired(now)
        session = _sessions.get(run_id)
        if session is not None:
            session.last_seen = now
            _sessions.move_to_end(run_id)
            return session
        session = _load(run_id)
        if session is None:
            return None
        while len(_sessions) >= MAX_SESSIONS:
            _drop(next(iter(_sessions)))
        session.last_seen = now
        _sessions[run_id] = session
    session.prefetch.warm(session.run)
    return session
