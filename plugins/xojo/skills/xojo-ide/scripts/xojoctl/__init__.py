"""xojoctl -- drive a running Xojo IDE over IDE Communicator or its agent server.

See the skill's README.md for usage; the protocol record lives in
protocol_notes.py.
"""

from __future__ import annotations

from .constants import *  # noqa: F401,F403
from .escaping import *  # noqa: F401,F403
from .framing import *  # noqa: F401,F403
from .journal import *  # noqa: F401,F403
from .transport import *  # noqa: F401,F403
from .discovery import *  # noqa: F401,F403
from .classify import *  # noqa: F401,F403
from .client import *  # noqa: F401,F403
from .scripts import *  # noqa: F401,F403
from .manifest import *  # noqa: F401,F403
from .targets import *  # noqa: F401,F403
from .settings import *  # noqa: F401,F403
from .analysiswarnings import *  # noqa: F401,F403
from .diagnostics import *  # noqa: F401,F403
from .render import *  # noqa: F401,F403
from .connection import *  # noqa: F401,F403
from .agentserver import *  # noqa: F401,F403
from .commands import *  # noqa: F401,F403
from .cli import *  # noqa: F401,F403

from . import (  # noqa: F401  -- module handles for targeted patching
    constants, escaping, framing, journal, transport, discovery, classify, client, scripts, manifest, targets, settings, analysiswarnings, diagnostics, render, connection, agentserver, commands, cli,
)

_MODULES = (constants, escaping, framing, journal, transport, discovery, classify, client, scripts, manifest, targets, settings, analysiswarnings, diagnostics, render, connection, agentserver, commands, cli)
