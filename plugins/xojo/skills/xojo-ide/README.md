# Agent Skill: xojo-ide

Control a running [Xojo](https://www.xojo.com/) IDE from the command line.

`xojoctl` tells the IDE to analyze or build your project, then reports the errors and warnings it found. It prints readable text for you and JSON for your scripts. Use it to run Xojo builds from continuous integration, to automate a release, or to let an AI agent drive the IDE.

The Xojo IDE must already be running. The IDE creates the socket and `xojoctl` dials it. Nothing in this protocol can start the IDE for you.

```console
$ xojoctl analyze
2 warnings
  warning  Left is deprecated.  You should use String.Left instead
    at Window1.Opening, line 1
    | left("asdfsa", 1
  warning  i is an unused local variable
    at Window1.Opening, line 3

1 error
  error  This item does not exist
    at Window1.Opening, line 5
    | foo

fail 1 error, 2 warnings
```

## Requirements

- Python 3.9 or later.
- A running Xojo IDE on the same machine.
- An IDE that speaks IDE Communicator protocol v2. `xojoctl` does not speak the older protocol v1, so IDEs that predate v2 cannot be driven. See [Protocol reference](references/protocol.md).
- For the agent server: Xojo 2026r4 or later, and a project in Agentic Mode. Every other command works without it.
- macOS or Linux. Windows works but is less tested. See [Platform support](references/platforms.md).

`xojoctl` uses only the Python standard library. There is nothing to install.

## Run it

Run the `scripts/xojoctl` folder with Python, from anywhere:

```sh
python3 /path/to/skills/xojo-ide/scripts/xojoctl status
```

For a plain `xojoctl` command, add an alias to your shell profile:

```sh
alias xojoctl="python3 /path/to/skills/xojo-ide/scripts/xojoctl"
```

The examples below say `xojoctl`. Without the alias, read that as the full `python3` command.

## Use it

### Check that you can reach the IDE

Start here. This confirms the IDE is running and talking to you.

```console
$ xojoctl status
ok connected to Xojo 2026.021 at /private/tmp/XojoIDE
```

### See which projects are open

Xojo runs as a single instance, so several projects can share one IDE. Commands act on the frontmost project. This shows you which one that is.

```console
$ xojoctl projects
#   PROJECT      PATH
0  * My iOS App  /Users/me/Projects/My iOS App.xojo_project
1    Desktop App
2    Console App

  * frontmost -- commands act on this workspace
```

### Switch to a different project

```console
$ xojoctl projects --select "Desktop App"
```

A title that matches nothing is an error, not a silent no-op. `xojoctl` exits 64 and tells you what is still in front.

### Open and close a project

```sh
xojoctl open ~/Projects/MyApp.xojo_project
xojoctl close --save
```

`close --discard` throws away unsaved changes. Typing `--discard` is the confirmation, like the `-f` in `rm -f`. `close --save` keeps the project open, and exits 64, when the save did not happen, for example because someone cancelled Xojo's save dialog.

`xojoctl reload --discard` re-reads the front project from disk. Pass `--file PATH` once for each file you edited, and on Xojo 2026r3 or later only those project items are reloaded, through 2026r3's `ReloadProjectItem`. `--item NAME` names an item directly, by its dotted Navigator path (`Utils.Customer`) or bare name.

Some cases make `reload` reload the whole project instead:

- **An XML external.** Any target is an external item in XML format, which `ReloadProjectItem` cannot reload.
- **An edited manifest or Build Automation file.** The `.xojo_project` or `Build Automation.xojo_code` is among the files.
- **A no-target reload on 2026r3.** A plain `reload --discard` runs Reload Project.
- **An older IDE.** Before 2026r3 it closes the project without saving and reopens it. When the project is the only one open, it holds a placeholder project open across that, since the IDE on Windows can quit when its last project closes.

The JSON result names which mechanism ran. A reload discards unsaved changes like a revert, so it takes the same `--discard`.

```sh
xojoctl reload --discard --file Utils/Customer.xojo_code --file wnMain.xojo_window
```

When you do not know which files changed, for example after you switch branches, use `--changed`. It needs Xojo 2026r4.

```sh
xojoctl reload --discard --changed
```

A project in Agentic Mode needs the reload too. The IDE reloads changed files itself in that mode, but it can be late, and it stops after a whole-project reload.

### Use the agent server

Xojo 2026r4 has a second way in, the agent server, for projects in Agentic Mode. `xojoctl` uses it on its own for `status`, `version`, `reload`, `analyze`, `run` and `stop`, and uses IDE Communicator for everything else, including `analyze --project PATH --discard`. Run these commands from the project's folder, or pass `--project PATH`. To choose yourself, pass `--channel agent` or `--channel ide`.

Over this channel, `run` also tells you when the app fails to compile or stops in the debugger:

```console
$ xojoctl run
ok the app stopped at a breakpoint in Beta.Greet, line 1
```

List what the server offers, or send one of its commands:

```sh
xojoctl agent
xojoctl agent AddProjectItem 'sourceCode=Class Customer'
xojoctl agent GetMessages startIndex=0
```

`xojoctl` never turns Agentic Mode on. The `xojo` skill's starter projects have it on already. For any other project, turn it on in the IDE, with File > Agentic Mode, and save the project.

### Keep Xojo running on Windows

On Windows, Xojo can quit when its last window closes. Closing and reopening your only project then costs a full launch, which is slow, and `xojoctl` cannot start the IDE again. To make Xojo stay open, quit it, then run:

```sh
xojoctl settings keep-running true
```

This is "When closing last window" in Xojo's own settings. `settings keep-running false` makes Xojo quit instead, `settings keep-running` shows the current value, and `settings` alone lists every setting `xojoctl` can change. `xojoctl` refuses to change a setting while Xojo is running, because Xojo would overwrite it.

### Analyze the project

```console
$ xojoctl analyze
ok no errors, no warnings
```

Errors exit 1. Warnings alone exit 0. Add `-W` to make warnings exit 1 too.

Analyze one item instead of the whole project with `--item MyClass`.

`xojoctl` analyzes the project whose folder you are in, or the one you name with `--project PATH`. It must be open, and over IDE Communicator it must be the front project. Outside any project's folder, the front project is analyzed. `run` and `reload` choose the project the same way.

`xojoctl analyze --project ~/Projects/MyApp.xojo_project --discard` runs the whole checkpoint as one command. It opens the project fresh from disk, analyzes it, and closes it without saving. If a stale copy of that project is already open, it closes that copy first. It never closes a different project. The closes discard unsaved changes, so the command requires `--discard`. If the final close fails after a clean analyze, the command exits 4; after errors the analyze exit code stands, and `session.closed: false` in the JSON says the project is still open. Either way the document carries a `session_not_closed` note, because a project left open is not safe to edit.

Add `--all-warnings` to report every kind of warning, including those that the project has turned off in Project > Analysis Warnings:

```sh
xojoctl analyze --project ~/Projects/MyApp.xojo_project --discard --all-warnings
```

Xojo reads those settings only when it opens a project, and keeps them in the hidden `.xojo_uistate` file beside it. So `xojoctl` changes that file before the project opens, and puts the original back after the project closes. If the project was open, `xojoctl` opens it again at the end. Save in Xojo first: as with any `--discard`, unsaved changes are lost. The project must be in Xojo Project format. If the project could not be closed, a `warnings_not_restored` note names a backup of your settings, and the next `--all-warnings` run restores them.

### List the build targets

```console
$ xojoctl targets --host
PLATFORM  ARCH                     NAME              VALUE
macOS     Intel 64-bit             darwin-amd64      16
macOS     ARM 64-bit               darwin-arm64      24
macOS     Universal (Intel & ARM)  darwin-universal  9
```

Drop `--host` to list every target Xojo supports.

### Build the project

```sh
xojoctl build --target darwin-arm64
xojoctl build --target darwin-arm64 --target windows-amd64
```

Each target reports the path of the artifact it produced.

Note that `build` never reports warnings. Only `analyze` does. Run `analyze` if you need them.

## Use it in a script

`--json` writes exactly one JSON document to stdout for every command you run. You get JSON even when the connection fails, the command times out, or you mistype a flag. Progress text goes to stderr, so your parser never sees it. (`--help` and `--version` still print text: they are requests for text, not commands.)

```sh
xojoctl analyze --json | jq '.diagnostics[] | select(.severity=="error")'
```

Branch on `ok` and `exit_code`:

| Code | Meaning |
|---|---|
| 0 | Success, including warnings with no errors |
| 1 | The project failed: errors, a configuration problem, or an empty result |
| 2 | Could not connect, or the connection failed part way |
| 3 | Timed out waiting for the IDE |
| 4 | The result is incomplete and you should not trust it |
| 5 | `xojoctl` sent a script the IDE rejected. This is a bug here |
| 6 | No project is open, or not the one you mean |
| 64 | You used a flag or value the tool does not accept, or asked this IDE for something its version cannot do |

The full JSON schema is in [JSON output](references/json-output.md).

## Commands

| Command | Does |
|---|---|
| `status` | Check that the IDE is reachable |
| `version` | Report the IDE's version |
| `projects` | List open projects; show and change the frontmost |
| `open` | Open a project |
| `save` | Save the front project without a prompt |
| `close` | Close the front project |
| `reload` | Reload edited items (`--file`, Xojo 2026r3+) or the whole front project from disk |
| `analyze` | Run Analyze Project and report errors and warnings |
| `build` | Build for one or more targets |
| `run` | Run the project in the IDE debugger |
| `stop` | Stop the running project |
| `targets` | List the build targets, without contacting the IDE |
| `settings` | List, show or change Xojo's settings, such as `keep-running` (Windows) |
| `script` | Send your own IDE Script |
| `capture` | Log every protocol message, for debugging |

`run` starts your **project** in the debugger. `script` runs an **IDE Script**. They are different commands.

Run `xojoctl <command> --help` for the flags of any command.

## Documentation

- [JSON output](references/json-output.md) — the full schema, field by field, and how it changes between versions.

- [IDE behavior](references/ide-behavior.md) — how the IDE really answers, and the surprises `xojoctl` handles for you. Read this when a result confuses you.

- [Build targets](references/build-targets.md) — the target table, where its numbers come from, and the sort order.

- [Platform support](references/platforms.md) — transports, Windows port discovery, and running several IDEs.

- [Security](references/security.md) — what an IDE Script can do, and why you must not pass it untrusted input.

- [Protocol reference](references/protocol.md) — IDE Communicator v2 on the wire.

- [Development](references/development.md) — running the tests and how the source is laid out.
