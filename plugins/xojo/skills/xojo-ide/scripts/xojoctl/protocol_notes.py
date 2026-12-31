PROTOCOL_NOTES = r'''
xojoctl -- drive a running Xojo IDE over its IDE Communicator socket.

Triggers Analyze and Build in a running Xojo IDE and returns structured errors
and warnings, as human-readable text or as JSON for other tools.

    xojoctl status
    xojoctl analyze
    xojoctl analyze --json | jq '.diagnostics[]'
    xojoctl build --target darwin-arm64

The Xojo IDE must already be RUNNING: it creates the socket, and this only dials
it. There is no way to start the IDE through this protocol.

================================================================================
PROTOCOL NOTES
================================================================================

Framing     UTF-8 JSON terminated by a single NUL byte. No length prefix. One
            recv() may carry several messages, or part of one.

Handshake   Send {"protocol":2}<NUL> on connect. NO acknowledgement is sent --
            never wait for one.

Request     {"script": "...", "tag": "..."}<NUL>
Reply       {"tag": "...", "response": <string | object>}
            Errors nest INSIDE "response": buildError / scriptError / openErrors.

THE FINDINGS THAT SHAPE THIS CLIENT
-----------------------------------

1.  THE IDE REPLIES ONLY WHEN A SCRIPT PRINTS.
    A script with no output gets no reply at all and the read blocks to the
    ceiling -- but the script still ran.

2.  A CLEAN ANALYZE RETURNS NOTHING.
    `DoCommand("CheckProjectErrors")` on a project with zero errors and zero
    warnings emits NOTHING -- not {}, not an empty buildError. Silence.
    Therefore the analyze script MUST end with a Print sentinel, or every clean
    project hangs for the full 900s ceiling.

3.  A TRAILING PRINT DOES NOT CLOBBER DIAGNOSTICS.
    Tested both ways: with diagnostics present, `CheckProjectErrors` + a
    trailing Print still returns the buildError object: the diagnostics win
    over the Print value. Combined with (2) this makes the sentinel strictly
    correct:
        dirty project -> {"response": {"buildError": {...}}}
        clean project -> {"response": "<sentinel>"}

4.  THE SOCKET CHURNS. The IDE unlinks and recreates /tmp/XojoIDE after a
    client disconnects. Two connects in quick succession will hit ENOENT or
    ECONNREFUSED on the second. Connecting therefore RETRIES with backoff --
    this is normal operation, not an error.

5.  THE IDE SENDS UNSOLICITED MESSAGES, REUSING A TAG IT WAS PREVIOUSLY SENT.
    Reproduced: connect, send one request (tag "X-1"), then click
    Project > Analyze Project in the IDE by hand. 5.9s later an unrequested
    message arrives carrying the FULL buildError -- tagged "X-1", the tag of
    the already-completed request. Xojo staff have acknowledged this as a bug.

    Consequence: tags are never reused by this client, but that is NOT complete
    protection. The observed message reused the LAST TAG SENT, so if analysis
    is triggered in the IDE while an exchange is genuinely in flight, its
    payload can be mistaken for that exchange's reply. Benign for `analyze`
    (the payload is the analysis result, which is what was wanted); for `build`
    it could report analysis diagnostics as build diagnostics. There is no way
    to tell them apart at the protocol level -- both are a buildError object.
    Keep the IDE untouched during unattended runs.

    A message is therefore only labeled "tagged" once an exchange has actually
    CLAIMED it; everything else stays "out-of-band" in raw.messages.

6.  BuildApp RETURNS A SHELL-ESCAPED PATH, e.g.
        /Users/me/Test\\ Project/Builds\\ \\-\\ Test/macOS\\ ARM\\ 64\\ bit/Test.app
    It must be unescaped before use as a filesystem path -- on POSIX only.
    Windows paths use the backslash as their SEPARATOR, so they are passed
    through untouched there.

OTHER VERIFIED BEHAVIOR
------------------------
*   The endpoint EXISTS and answers with NO project open, on both macOS
    and Windows; `analyze` then fails with no_project_open
    rather than a connection error. Older notes claimed the Windows listener
    required an open project. That is no longer true.
*   BuildApp NEVER reports warnings; only analyze does. A clean build does not
    mean the project has no warnings.
*   There is no build target 7, despite Xojo's own docs using BuildApp(7,False)
    as their example. It returns {} -- no path, no error, no build.
*   Xojo is single-instance. With several projects open, commands act on the
    frontmost workspace and the protocol gives no way to tell which.
*   On Windows the IDE QUITS when its last open project closes. A
    CloseProject(False) + OpenFile(p) script on the only open project kills
    the IDE before OpenFile runs, so the pre-2026r3 reload holds a
    placeholder project open across it (2026r3 beta 68031). The setting
    "When closing last window" turns this off; see settings.py. A running IDE
    ignores a registry edit and writes its own value back (2026r2).

RELOAD (Xojo 2026r3; verified on beta 68031, Windows)
------------------------------------------------------
*   Str(XojoVersion) prints "2026.03" (2026r2 prints "2026.02"). Neither
    ReloadProject nor ReloadProjectItem exists before 2026r3; an older IDE
    rejects the script, so the version gates them.
*   ReloadProjectItem(path) As Boolean takes the dotted Navigator path --
    "Utils.Inner.Beta" (folders), "Tools.Gamma" (module namespace) -- or
    the bare item name, without regard to case. "Utils/Alpha" is not found.
    It reloads only that item (code and window layout alike), discards that
    item's unsaved IDE changes without prompting, and sends no load report.
*   It returns False -- exactly like a missing item -- for a folder and for
    an external item in XML format (.xojo_xml_code), whose stale copy the
    IDE keeps. The return value cannot tell those apart, so the manifest does.
*   ReloadProject DOES reload XML externals. Its reply is the project's load
    report as a BARE {"loadError": {...}} (not wrapped in openErrors), e.g.
    an IDE Version Conflict warning, then the script's Print.
*   Right after ReloadProject the IDE drops its loopback listener for about
    3s. Discovery waits for it (NO_LISTENER_GRACE) instead of failing.
*   DoCommand("CheckProjectErrors") crashes beta 68031 on Windows, even on
    the stock desktop template; analyze is unusable there until a fix ships.

XOJOCOMPILEERRORS.JSON (verified on 2026r4 build 2026.04, macOS)
----------------------------------------------------------------
Established by analyzing one project over both channels, with 30 deliberate
deprecations and a compile error on lines with accents, emoji, continuations
and whole-statement highlights, and comparing each position with its line.
*   DoCommand("CheckProjectErrors") over IDE Communicator writes the file
    beside the manifest when AgenticMode=True, with the same content as the
    agent server's CompileProject. With AgenticMode=False it writes none.
    Where both were timed, the file was there before the reply.
*   Its entries come in the order of the buildError reply, with the same
    messages and positions.
*   matchStart and matchLength count UTF-8 BYTES of "code", not characters.
*   A region at the start of the line can have matchStart -1 and a
    matchLength one too long, so their sum is still its end. -1 with length
    0 marks nothing.
*   "match" is empty for the -1 regions and cut wrongly after non-ASCII
    text. buildError's "source" is cut wrongly there too.

TRANSPORT
---------
    macOS/Linux  AF_UNIX at /tmp/<name> (default XojoIDE, override XOJO_IPCPATH)
    Windows      Loopback TCP. NO socket file and NO named pipe exist. The port
                 is unpublished, so it is discovered from Xojo.exe's listening
                 ports and probed.

SECURITY
--------
IDE Script includes DoShellCommand. Anything that can write to this socket has
code execution as the user running the IDE. Never pass untrusted input to
`xojoctl script`. Interpolated values are escaped in two layers -- see
xojo_string_literal() -- and the POSIX socket's ownership is checked before use.
'''
