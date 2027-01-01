---
name: xojo-ide
description: >-
  Drive a running Xojo IDE from the command line with the bundled xojoctl
  tool: open, analyze, build, run, and stop projects, save, close, and
  reload them, list build targets, and send IDE Scripts or agent server
  commands, with JSON output for automation.
  Use when the user asks to build, analyze, or run a Xojo project, to drive
  or automate the Xojo IDE, or to run Xojo IDE scripts. Also use after
  editing Xojo project files on disk while the IDE is open, so the IDE
  reloads them instead of running stale code.
disable-model-invocation: false
---

# Xojo IDE

This skill controls a running Xojo IDE through `xojoctl`, a Python tool that speaks both of the IDE's channels: the agent server of Xojo 2026r4 and later, and IDE Communicator. The IDE must already be running; nothing in this skill can start it.

## Run xojoctl

Run the `scripts/xojoctl` folder with Python, by its full path, from the folder of the project you work on. The working directory is how it knows which project you mean:

```sh
python3 /path/to/this/skill/scripts/xojoctl status
```

Run `status` first: it confirms the IDE is reachable before you spend a long command on it. Add `--json` to every command you parse; you get exactly one JSON document on stdout even when the command fails. Run a command with `--help` for its flags.

| Command | Does |
| --- | --- |
| `status` | Check that the IDE is reachable |
| `version` | Report the IDE's version |
| `projects` | List open projects; show and change the frontmost |
| `open` | Open a project |
| `save` | Save the front project without a prompt |
| `close` | Close the front project (`--save` or `--discard`) |
| `reload` | Reload edited items (`--file PATH`, repeatable), every changed file (`--changed`), or the whole project from disk (`--discard` required; per-item needs Xojo 2026r3, older IDEs reload the whole project) |
| `analyze` | Run Analyze Project and report errors and warnings (`--project PATH` names the open project; adding `--discard` opens it fresh from disk and closes it afterward) |
| `build` | Build for one or more targets |
| `run` | Run the project in the IDE debugger |
| `stop` | Stop the running project |
| `targets` | List the build targets, without contacting the IDE |
| `settings` | List, show or change Xojo's settings: `settings keep-running true` keeps Xojo running after its last window closes (Windows only; Xojo must not be running for a change) |
| `agent` | List the agent server's commands, or send one |
| `script` | Send an IDE Script |
| `capture` | Log every protocol message, for debugging |

## The two channels

`xojoctl` picks the channel itself. It uses the **agent server** for `status`, `version`, `reload`, `analyze`, `run` and `stop` when both are true: the running IDE is Xojo 2026r4 or later, and the project's `.xojo_project` says `AgenticMode=True`. It uses **IDE Communicator** in every other case, and always for `analyze --project PATH --discard`, `analyze --item`, `reload --changed`, and the other commands, such as `build` and `script`.

- **Run commands from the project's folder, or pass `--project PATH`** to `run`, `stop`, `reload`, `analyze` and `agent`. The agent server acts on the project you name, not on the frontmost one. Over IDE Communicator, `run`, `reload` and `analyze` refuse when a different project is in front. Neither channel opens a closed project for you, except through `agent`: run `open` first. `reload --file` finds the project from the file. When several projects share that file, name one with `--project`.
- **Prefer `xojoctl` to calling the server with `curl`.** The project's own `XOJO-AGENT-SERVER.md` describes the raw commands. `xojoctl` sends the same ones, waits for the outcome, and falls back on an older IDE.
- **For anything else the server offers, use `agent`.** `xojoctl agent` lists the commands. `xojoctl agent AddProjectItem 'sourceCode=Class Customer'` adds an item at the top level, and `xojoctl agent GetMessages startIndex=0` reads the Messages pane, with the app's `System.DebugLog` output. `AddProjectItem` and `RemoveProjectItem` save the project, so reload your own disk edits first.
- **Keep Agentic Mode on in a project you create, and do not turn it on in an existing one unless the user asks.** The starter projects of the `xojo` skill already say `AgenticMode=True`. For an existing project, the user turns it on with File > Agentic Mode and then saves. Outside the mode, `xojoctl` works over IDE Communicator.

