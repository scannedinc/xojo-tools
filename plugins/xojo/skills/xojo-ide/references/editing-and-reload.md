# Editing project files while the IDE is open

An agent has two edit paths: the disk (change the text-format project files, then make the IDE reload them) and IDE Script (change code and properties inside the running IDE). This page gives the rules for both, the failure modes, and which path each kind of change requires. Everything here was verified against Xojo 2026r2.1 on macOS. The 2026r3 reload commands were verified against the 2026r3 beta (build 68031) on Windows and against 2026r3.1 on macOS. The script commands are Xojo's own, documented in the `xojo` skill's mirror under `references/documentation/topics/build_automation/ide_scripting/`; read `project_commands.md` there for the full vocabulary.

## Agentic Mode does not change the rule

Agentic Mode is in effect when the running IDE is Xojo 2026r3 or later (`xojoctl version`) and the project's `.xojo_project` has `AgenticMode=True`. An older IDE ignores the key. The key records the mode as of the last save, so after the user turns the mode on or off, have them save before you read it.

In this mode the IDE watches the project folder and reloads a changed file by itself. **Reload the file yourself anyway**, with `xojoctl reload --discard --file`, for three reasons, measured on Xojo 2026r4 on macOS:

- **It is late.** A compile sent right after an edit still saw the old code. An explicit reload takes effect before the command returns.
- **It stops.** After any whole-project reload, the IDE reloads nothing by itself until it is relaunched, and it does not say so. The agent server's `ReloadProject`, the same command in an IDE Script, and the IDE's own reload after a manifest edit all have this effect. So does opening a project with `xojoctl open`. Turning the mode off and on again does not bring it back. Xojo 2026r3.1 did not have this problem in the same test.
- **An edit can be missed.** On 2026r3 (build 68087, Windows), one edit in eleven that was followed at once by a save was never picked up.

An explicit item reload worked in every one of those states. It discards what the automatic reload would have discarded anyway: unsaved changes to that item, and nothing else.

Two more behaviors to expect in this mode:

- **A changed manifest or Build Automation file reloads the whole project**, by itself or on request. That discards every unsaved change in the project, and an item that was never saved disappears. The IDE does not prompt, and Undo does not restore the changes. A new modification time alone is enough.
- **A missing file raises a dialog.** When the manifest names a file that is not on disk, the IDE shows a Locate dialog, and no command gets an answer until someone closes it. Write a new item's file before its manifest row.

**Have the user save in the IDE before you edit any project file.** Do not save between a disk edit and its reload.

### Adding an item

On Xojo 2026r4 or later in Agentic Mode, let the IDE add it: `xojoctl agent AddProjectItem 'sourceCode=Class Customer'`. The keywords are `Class`, `Module`, `Window`, `WebPage`, `Screen` and `Container`. The IDE writes the file and the manifest row, and saves the project, so reload your own edits first. Then edit the new file and reload it.

For an item in a folder, for any other kind of item, and in every other case, write the file, then its manifest row, then run `reload --discard --file` on the `.xojo_project`.

## The two silent failure modes

The IDE holds the whole project in memory, and outside Agentic Mode it never watches the disk. Two mistakes therefore fail without any error:

1. **Edit without reload.** You edit a file on disk and run or analyze. The IDE uses its stale in-memory copy, and your change appears to have no effect. Nothing reports the staleness.
2. **Save over disk edits.** You edit a file on disk, then the IDE saves (a `save` command, a build step that saves, or the user pressing Save). The IDE writes its stale in-memory copy over your edit and destroys it. Nothing reports the overwrite.

The rule that prevents both: **after disk edits, reload before anything else touches the project.**

On Xojo 2026r3 or later, the cheap way to follow that rule is a per-item reload of exactly the files you edited (`reload --discard --file ...`, below). It touches nothing else in the project.

