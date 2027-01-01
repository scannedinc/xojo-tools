# Agentic Mode files

Agentic Mode is an IDE state, introduced in Xojo 2026r3, in which the IDE cooperates with an external coding agent that edits a project's files directly. It applies only to a project saved in the Xojo Project text format: the mode cannot be turned on for a binary or XML project. It adds one key to the manifest, keeps Markdown instruction files beside the manifest, and exchanges a small set of transient files with the agent in the same directory. Since Xojo 2026r4 the IDE also runs a local HTTP server that takes commands from the agent.

None of these files is a project item. The manifest states no row for them, and the Xojo Binary Project and Xojo XML Project forms hold no trace of them.

| File | Written by | Lifetime | Purpose |
| --- | --- | --- | --- |
| `AGENTS.md` | IDE, once | persistent, user-editable | agent entry point; imports the coding guidance |
| `XOJO-CODING.md` | IDE | persistent, IDE-owned | coding guidance for the agent |
| `XOJO-AGENT-SERVER.md` | IDE, 2026r4 and later | persistent, IDE-owned | instructions for the agent server |
| `XOJO-SOURCE-FORMAT.md` | IDE, 2026r4 and later | persistent, IDE-owned | instructions for adding an item through the agent server |
| `XojoAgentServer.json` | IDE, 2026r4 and later | per machine | address of the agent server |
| `XojoCompileErrors.json` | IDE, 2026r4 and later | transient | errors and warnings from a compile, a run or Analyze Project |
| `XojoStack.json` | IDE, 2026r4 and later | transient | where the running application stopped in the debugger |
| `XojoRunProject.txt` | agent | transient | request to run the project |
| `XojoCompileErrors.txt` | IDE, 2026r3 | transient | compile errors from the requested run |

## The manifest key

```text
AgenticMode=True
```

