# Agentic Mode files

Agentic Mode is an IDE state, introduced in Xojo 2026r3, in which the IDE cooperates with an external coding agent that edits a project's files directly. It applies only to a project saved in the Xojo Project text format: the mode cannot be turned on for a binary or XML project. It adds one key to the manifest, keeps two Markdown instruction files beside the manifest, and exchanges a small set of transient files with the agent in the same directory.

None of these files is a project item. The manifest states no row for them, and the Xojo Binary Project and Xojo XML Project forms hold no trace of them.

| File | Written by | Lifetime | Purpose |
| --- | --- | --- | --- |
| `AGENTS.md` | IDE, once | persistent, user-editable | agent entry point; imports the coding guidance |
| `XOJO-CODING.md` | IDE | persistent, IDE-owned | coding guidance for the agent |
| `XojoRunProject.txt` | agent | transient | request to run the project |
| `XojoCompileErrors.txt` | IDE | transient | compile errors from the requested run |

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

Both files sit in the directory that holds the `.xojo_project` file. Both are UTF-8 Markdown with LF line endings.

### `AGENTS.md`

The IDE creates this file when the mode is turned on and no file of that name exists. It never overwrites an existing one. The file as created is four lines:

```markdown
# AGENTS.md

@CLAUDE.md
@XOJO-CODING.md
```

Each `@` line is an import by relative path. The file `CLAUDE.md` it names is not created by the IDE and may not exist. The file belongs to the project's author, who may add guidance of their own. The one constraint is that the import of `XOJO-CODING.md` stays, because nothing else leads an agent to that file. An `AGENTS.md` that predates the mode needs that import added by hand.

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

The control rules in the file name `Desktop` classes and `DesktopWindow`. Whether the text differs for the other project types is not established.

## The run request protocol

An agent cannot launch the debugger directly. It asks the IDE to do so through files in the project directory:

1. The agent creates `XojoRunProject.txt`. The file's existence is the signal. Its content is ignored: an empty file and a file holding arbitrary text are treated alike.
2. The IDE compiles the project and deletes `XojoRunProject.txt`, normally within a few seconds. The file's disappearance is the acknowledgment.
3. If the compile fails, the IDE writes `XojoCompileErrors.txt` at the same moment, and no application is launched.
4. If the compile succeeds, the IDE deletes any `XojoCompileErrors.txt` left by an earlier run and launches the debug application. On macOS that is `<Name>.debug.app`, built in the project directory and removed again when the application quits.

The errors file is therefore current after every acknowledged request: present means the last run failed, absent means it compiled. The protocol has no request for stopping the running application.

### `XojoCompileErrors.txt`

The file is plain text with one error per line, LF between lines, and no terminator after the last:

```text
Window1.Opening, line 1: Type mismatch error.  Expected Integer, but got TextLiteral: Var x As Integer = "not a number"
Window1.Opening, line 2: This item does not exist: UndefinedThing(1)
```

Each line is `<Item>.<Member>, line <n>: <message>: <source line>`. The line number counts from 1 within the member's body, not within the file, and the source line is quoted without its indentation. The message may itself contain a colon and a period, so the fields are not safely split on either; take the location up to the first `: ` and the source text from the member itself.

## Agent server files

`XOJO-CODING.md` names a second, optional channel. When a file named `XOJO-AGENT-SERVER.md` exists in the project directory, its instructions replace two procedures: the file-based run request protocol above, and the order of steps for adding a project item. The same guidance lists three further transient files to keep out of source control: `XojoAgentServer.json`, `XojoCompileErrors.json`, and `XojoStack.json`.

Xojo 2026r3 writes none of these four files. They are known only as names in its guidance, and their contents and the protocol they describe are not established.

## Editing a project in Agentic Mode

The IDE watches the project directory while the mode is on. When a companion file changes on disk, it reloads that item within a few seconds and reports the reload in its Messages pane. No explicit reload request is needed. The reload replaces the item's state in the IDE with the file's, so unsaved changes to that item are lost. Unsaved changes to other items are kept.

A change to the `.xojo_project` manifest makes the IDE reload the whole project, without a prompt, and report `Reloaded project.` in its Messages pane. Unsaved changes to every item are lost, Undo does not restore them, and an item that has never been saved disappears. A change to the build automation companion also discards unsaved changes to every item. For either file, a new modification time is enough, even when the content is the same.

The following rules apply to a tool that edits such a project:

- **Save in the IDE before editing.** Editing a companion file discards unsaved changes to its item, and editing the manifest or the build automation companion discards those of the whole project. Adding an item edits the manifest, so save before writing the new companion.
- **Add an item in two steps.** Write the companion file first, then add its row to the manifest. The reverse order shows the IDE a row whose file does not exist.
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

`AGENTS.md` and `XOJO-CODING.md` are ordinary tracked files. A directory matching `*.obsolete_*` is left behind by the IDE when an item that has child files is replaced.