Before 2026r3, picking up disk edits always costs a close and a reopen, so the stronger rule applies when the timing is yours to choose: **close the project before you edit on disk.** A closed project has no in-memory copy to go stale or to save over your work. Closing first is the same number of operations, but leaves no window in which the two copies disagree, and no open IDE inviting the user to edit a project you are rewriting underneath. On any release, prefer it for a large restructuring of the project. On Windows, keep another project open while this one is closed, because the IDE quits when its last project closes, or run `xojoctl settings keep-running true` once (see [IDE behavior](ide-behavior.md)). The recipe below is for edits that have already happened while the project was open.

For an analyze checkpoint there is one command that does the whole bracket: `xojoctl analyze --project PATH --discard` closes a stale open copy of PATH, opens it fresh from disk, analyzes, and closes without saving—the project is never open around your edits, only a copy of PATH itself is ever closed, and an exit of 4 means the bracket broke and the project is still open.

## The reload recipe

The agent server and IDE Communicator reload the same way; `result.mechanism` in the JSON and the notes say what happened.

After a batch of disk edits, name every file you changed:

```sh
xojoctl reload --discard --file Utils/Customer.xojo_code --file wnMain.xojo_window
```

On Xojo 2026r3 or later this reloads only those project items, through the IDE Script function `ReloadProjectItem`. It is much faster than reloading the whole project, and it leaves every other item alone. On any release the result lands in the same place as a whole-project reload, so use `--file` whenever you know which files you edited. A plain `xojoctl reload --discard` with no `--file` reloads the whole project.

`--discard` is required for the same reason `close` has it: a reload discards the IDE's unsaved in-memory changes to what it reloads, without prompting. Typing the flag is the confirmation.

How `reload` decides what to do:

- **`--file PATH`** is resolved through the `.xojo_project` manifest on disk to the item's dotted Navigator path: `Utils.Customer` for a class in folder `Utils`, `Tools.Parser` for a class in module `Tools`. Pass the path of the file you edited; it may be relative. A file the manifest does not list is refused with exit 64.
- **`--item NAME`** passes the name straight to `ReloadProjectItem`, which accepts the dotted path or the bare item name without regard to case. Slash-separated paths (`Utils/Customer`) are not found. Both flags repeat, and they can be mixed.
- **External items in XML format are the exception.** `ReloadProjectItem` cannot reload an item made external as `.xojo_xml_code`. It returns False as if the item did not exist, and the IDE keeps its stale copy. When any target is one, `reload` runs one whole-project Reload Project instead, which does pick XML externals up. The `item_reload_full_fallback` note says so.
- **Two items with the same name**, for example in two modules, cannot be told apart by the agent server, which takes the bare name only. `reload` then reloads the whole project, with the reason `ambiguous_name`. IDE Communicator takes the dotted path and has no such limit.
- **`--changed`** runs the IDE's Reload Changed Files. Use it when you do not know which files changed, for example after a branch switch. It needs Xojo 2026r4 and always uses IDE Communicator. An older IDE reloads the whole project.
- **An edited `.xojo_project`** means items may have been added, removed or moved, which only a whole-project reload picks up. Include the manifest in `--file` when you edited it, and `reload` falls back the same way. A `--file` whose item the IDE's copy of the project does not have yet (a new item you added to the manifest) also triggers the fallback.
- **The Build Automation file** also needs a whole-project reload. `ReloadProjectItem` returns False for it.
- **A mistyped `--item`** is an error (exit 64), after the other items were reloaded.
- **Before Xojo 2026r3** neither command exists, and `reload` never sends them. Any `--file` or `--item` reload becomes a whole-project close-and-reopen, with an `item_reload_unsupported` note. An unreadable IDE version is treated the same way.

Through Xojo 2026r2.1 the IDE itself has no reload command, and `OpenFile` on an already-open project does nothing (see [IDE behavior](ide-behavior.md)); on those releases `reload --discard` closes and reopens for you. On Windows the IDE quits when its last project closes, so when the project is the only one open, `reload` holds a placeholder project open across the close and reopen. The manual pair below has no such guard; on Windows use it only while another project is open. By hand:

```sh
xojoctl close --discard
xojoctl open /path/to/Project.xojo_project
```

