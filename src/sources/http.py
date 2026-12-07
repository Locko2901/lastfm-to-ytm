"""HTTP helpers shared by the sources: sending a request, retrying it, pacing per host, the User-Agent, IPv4-only lookups."""

from __future__ import annotations

import logging
import re
import socket
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any, Protocol, TypeVar

import requests

from .base import SourceUnavailable

log = logging.getLogger(__name__)

_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"
_VERSION_RE = re.compile(r"^\s*version\s*=\s*[\"']([^\"']+)[\"']", re.MULTILINE)
PROJECT_REPO = "Locko2901/scrobble-sync"
PROJECT_URL = f"https://github.com/{PROJECT_REPO}"
CLIENT_NAME = "scrobble-sync"
HTTP_TIMEOUT_SECONDS = 30
MAX_BACKOFF_SECONDS = 60


def read_version() -> str | None:
    """The project version from ``pyproject.toml``, or None when it cannot be read (the update check shows nothing then)."""
    try:
        match = _VERSION_RE.search(_PYPROJECT.read_text(encoding="utf-8"))
    except OSError:
        return None
    return (match.group(1).strip() or None) if match else None


def app_version() -> str:
    """The project version from ``pyproject.toml``, or ``dev`` (what the services are told)."""
    return read_version() or "dev"


def user_agent() -> str:
    """The User-Agent the services ask for: the app, its version and where to find it."""
    return f"{CLIENT_NAME}/{app_version()} ( {PROJECT_URL} )"


