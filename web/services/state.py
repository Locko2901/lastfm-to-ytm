"""Global state for sync and auth processes, and the Server-Sent Events they stream."""

from __future__ import annotations

import atexit
import json
import time
from collections import deque
from collections.abc import Callable, Generator, Iterator
from threading import Lock
from typing import Any

from flask import Response, stream_with_context

MAX_OUTPUT_LINES = 5000
# A comment line after this long without output keeps a reverse proxy from cutting a quiet stream
# (Nginx closes one after 60 s by default): the sync output and the events stream both send one.
KEEPALIVE_SECONDS = 15.0
PING = ": ping\n\n"


def sse(payload: Any, event: str | None = None) -> str:
    """One Server-Sent Events message carrying ``payload`` as JSON, of type ``event`` when given."""
    kind = f"event: {event}\n" if event else ""
    return f"{kind}data: {json.dumps(payload)}\n\n"


def sse_response(gen: Iterator[str]) -> Response:
    """Stream ``gen``'s messages: not cached, not buffered by a reverse proxy, the connection kept open."""
    return Response(
        stream_with_context(gen),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


sync_lock = Lock()

sync_state: dict[str, Any] = {
    "running": False,
    "output": deque(maxlen=MAX_OUTPUT_LINES),
    "started_at": None,
    "finished_at": None,
    "exit_code": None,
    "process": None,
}


def reset_output(state: dict[str, Any], lock: Lock) -> None:
    """Reset output for new process."""
    with lock:
        state["output"] = deque(maxlen=MAX_OUTPUT_LINES)
        state["exit_code"] = None


def stream_state_output(
    state: dict[str, Any],
    lock: Lock,
    running_key: str = "running",
    finished_key: str | None = None,
    *,
    keepalive_seconds: float = KEEPALIVE_SECONDS,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> Generator[str, None, None]:
    """Generate Server-Sent Events from a shared state dict.

    Args:
        state: The state dict containing 'output' (deque) and 'exit_code'.
        lock: The threading lock protecting the state dict.
        running_key: Key in state for 'is still running' flag.
        finished_key: Key in state for 'is finished' flag (used instead of not-running).
        keepalive_seconds: After this long without output, an SSE comment (``PING``) goes out.
        clock: The time in seconds (tests pass a fake one).
        sleep: How the stream waits between looks at the output (tests pass a fake one).
    """
    last_idx = 0
    last_sent = clock()
    while True:
        with lock:
            output_list = list(state["output"])
            done = state.get(finished_key, False) if finished_key else not state[running_key]
            exit_code = state["exit_code"]

        if last_idx < len(output_list):
            for line in output_list[last_idx:]:
                yield sse({"line": line})
            last_idx = len(output_list)
            last_sent = clock()

        if done and last_idx >= len(output_list):
            yield sse({"finished": True, "exit_code": exit_code})
            break

        if clock() - last_sent >= keepalive_seconds:
            yield PING
            last_sent = clock()

        sleep(0.1)


def cleanup_processes() -> None:
    """Clean up child processes."""
    if sync_state.get("process"):
        try:
            sync_state["process"].terminate()
            sync_state["process"].wait(timeout=5)
        except Exception:
            pass


atexit.register(cleanup_processes)