## Rules that keep you out of trouble

- **Reload every file you edit, by name, in every mode.** After each batch of disk edits, and before you analyze, run or save, run `reload --discard --file A.xojo_code --file Views/wnMain.xojo_window`. The IDE otherwise runs its stale in-memory copy, and an IDE-side save overwrites your disk edits without a word. On Xojo 2026r3 or later this reloads only those items, and discards unsaved changes to those items only.
  - **Do not rely on Agentic Mode to reload.** In that mode the IDE also reloads changed files itself, but a few seconds late, and a whole-project reload stops it until the IDE is relaunched. See [Editing and reload](references/editing-and-reload.md).
  - **Have the user save in the IDE before you edit.** Any reload discards the user's unsaved changes to what it reloads.
  - **Include the `.xojo_project` as a `--file` if you edited it.** `reload` itself switches to a whole-project reload when any file is an external item in XML format (`.xojo_xml_code`), which 2026r3's per-item reload cannot handle, when the `.xojo_project` itself changed, and on any IDE older than 2026r3. Check the notes to see which happened.
  - **Before 2026r3, close first when the timing is yours.** Every reload there is a close and a reopen, so close the project before a planned batch and reopen after it. A closed project has nothing to go stale and nothing to save over you.
  - **On Windows, keep a second project open around `close`.** The IDE quits when its last project closes, unless the `keep-running` setting is true. `reload` guards against this itself. `settings keep-running` shows the setting, and `settings keep-running true` changes it, once the user has quit Xojo. It is the user's own preference, so ask before you change it.
  - For an analyze checkpoint, `analyze --project PATH --discard` brackets the whole session itself—close a stale open copy, open fresh from disk, analyze, close without saving—flagging a broken bracket with a `session_not_closed` note, and exit 4 when the analyze itself was clean. It always uses IDE Communicator, because the agent server cannot close a project. See [Editing and reload](references/editing-and-reload.md) for the recipe and the failure modes.
- **Analyze, do not guess.** After a reload, run `analyze`. Errors exit 1; warnings alone exit 0; add `-W` to fail on warnings. `build` never reports warnings; only `analyze` does.
  - **Add `--all-warnings` to `analyze --project PATH --discard` for a stricter check.** Xojo leaves several warnings off by default, such as deprecated symbols that have a replacement. The flag turns every warning on for that analysis, restores the project's own settings, and reopens the project if it was open. It discards unsaved changes in Xojo, so have the user save first. After a `warnings_not_restored` note, follow its hint.
- **Do not lower the timeouts.** A cold IDE unpacks plugins for minutes before it answers, and a real build takes far longer than a demo. A ceiling that fires too early abandons work the IDE is still doing. See [IDE behavior](references/ide-behavior.md).
- **`run` runs the project in the debugger. `script` runs an IDE Script.** They are different commands.
- **Never interpolate untrusted text into an IDE Script.** An IDE Script runs with the user's full power: it can build, write files, and run shell commands. Read [Security](references/security.md) before you generate script source from any external input.
- **Xojo is single-instance.** Several projects can share one IDE, and over IDE Communicator commands act on the frontmost project. Run `projects` to see which one that is, and `projects --select TITLE` to change it.

## References

- [Editing and reload](references/editing-and-reload.md) — editing project files while the IDE is open: the reload recipe, the two silent failure modes, and the IDE Script commands that edit code in place.
- [JSON output](references/json-output.md) — the full schema and the exit codes.
- [IDE behavior](references/ide-behavior.md) — how the IDE really answers, and the surprises xojoctl handles.
- [Build targets](references/build-targets.md) — the target table and its sort order.
- [Platform support](references/platforms.md) — transports, Windows port discovery, several IDEs.
- [Security](references/security.md) — what an IDE Script can do.
- [Protocol reference](references/protocol.md) — IDE Communicator v2 on the wire, and the agent server.
