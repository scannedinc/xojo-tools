"""The agent server: Xojo 2026r4's local HTTP channel for Agentic Mode.

    GET  <baseURL>            what commands there are
    POST <baseURL>/<Command>  run one, with projectPath in a JSON body

It is a separate channel from IDE Communicator, and the two exclude each
other: the server refuses every command while an IDE Communicator client is
connected. So a command picks one channel and never opens the other.

A command that names a project turns Agentic Mode on for it and writes
instruction files beside its manifest. That is why only a project whose
manifest already says AgenticMode=True is ever sent here.

Measured on 2026r4 (build 68849), macOS:
- ReloadProjectItem takes an item's bare name only, for an item in a folder
  or a module too. Any path is refused with HTTP 400.
- The IDE stops reloading changed files by itself after any whole-project
  reload, and after a project is opened over IDE Communicator, until it is
  relaunched. Nothing here relies on it.
- XojoAgentServer.json appears with the first command, not when the project
  opens.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import socket
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from .constants import *  # noqa: F401,F403
from .escaping import *  # noqa: F401,F403
from .classify import *  # noqa: F401,F403
from .manifest import *  # noqa: F401,F403
from .diagnostics import *  # noqa: F401,F403
from .connection import *  # noqa: F401,F403

AGENT_DEFAULT_URL = "http://localhost:14737/xojo"
AGENT_ADDRESS_FILE = "XojoAgentServer.json"
AGENT_ERRORS_FILE = "XojoCompileErrors.json"
AGENT_STACK_FILE = "XojoStack.json"
AGENT_PROBE_TIMEOUT = 5.0
AGENT_MIN_XOJO_VERSION = 2026.04
# An analysis over IDE Communicator writes the errors file too, before it replies.
AGENT_ANSWER_WAIT = 2.0
AGENT_POLL = 0.2
# How long after a launch to look for a stop in the debugger; 1.2s to over 3s was seen.
AGENT_RUN_SETTLE = 5.0
# The IDE suggests 120s while an IDE Communicator client is connected, but
# is free the moment that client leaves.
AGENT_BUSY_PAUSE = 2.0

_AGENTIC_RE = re.compile(r"^AgenticMode=True\s*$", re.MULTILINE | re.IGNORECASE)
_POSITION_RE = re.compile(r"^(.*?),\s*line\s+\d+\s*$", re.IGNORECASE)


class AgentCommandError(XojoError):
    """The agent server answered, and the answer was no."""

    def __init__(self, command: str, status: int, message: str) -> None:
        super().__init__("%s failed: %s" % (command, message))
        self.status = status
        self.reason = message
        # "Could not reload X" is an item the IDE does not have. "Unable to
        # reload: X" is a file it cannot read, and reloading the project then
        # leaves the item out behind a dialog. Both advise that reload.
        self.unknown_item = (
            command == "ReloadProjectItem" and status == 400
            and message.lower().startswith("could not reload"))


# --------------------------------------------------------------------------
# Which project
# --------------------------------------------------------------------------


def _manifests_in(folder: str) -> List[str]:
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    return [os.path.join(folder, n) for n in names
            if n.lower().endswith(".xojo_project")]


def _ancestors(folder: str) -> List[str]:
    """FOLDER and the folders above it, up to the first another user owns.

    A shared folder such as /tmp must not decide which project is meant.
    """
    out: List[str] = []
    while True:
        try:
            foreign = not IS_WINDOWS and os.stat(folder).st_uid != os.getuid()
        except OSError:
            foreign = True
        if foreign:
            return out
        out.append(folder)
        if os.path.dirname(folder) == folder:
            return out
        folder = os.path.dirname(folder)


def find_project(files: Sequence[str] = (), start: Optional[str] = None) -> Optional[str]:
    """The .xojo_project the files belong to, else the one around START.

    None when nothing answers, or more than one manifest does. Projects can
    share a file, so every one above the file or START is asked.
    """
    around = _ancestors(os.path.abspath(start or os.getcwd()))
    if files:
        full = os.path.abspath(files[0])
        owners: List[str] = []
        for folder in _ancestors(os.path.dirname(full)) + around:
            for path in _manifests_in(folder):
                if any(same_file(path, known) for known in owners):
                    continue
                if same_file(path, full):
                    return path
                try:
                    if item_for_file(path, full, load_manifest(path)):
                        owners.append(path)
                except XojoError:
                    continue        # an unreadable neighbor claims nothing
        return owners[0] if len(owners) == 1 else None
    for folder in around:
        found = _manifests_in(folder)
        if found:
            return found[0] if len(found) == 1 else None
    return None


def project_argument(raw: str) -> str:
    """--project as the manifest's path; a folder means the one inside it."""
    if not raw.strip():
        raise XojoError("--project requires a non-empty path")
    path = os.path.abspath(os.path.expanduser(raw))
    if os.path.isdir(path):
        found = _manifests_in(path)
        if len(found) != 1:
            raise XojoError("%s holds %d .xojo_project files; name one"
                            % (path, len(found)))
        path = found[0]
    if not os.path.isfile(path):
        raise XojoError("%s does not exist" % path)
    return path


