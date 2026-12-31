# Protocol reference

`xojoctl` speaks IDE Communicator v2.

## On the wire

| Part | Form |
|---|---|
| Framing | UTF-8 JSON, terminated by a single NUL byte. There is no length prefix |
| Handshake | Send `{"protocol":2}` followed by NUL. The IDE sends **no acknowledgement**. Never wait for one |
| Request | `{"script": "...", "tag": "..."}` followed by NUL |
| Reply | `{"tag": "...", "response": <string or object>}` |
| Errors | Nested **inside** `response`, as `buildError`, `scriptError`, `openErrors`, `loadError`, or `missingFiles` |

One `recv` can carry several complete messages, or part of one. A NUL cannot appear inside a message, because JSON renders an embedded NUL as six characters, so splitting on the byte is exact.

## Transports

| Platform | Endpoint |
|---|---|
| macOS, Linux | `AF_UNIX` at `/tmp/<name>`, default `XojoIDE`, overridden by `XOJO_IPCPATH` |
| Windows | Loopback TCP on a discovered port |

See [Platform support](platforms.md) for how discovery works.

## Diagnostic payloads

`buildError` carries `errors` and `warnings` arrays.

`scriptError` is a **heterogeneous** array. Each entry carries a `type` that is either `scriptCompilerError` or `scriptCompilerWarning`. Treating the whole array as fatal is wrong: a reply that carries only warnings means the script compiled and ran.

`openErrors` is heterogeneous too, and the nested `isFatal` flag matters. A non-fatal `openErrors` leaves a usable project.

`missingFiles` is undocumented but real. See [IDE behavior](ide-behavior.md).

## The agent server

Xojo 2026r4 and later also answer HTTP on this computer, by default at `http://localhost:14737/xojo`. `XojoAgentServer.json` beside the manifest gives the address once the first command has run. A `GET` lists the commands. Each command is a `POST` to `<address>/<Command>` with a JSON object that holds `projectPath`. `xojoctl` sends the manifest's path there, since a folder can hold several manifests. The full description is in the `xojo` skill's `references/xojo-file-formats/agentic-mode.md`.

Measured on Xojo 2026r4 on macOS:

- **The two channels exclude each other.** While an IDE Communicator client is connected, every command gets HTTP 503 and a suggestion to retry in 120 seconds. The server is free again as soon as the client leaves, so `xojoctl` tries every two seconds. A `GET` always works.
- **A command turns Agentic Mode on** for the project it names, opens the project if it is closed, and writes the instruction files beside the manifest. `xojoctl` therefore sends nothing for a project whose manifest does not already say `AgenticMode=True`. Before `run`, `stop`, `reload` and `analyze` it also asks IDE Communicator whether the project is open, because the server cannot say. A window whose title contains the project's name counts as open, so a project with a similar name can hide a closed one.
- **`ReloadProjectItem` takes the bare item name.** It refuses `Folder.Class` and `Module.Class`, which the IDE Script function of the same name accepts, and it refuses the Build Automation item. A refusal that starts `Could not reload` means the IDE does not have the item. `Unable to reload` means it cannot read the file. Both advise reloading the whole project, but with an unreadable file that shows a Missing Files dialog and loads the project without the item.
- **`CompileProject` answers at once and leaves its result in `XojoCompileErrors.json`.** An old file looks like a new one, so `xojoctl` deletes it before and after.
- **An analysis over IDE Communicator writes that file too** when the project is in Agentic Mode, and none otherwise. `analyze --project PATH --discard` takes the `span` of each diagnostic from it.
- **Positions in that file count UTF-8 bytes** of the line, not characters. A region at the start of the line can have `matchStart` -1 and a `matchLength` one too long, so their sum is still its end. `match` is empty or cut wrongly in those cases, so `xojoctl` cuts the text itself.
- **`RunProject` answers after the compile and the launch.** A stop in the debugger writes `XojoStack.json` one to several seconds later. `xojoctl run` waits five seconds for it. A later stop is not reported, so check for that file while the app runs.

## Verified findings

`xojoctl/protocol_notes.py` documents every finding this client is built on. Read it before changing how replies are judged.

## Xojo's own documentation

- [IDE Communicator](https://documentation.xojo.com/topics/build_automation/ide_communicator.html)
- [IDE Scripting](https://documentation.xojo.com/topics/build_automation/ide_scripting/index.html)