class Pacer:
    """Keeps calls to one host apart, and holds them back after the host asked to wait.

    ``wait`` sleeps until ``min_interval`` passed since the previous call and
    until any hold has ended. Thread safe: the dashboard's threads share one
    pacer per host.
    """

    def __init__(self, min_interval: float, *, clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        self.min_interval = min_interval
        self._clock = clock
        self._sleep = sleep
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        """Sleep until the next call may go out, then reserve that slot."""
        with self._lock:
            now = self._clock()
            delay = self._next - now
            if delay > 0:
                self._sleep(delay)
                now = self._clock()
            self._next = max(self._next, now) + self.min_interval

    def hold(self, seconds: float) -> None:
        """Let no call go out for ``seconds`` from now (a 429, or a rate limit window that is used up)."""
        with self._lock:
            self._next = max(self._next, self._clock() + max(0.0, seconds))


_pacers: dict[str, Pacer] = {}
_pacers_lock = threading.Lock()


def pacer_for(host: str, min_interval: float) -> Pacer:
    """The process-wide pacer for ``host`` (created on first use)."""
    with _pacers_lock:
        pacer = _pacers.get(host)
        if pacer is None:
            pacer = _pacers[host] = Pacer(min_interval)
        return pacer


class HttpSender(Protocol):
    """What a request goes through: a ``requests.Session`` (e.g. an IPv4-only one), or the ``requests`` module itself."""

    def get(self, url: str, *, params: Any = ..., data: Any = ..., json: Any = ..., headers: Any = ..., timeout: float = ...) -> requests.Response:
        """Send a GET request."""

    def post(self, url: str, *, params: Any = ..., data: Any = ..., json: Any = ..., headers: Any = ..., timeout: float = ...) -> requests.Response:
        """Send a POST request."""


@dataclass(frozen=True, slots=True)
class JsonResponse:
    """What every source's transport answers: the status, the JSON body (None when it is not JSON) and the headers.

    ``file`` holds a download spooled to a temporary file (a ListenBrainz
    export), else None.
    """

    status: int
    payload: Any
    headers: Mapping[str, str] = field(default_factory=dict)
    file: IO[bytes] | None = None


def json_of(resp: requests.Response) -> Any:
    """The JSON body of a response, or None when it has none."""
    try:
        return resp.json()
    except ValueError:
        return None


def send_json(
    sender: HttpSender,
    method: str,
    url: str,
    *,
    params: Mapping[str, str] | None = None,
    data: Mapping[str, str] | None = None,
    json: Any = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = HTTP_TIMEOUT_SECONDS,
) -> JsonResponse:
    """Send one GET or POST through ``sender`` with the app's User-Agent, and read the JSON it answers.

    Every source's transport is this call with its own result shape on top.
    """
    verb = method.upper()
    if verb not in ("GET", "POST"):
        raise ValueError(f"send_json sends GET or POST, not {method}")
    send = sender.post if verb == "POST" else sender.get
    resp = send(url, params=params, data=data, json=json, headers={"User-Agent": user_agent(), **(headers or {})}, timeout=timeout)
    return JsonResponse(resp.status_code, json_of(resp), dict(resp.headers))


def header_seconds(headers: Any, *names: str) -> float | None:
    """The first of ``names`` in ``headers`` that holds a number of seconds."""
    for name in names:
        raw = headers.get(name) if headers is not None else None
        if raw is None:
            continue
        try:
            return max(0.0, float(str(raw).strip()))
        except ValueError:
            continue
    return None


Answer = TypeVar("Answer")
Result = TypeVar("Result")


@dataclass(frozen=True, slots=True)
class Retry:
    """A try worth repeating: what went wrong, and how long to wait before the next try."""

    problem: str
    wait: float


def doubling(first: float) -> Callable[[int], float]:
    """A backoff that waits ``first`` seconds after the first try and twice as long after each next one."""
    return lambda attempt: first * 2 ** (attempt - 1)


def retry_call(
    send: Callable[[], Answer],
    judge: Callable[[Answer, float], Result | Retry],
    *,
    network_error: Callable[[requests.RequestException, float], Retry],
    backoff: Callable[[int], float],
    pace: Callable[[], None],
    sleep: Callable[[float], None],
    max_retries: int,
    label: str,
    logger: logging.Logger = log,
    say: Callable[[str, float], None] | None = None,
) -> Result:
    """The sources' one retry loop: send until ``judge`` accepts an answer, at most ``max_retries`` times.

    ``pace`` runs before every try (the host's pacer). ``judge`` gets the
    answer and the backoff of this try (``backoff(attempt)``) and returns the
    result, raises for a final error, or returns a ``Retry``; ``network_error``
    does the same for a request that got no answer. Each client keeps its own
    rules in those two (which answers to try again, whether a call may be sent
    twice, how long a rate limit asks to wait). Between tries the loop sleeps
    the ``Retry``'s wait, at most ``MAX_BACKOFF_SECONDS``, and says so: with
    ``say(problem, wait)``, or as a warning on ``logger`` naming ``label``.
    After the last try it raises ``SourceUnavailable`` with the last problem.
    """
    retry = Retry("", 0.0)
    for attempt in range(1, max_retries + 1):
        pace()
        base = backoff(attempt)
        try:
            answer = send()
        except requests.RequestException as e:
            outcome: Result | Retry = network_error(e, base)
        else:
            outcome = judge(answer, base)
        if not isinstance(outcome, Retry):
            return outcome
        retry = outcome
        if attempt < max_retries:
            wait = min(MAX_BACKOFF_SECONDS, retry.wait)
            if say is not None:
                say(retry.problem, wait)
            else:
                logger.warning("%s failed (%s), retrying in %.0fs (%d/%d)", label, retry.problem, wait, attempt, max_retries)
            sleep(wait)
    raise SourceUnavailable(f"{label} failed after {max_retries} attempts: {retry.problem}")


_orig_getaddrinfo = socket.getaddrinfo
_ipv4_enabled = False


def _getaddrinfo_ipv4_only(
    host: Any,
    port: Any,
    family: int = 0,  # noqa: ARG001 (the signature of socket.getaddrinfo)
    type: int = 0,
    proto: int = 0,
    flags: int = 0,
) -> Any:
    return _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)


def enable_ipv4_only() -> None:
    """Force IPv4-only connections for the whole process (the command line jobs)."""
    global _ipv4_enabled
    if not _ipv4_enabled:
        socket.getaddrinfo = _getaddrinfo_ipv4_only
        _ipv4_enabled = True


def disable_ipv4_only() -> None:
    """Restore dual-stack lookups."""
    global _ipv4_enabled
    if _ipv4_enabled:
        socket.getaddrinfo = _orig_getaddrinfo
        _ipv4_enabled = False