def is_agentic(project: Optional[str]) -> bool:
    """Whether the manifest on disk says AgenticMode=True."""
    if not project:
        return False
    try:
        with open(project, "rb") as fh:
            return bool(_AGENTIC_RE.search(
                fh.read().decode("utf-8", "replace").replace("\r", "\n")))
    except OSError:
        return False


# --------------------------------------------------------------------------
# The client
# --------------------------------------------------------------------------


def agent_url(project: Optional[str]) -> str:
    """The agent server's address, on this computer whatever the file says.

    XojoAgentServer.json can arrive with someone else's project, so only its
    port is used, never the host or path in its baseURL.
    """
    if project:
        path = os.path.join(os.path.dirname(project), AGENT_ADDRESS_FILE)
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                port = json.load(fh).get("port")
        except (OSError, ValueError, AttributeError):
            port = None
        if type(port) is int and 1 <= port <= 65535:
            return "http://localhost:%d/xojo" % port
    return AGENT_DEFAULT_URL


class AgentServer:
    def __init__(self, url: str, res: Result, project: Optional[str] = None,
                 ceiling: float = REPLY_CEILING, hint: Any = None) -> None:
        self.url = url
        self.project = project
        self.folder = os.path.dirname(project) if project else None
        self.ceiling = ceiling
        self._res = res
        self._hint = hint or (lambda text: None)
        self._started = time.time()

    def _request(self, method: str, path: str, body: Optional[Dict[str, Any]],
                 timeout: float) -> Tuple[int, Any, Any]:
        parts = urlsplit(self.url)
        conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=timeout)
        try:
            payload = None if body is None else json.dumps(body).encode("utf-8")
            conn.request(method, parts.path + path, payload,
                         {"Content-Type": "application/json"} if payload else {})
            response = conn.getresponse()
            data = response.read(MAX_MESSAGE_BYTES)
            status, headers = response.status, response.headers
        except socket.timeout:
            raise ReplyTimeout("the agent server at %s did not answer within "
                               "%.0fs" % (self.url, timeout))
        except (OSError, http.client.HTTPException) as exc:
            raise TransportUnavailable("no agent server at %s (%s)" % (self.url, exc))
        finally:
            conn.close()
        try:
            reply = json.loads(data.decode("utf-8", "replace"))
        except ValueError:
            raise ProtocolError("the agent server at %s did not answer in JSON"
                                % self.url)
        messages = self._res.raw["messages"]
        now = time.time()
        messages.append({
            "seq": len(messages), "at": _iso_utc(now),
            "elapsed_ms": int((now - self._started) * 1000),
            "channel": "agent", "tag": path.lstrip("/") or None,
            "status": status, "reply": reply})
        return status, headers, reply

    def describe(self, timeout: float = AGENT_PROBE_TIMEOUT) -> Dict[str, Any]:
        status, _, reply = self._request("GET", "", None, timeout)
        if status != 200 or not isinstance(reply, dict) or not isinstance(
                reply.get("commands"), list):
            raise ProtocolError("%s is not a Xojo agent server" % self.url)
        return reply

    def call(self, command: str, ceiling: Optional[float] = None,
             **params: Any) -> Dict[str, Any]:
        """Run one command, waiting while the IDE says it is busy."""
        body = dict(params)
        if self.project:
            # The manifest, not its folder: a folder can hold several.
            body["projectPath"] = self.project
        deadline = time.monotonic() + (self.ceiling if ceiling is None else ceiling)
        told = False
        while True:
            left = deadline - time.monotonic()
            status, headers, reply = self._request(
                "POST", "/" + command, body, max(1.0, left))
            if not isinstance(reply, dict):
                raise ProtocolError("the agent server sent no object for %s" % command)
            if status == 200 and reply.get("ok"):
                return reply
            text = sanitize(str(reply.get("error") or "HTTP %d" % status))
            wait = reply.get("retryAfterSeconds") or headers.get("Retry-After")
            if status != 503 and wait is None:
                raise AgentCommandError(command, status, text)
            try:
                pause = min(AGENT_BUSY_PAUSE, max(0.0, float(wait)))
            except (TypeError, ValueError):
                pause = AGENT_BUSY_PAUSE
            if time.monotonic() + pause >= deadline:
                raise ReplyTimeout("the agent server stayed busy: %s" % text)
            if not told:
                self._hint(text)
                told = True
            time.sleep(pause)