`AgenticMode` is a project setting in `.xojo_project`, with the values `True` and `False`. See [xojo-project.md](xojo-project.md#agentic-mode) for its position and omission behavior.

- `True` makes the IDE enter Agentic Mode when it opens the project. `False` leaves the mode off.
- The key records the mode as of the last save, not its current state. Turning the mode on or off takes effect at once but does not write the manifest: the key keeps its old value until the project is saved. A tool that relies on the key needs the project saved after the mode is changed.
- The setting is stored in the text manifest only. No RbBF record and no XML element carries it, so it cannot survive a conversion through either single-file form. A writer producing a manifest from a binary or XML project states `AgenticMode=False`.
- The key says nothing about whether the instruction files exist. A reader must not treat their absence as an error, nor infer the mode from their presence.

The mode can also be toggled from an IDE script with `DoCommand("ToggleAgenticMode")`.

## Instruction files

The files sit in the directory that holds the `.xojo_project` file. All are UTF-8 Markdown. Do not assume a particular line ending: a file can use LF or CRLF, whatever platform it is read on.

### `AGENTS.md`

The IDE creates this file when the mode is turned on and no file of that name exists. It never overwrites an existing one. As created by Xojo 2026r4 it is:

```markdown
# AGENTS.md

@CLAUDE.md
@XOJO-CODING.md
@XOJO-AGENT-SERVER.md
@XOJO-SOURCE-FORMAT.md
```

Xojo 2026r3 writes the first two imports only.

Each `@` line is an import by relative path. The file `CLAUDE.md` it names is not created by the IDE and may not exist. The file belongs to the project's author, who may add guidance of their own. The one constraint is that the import of `XOJO-CODING.md` stays, because nothing else leads an agent to that file. An `AGENTS.md` that predates the mode needs that import added by hand. The 2026r4 `XOJO-CODING.md` imports the other two IDE-owned files itself, so its import is enough for all three.

### `XOJO-CODING.md`

This file belongs to the IDE. Its second paragraph states that it must not be modified and that project-specific guidance goes in a separate file linked from `AGENTS.md`. Treat it as generated output: do not edit it, and do not rely on an edit surviving. The IDE rewrites the file while the project is open, and its text is observed to change without a change of IDE version, so one release does not imply one text. A tool must not key any behavior to the file's exact content.

Its sections, in order, are:

| Heading | Content |
| --- | --- |
| `Project Notes` | states that the project is written in Xojo and saved in the Xojo Project text format |
| `Xojo Project File Info` | points to the vendor's text-format reference projects, then gives rules for adding items and controls under a `Window controls and events` subheading |
| `Documentation` | points to the documentation index at `https://documentation.xojo.com/llms.txt` |
| `Code Conventions` | source-level conventions for generated code |
| `Build & Run` | the run request protocol described below |
| `What NOT to Do` | restrictions and the files to keep out of source control |

In Xojo 2026r4 the file opens with imports of `XOJO-AGENT-SERVER.md` and `XOJO-SOURCE-FORMAT.md`, and says that the instructions in `XOJO-AGENT-SERVER.md` replace two of its procedures: the file-based run request protocol, and the order of steps for adding a project item. The text Xojo 2026r4 writes into a Desktop, Web or Console project is the same.

The control rules in the file name `Desktop` classes and `DesktopWindow`.

### `XOJO-AGENT-SERVER.md` and `XOJO-SOURCE-FORMAT.md`

Xojo 2026r4 writes both files next to `XOJO-CODING.md`, and like it they state that they must not be modified. The first describes the [agent server](#the-agent-server) and the second its `AddProjectItem` command. The vendor publishes all three under `https://documentation.xojo.com/versions/2026r4/_static/agentic/`, with the text the IDE writes.

## The run request protocol

An agent can ask the IDE to run the project through files in the project directory. This is the only channel in Xojo 2026r3. From 2026r4 the instruction files prefer the [agent server](#the-agent-server) and leave this protocol for when the server cannot be reached.

1. The agent creates `XojoRunProject.txt`. The file's existence is the signal. Its content is ignored: an empty file and a file holding arbitrary text are treated alike.
2. The IDE compiles the project and deletes `XojoRunProject.txt`, normally within a few seconds. The file's disappearance is the acknowledgment.
3. If the compile fails, the IDE writes the errors, and no application is launched. Xojo 2026r3 writes them to `XojoCompileErrors.txt` at the same moment. Xojo 2026r4 writes [`XojoCompileErrors.json`](#xojocompileerrorsjson) instead, a moment after the request file disappears, although its `XOJO-CODING.md` still names the text file.
4. If the compile succeeds, the IDE launches the debug application. Xojo 2026r3 also deletes any `XojoCompileErrors.txt` left by an earlier run. On macOS that is `<Name>.debug.app`, built in the project directory and removed again when the application quits.

In Xojo 2026r3 the errors file is therefore current after every acknowledged request: present means the last run failed, absent means it compiled. With Xojo 2026r4, delete an old `XojoCompileErrors.json` before each request. The protocol has no request for stopping the running application.

### `XojoCompileErrors.txt`

This is the Xojo 2026r3 form. The file is plain text with one error per line and no terminator after the last. Do not assume a particular line ending.

```text
Window1.Opening, line 1: Type mismatch error.  Expected Integer, but got TextLiteral: Var x As Integer = "not a number"
Window1.Opening, line 2: This item does not exist: UndefinedThing(1)
```

Each line is `<Item>.<Member>, line <n>: <message>: <source line>`. The line number counts from 1 within the member's body, not within the file, and the source line is quoted without its indentation. The message may itself contain a colon and a period, so the fields are not safely split on either; take the location up to the first `: ` and the source text from the member itself.

## The agent server

Xojo 2026r4 and later run an HTTP server on the local machine. An agent uses it to compile, run and stop the project, to add and remove items, and to have the IDE reload files.

### `XojoAgentServer.json`

The IDE writes this file into the project directory of a project in Agentic Mode. It can be absent until the first command, so a client that does not find it tries the default address, `http://localhost:14737/xojo`. It is one JSON object:

```json
{"port":14737,"baseURL":"http://localhost:14737/xojo","xojoVersion":"2026.04"}
```

| Key | Value |
| --- | --- |
| `port` | the server's port; `14737` unless the user changed it |
| `baseURL` | the address that commands are appended to |
| `xojoVersion` | the IDE's version, spelled as `RBProjectVersion` is |

When several IDE versions run at once, each has its own port, and the file names the one that opened the project last. The file describes one machine and does not belong in source control.

### Requests and responses

A `GET` of the base URL returns a JSON object with `AgentVersion`, `XojoVersion` and `commands`, a list that gives each command's `name`, `method`, `path`, `description` and `parameters`. A client should read this list instead of assuming one.

Each command is a `POST` to `<baseURL>/<Command>` with a JSON object as its body. Every command needs `projectPath`, the path of the project directory or of the `.xojo_project` file. If that project is not open, the IDE opens it and turns Agentic Mode on, so the instruction files appear and the next save states `AgenticMode=True`, even where the manifest said `False`.

| Command | Further parameter | Effect |
| --- | --- | --- |
| `CompileProject` | | checks the project and writes `XojoCompileErrors.json`; builds nothing |
| `RunProject` | | runs the project in the debugger |
| `StopApp` | | stops the running application and deletes `XojoStack.json` |
| `ResumeApp` | | continues an application stopped at a breakpoint and deletes `XojoStack.json` |
| `ReloadProjectItem` | `itemName` | reloads one item from disk; takes the bare item name, not a dotted path, and not the build automation item |
| `ReloadProject` | | reloads the whole project; needed after a change to the manifest or the build automation companion |
| `AddProjectItem` | `sourceCode` | adds an item at the top level and saves the project |
| `RemoveProjectItem` | `itemName` | removes an item, saves the project and deletes the item's file |
| `GetMessages` | `startIndex` | returns the lines of the Messages pane from that index on |
| `GetXojoVersion` | | returns the IDE's version |
| `GetBreakpointsState`, `EnableBreakpoints`, `DisableBreakpoints` | | read or set whether the debugger stops at breakpoints |
| `GetBreakOnExceptionsState`, `EnableBreakOnExceptions`, `DisableBreakOnExceptions` | | read or set whether the debugger stops at exceptions |

The breakpoint and exception settings belong to the IDE, not to the project: they affect every open project and outlast the run.

A successful response is `{"ok":true,"message":...}`, with a `result` when the command returns a value. `message` is a string, or a list of strings for `GetMessages`. A failure is `{"ok":false,"error":"..."}` with an HTTP status of 400, 404, 405 or 500. While an IDE Communicator client is connected, a `GET` works but every `POST` gets 503 with `retryAfterSeconds`; the server is available again as soon as the client leaves. `CompileProject` responds before the compile finishes, and the response to `RunProject` does not say whether the project ran, so their outcome is in the files below.

`sourceCode` is one line, a keyword and a name, such as `Class Calculator`. The keywords are `Class`, `Module`, `Window`, `WebPage`, `Screen` and `Container`. Any other item, and any item inside a folder, has to be written to disk and followed by `ReloadProject`.

### `XojoCompileErrors.json`

`CompileProject` always writes this file once the compile has finished, so a clean project gives one with two zero counts. In Agentic Mode the IDE also writes it when Analyze Project is run through IDE Communicator with `DoCommand("CheckProjectErrors")`; with the mode off, that command writes no file. `RunProject` and the file-based run request write it only when the compile fails. An old file looks like a new one, so a client deletes it before each request. The project's [warning preferences](xojo-uistate.md#warning-preferences) decide which kinds of warning Analyze Project reports.

```json
{
  "errorCount": 1,
  "warningCount": 1,
  "errors": [
    {
      "type": "Error",
      "location": "App.Run, line 4",
      "line": 4,
      "message": "Type mismatch error.  Expected Integer, but got TextLiteral",
      "code": "Var x As Integer = \"not a number\"",
      "matchStart": 19,
      "matchLength": 14,
      "match": "\"not a number\""
    }
  ],
  "warnings": [
    {
      "type": "Warning",
      "location": "App.Run, line 3",
      "line": 3,
      "message": "unusedThing is an unused local variable",
      "code": "Var unusedThing As Integer",
      "matchStart": -1,
      "matchLength": 0,
      "match": ""
    }
  ]
}
```

The IDE writes the object on one line. `line` counts from 1 within the member's body, with 0 for its declaration, and `code` is that line without its indentation.

`matchStart` and `matchLength` mark a region of `code`. Both count bytes of its UTF-8 form, not characters, and `matchStart` counts from 0. In `Dim s As String = "café" + Str(box.ListCount)`, `ListCount` starts at character 35, and its `matchStart` is 36. The values take these forms:

| `matchStart` | `matchLength` | Region |
| --- | --- | --- |
| 0 or more | the region's length | starts at `matchStart` |
| `-1` | 1 or more: the region's length plus one | starts at the beginning of `code` |
| `-1` | `0` | none; the entry marks nothing |

In the first two forms, `matchStart + matchLength` is the end of the region. A region at the beginning of `code` can have either form: `box.DeleteAllRows` gives `-1` and `18`, and `UndefinedThing(1)` gives `0` and `14`.

A region is not always the name that `message` is about. It can cover the expression or statement around that name, and can stop before a closing parenthesis: a warning about the first `Cell` in `own.Cell(1, 2) = box.Cell(0, 0)` marks `own.Cell(1, 2`, and one about the second marks `own.Cell(1, 2) = box.Cell(0, 0`.

`match` is not a reliable copy of the region. It is empty whenever `matchStart` is `-1`. Otherwise it is cut from `code` as if the two values counted characters, so it is wrong when a non-ASCII character comes before the region's end: `istCount)` in the `café` example, and empty when `matchStart + matchLength` is more than the number of characters in `code`. A reader should ignore `match` and take the region from the UTF-8 bytes of `code`.

### `XojoStack.json`

The IDE writes this file when the application a `RunProject` started stops in the debugger:

```json
{
  "stoppedBy": "breakpoint",
  "stack": [
    {"location": "App.Event.Run", "line": 4, "code": "Break"}
  ],
  "nextStep": "..."
}
```

`stoppedBy` is `breakpoint` or `exception`; a `Break` statement counts as a breakpoint. `stack` lists the frames. The top frame is first; at an exception it is the line that raised it. A frame may carry a fourth key, `isExceptionFrame`, but Xojo 2026r4 omits it, so a reader must use `stoppedBy` to tell the two kinds of stop apart. `nextStep` is advice to the agent in English, not data. No file is written for a kind of stop that is turned off in the IDE.

## Editing a project in Agentic Mode

The IDE watches the project directory while the mode is on. When a companion file changes on disk, it reloads that item within a few seconds and reports the reload in its Messages pane. No explicit reload request is needed, although the agent server accepts one, and its instructions ask the agent to send it. Automatic reloading is paused while the IDE compiles. In Xojo 2026r4, reloading the whole project, by any route, stops automatic reloading until the IDE is relaunched, and so does closing and opening a project through IDE Communicator. `XojoRunProject.txt` can go unanswered in the same state. `ReloadProjectItem` keeps working, so an agent does best to send it after each edit. The reload replaces the item's state in the IDE with the file's, so unsaved changes to that item are lost. Unsaved changes to other items are kept.

A change to the `.xojo_project` manifest makes the IDE reload the whole project, without a prompt, and report `Reloaded project.` in its Messages pane. Unsaved changes to every item are lost, Undo does not restore them, and an item that has never been saved disappears. A change to the build automation companion also discards unsaved changes to every item. For either file, a new modification time is enough, even when the content is the same.

The following rules apply to a tool that edits such a project:

- **Save in the IDE before editing.** Editing a companion file discards unsaved changes to its item, and editing the manifest or the build automation companion discards those of the whole project. Adding an item edits the manifest, so save before writing the new companion.
- **Add an item in two steps.** Without the agent server's `AddProjectItem`, write the companion file first, then add its row to the manifest. The reverse order shows the IDE a row whose file does not exist.
- **Do not modify `.xojo_project` while a debug run is active.** Stop the run first.
- **Keep existing item IDs.** A reload resolves cross-references by ID, as any load does.
- **Place visible controls in the layout.** A control a user sees belongs in the item's `Begin` tree, with its handlers in an `Events` region, rather than being created in code.
- **Do not rename, move, or delete the project directory, or rename the project, while it is open.** The IDE reports an error and turns the mode off.

## Source control

Exclude the transient files alongside the other per-machine output:

```gitignore
XojoRunProject.txt
XojoCompileErrors.txt
XojoCompileErrors.json
XojoAgentServer.json
XojoStack.json
*.debug.app/
*.xojo_uistate
Builds*/
*.obsolete_*/
```

`AGENTS.md` and the three `XOJO-*.md` files are ordinary tracked files. A directory matching `*.obsolete_*` is left behind by the IDE when an item that has child files is replaced.