`--discard` throws away the IDE's unsaved in-memory changes, which after disk edits is exactly what you want: the in-memory copy is stale. But if the user may have real unsaved work open in the IDE, stop and ask before you discard it.

A single IDE Script does the same atomically, reading the path from the IDE itself:

```
Dim path As String = ProjectShellPath
CloseProject(False)
OpenFile(path)
```

`ProjectShellPath` returns the path shell-escaped (`My\ Desktop\ App.xojo_project`); pass it to `OpenFile` unchanged. `CloseProject(False)` discards unsaved changes without a prompt. This atomic script is what `reload --discard` itself sends on pre-2026r3 IDEs. Off macOS, when the project is the only one open, it adds a placeholder project around the close and reopen. It is one script, so no window exists in which the user could bring another project frontmost between the path fetch and the close.

## Editing through IDE Script instead

For code and property changes, `xojoctl script` can edit the in-memory project directly, with no reload cycle:

- **Navigate with `Location`.** `Location = "App.Greet"` selects a method; `Location = "Window1.TestButton.Pressed"` selects a control's event handler. `TypeOfCurrentLocation` reports what is selected. `SelectProjectItem` works only for project items (classes, windows, modules); it returns False for members, so use `Location` for anything inside an item. After a per-item reload, leave folder names out of the path: `Utils.Alpha.Greet` stops resolving to the method until the whole project is reloaded, while `Alpha.Greet` keeps working. Module names are not affected (`Tools.Gamma.Greet`). Observed on Xojo 2026r3.1 on macOS.
- **Read and write source with `Text`.** After setting `Location`, `Text` gets or sets the body of the selected method or event handler (the body only, not the declaration). A write lands in the in-memory project and is saved with the next save.
- **Build multi-line source line by line.** A Xojo string literal cannot span lines: `v = v + "one line" + EndOfLine`, then `Text = v`. Double the quotation marks to embed one: `"Print ""hi"""`.
- **Set framework properties with `PropertyValue`.** `PropertyValue("Window1.Title") = "New Title"` works on framework-defined properties of project items.
- **Create items with `DoCommand`.** `DoCommand("NewClass")` adds Class1 to the project; `ChangeDeclaration` renames and retypes the current method or property. `DoCommand` also drives debugger stepping (`StepOver`, `StepInto`, `StepOut`, `Resume`, `Pause`).
- **List items with `SubLocations`.** `SubLocations("")` returns the top-level project items tab-delimited. It descends only into modules and folders: it returns nothing for a class or a window.

The safety rules of [Security](security.md) apply doubly here: a generated script that writes source code into the project is a generated program.

## What only disk edits can do

Window structure is not script-editable: no command places or removes a control, `SubLocations` does not list a window's controls, and `Text` returns nothing for a window itself. To add or rearrange controls, close the project, edit the `.xojo_window` file on disk following the `xojo` skill's `references/xojo-file-formats/`, then reopen—or reload, if the edits already happened while the project was open. On 2026r3, `reload --discard --file` on the `.xojo_window` file reloads just that window. This was verified with a changed window property and with a control added and removed. Never invent or renumber the `&h` item IDs in project files; other files reference them. The `xojo-lint` skill validates the result before the IDE sees it.

## Verifying a save

`DoCommand("SaveFile")` reports nothing. To confirm a save happened, compare the modification time of the edited project file before and after, and allow the IDE a moment to write.

## Seeing what a running or built app did

- `System.DebugLog` lands in the macOS unified log, in both debug runs and built apps. A debug run's process is the app name plus `.debug`. Read it back with `/usr/bin/log show --last 2m --predicate 'process == "My Desktop App.debug"'` — spell out `/usr/bin/log`, because zsh has a `log` builtin that shadows it and silently returns nothing. The IDE's own Messages panel shows the same output.
- `App.UnhandledException` fires in debug runs and in built apps. A built app that crashes is invisible unless that handler writes somewhere durable, so install one that logs to a file when the user needs crash evidence from a built app.
- Prefer `System.DebugLog` over `MessageBox` for tracing: a message box blocks the UI and fires once per iteration.