# --------------------------------------------------------------------------
# Choosing the channel
# --------------------------------------------------------------------------


def _ide_endpoint_named(args: argparse.Namespace) -> bool:
    """Whether the caller picked an IDE Communicator endpoint by hand."""
    return bool(getattr(args, "port", None) or getattr(args, "ipc_name", None)
                or os.environ.get("XOJOCTL_PORT") or os.environ.get("XOJO_IPCPATH"))


def agent_channel(args: argparse.Namespace, res: Result,
                  project: Optional[str] = None,
                  needs_project: bool = True) -> Optional[AgentServer]:
    """A checked agent server for this command, or None for IDE Communicator.

    `--channel agent` turns every None into an error that says why.
    """
    channel = getattr(args, "channel", "ide")
    if channel == "ide" or (channel == "auto" and _ide_endpoint_named(args)):
        return None
    forced = channel == "agent"
    if needs_project and not project:
        if forced:
            raise XojoError("the agent server needs one project, and none or "
                            "several match here; pass --project PATH")
        return None
    if needs_project and not is_agentic(project):
        if forced:
            raise XojoError(
                "%s does not say AgenticMode=True, and an agent server command "
                "would turn the mode on and add files beside it.\nTurn on "
                "File > Agentic Mode in the IDE and save the project first." % project)
        return None
    hint = None if getattr(args, "quiet", False) else (
        lambda text: _stderr_note("  %s" % text))
    # The address file can be out of date, so the default port is tried too.
    urls = dict.fromkeys((agent_url(project if is_agentic(project) else None),
                          AGENT_DEFAULT_URL))
    failure: Optional[XojoError] = None
    for url in urls:
        server = AgentServer(url, res, project if needs_project else None,
                             getattr(args, "warm_timeout", REPLY_CEILING), hint)
        try:
            about = server.describe()
            break
        except (TransportUnavailable, ProtocolError, ReplyTimeout) as exc:
            res.raw["messages"].clear()
            failure = failure or exc
    else:
        if forced:
            raise failure
        return None
    version = about.get("XojoVersion")
    res.ide["version"] = sanitize(str(version)) if version else None
    res.connection = {
        "attempted": True, "connected": True, "transport": "agent_server",
        "endpoint": server.url, "ipc_name": None,
        "port": urlsplit(server.url).port, "handshake": "ok", "protocol": None}
    if needs_project:
        res.project = {"identified": True, "path": project, "reason": None}
    res.result["commands"] = about["commands"]
    return server


# --------------------------------------------------------------------------
# The files the server answers with
# --------------------------------------------------------------------------


def discard_file(path: str, strict: bool = True) -> None:
    """An old answer file reads exactly like a new one.

    Not strict once the answer has been read: Windows can hold the file open,
    and the next command deletes it before it asks.
    """
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    except OSError:
        if strict:
            raise


def read_answer(path: str) -> Optional[Dict[str, Any]]:
    """The object in an answer file, or None while it is absent or half written."""
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            value = json.load(fh)
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def wait_answer(path: str, deadline: float) -> Optional[Dict[str, Any]]:
    """The answer file's object once it appears, or None at the deadline."""
    while True:
        answer = read_answer(path)
        if answer is not None or time.monotonic() >= deadline:
            return answer
        time.sleep(AGENT_POLL)


def compile_classification(answer: Dict[str, Any]) -> Classification:
    """XojoCompileErrors.json in the shape a buildError reply has."""
    def entries(key: str) -> List[Dict[str, Any]]:
        out = []
        for raw in answer.get(key) or []:
            if not isinstance(raw, dict):
                continue
            position = str(raw.get("location") or "")
            match = _POSITION_RE.match(position)
            out.append(dict(raw, position=position,
                            location=match.group(1) if match else position,
                            source=raw.get("match") or None))
        return out

    errors, warnings = entries("errors"), entries("warnings")
    verdict = (Verdict.ERRORS if errors or answer.get("errorCount")
               else Verdict.WARNINGS if warnings else Verdict.OK)
    return Classification(verdict, key="buildError", errors=errors,
                          warnings=warnings)


__all__ = [
    "AGENT_ADDRESS_FILE",
    "AGENT_ANSWER_WAIT",
    "AGENT_DEFAULT_URL",
    "AGENT_ERRORS_FILE",
    "AGENT_MIN_XOJO_VERSION",
    "AGENT_POLL",
    "AGENT_RUN_SETTLE",
    "AGENT_STACK_FILE",
    "AgentCommandError",
    "AgentServer",
    "agent_channel",
    "agent_url",
    "compile_classification",
    "discard_file",
    "find_project",
    "is_agentic",
    "project_argument",
    "read_answer",
    "wait_answer",
]
