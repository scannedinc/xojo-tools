# JSON output

Pass `--json` to any command. `xojoctl` then writes exactly one JSON document to stdout. It does this always, including when the connection fails, when the command times out, and when you mistype a flag. A consuming script never has to ask whether it got JSON or an error.

All progress text and advisory notes go to stderr. Your parser only ever sees the document.

`--help` and `--version` are the exceptions. They are requests for text, not commands against the IDE, so they print text and exit 0 even alongside `--json`.

```sh
xojoctl analyze --json | jq '.diagnostics[] | select(.severity=="error")'
```

## The document

```json
{
  "schema_version": 1,
  "ok": false,
  "outcome": "project_errors",
  "exit_code": 1,
  "summary": "1 error, 2 warnings",
  "counts": { "errors": 1, "warnings": 2, "script_errors": 0, "open_errors": 0 },
  "diagnostics": [
    {
      "id": "d1",
      "severity": "warning",
      "kind": "project",
      "type": "Code",
      "message": "Left is deprecated.  You should use String.Left instead",
      "location": "Window1.Opening",
      "position": "Window1.Opening, line 1",
      "line": 1,
      "line_source": "position",
      "source": "left(\"asdfsa\", 1",
      "source_is_span": true,
      "span": { "code": "s = left(\"asdfsa\", 1)", "start": 4, "length": 16 },
      "origin": "buildError.warnings[0]",
      "raw": { }
    }
  ],
  "notes": [ ],
  "error": null,
  "raw": { "messages": [ ], "dropped": 0, "truncated": false }
}
```

## Stability

`schema_version` increases only when something breaks. New fields, new `notes[].code` values and new `outcome` values arrive without an increase.

Branch on `ok` and `exit_code`. Treat an `outcome` you do not recognize, together with `ok: false`, as a failure.

Everything under `raw` is outside this promise. It is whatever the IDE said, kept exactly, so nothing is lost if Xojo changes its shapes between versions. Pass `--no-raw` to leave it out.

## Four fields that need explaining

The IDE's own shapes are awkward, so `xojoctl` normalizes them.

- **`location` is always a string, or null.** The IDE sends a string inside `buildError` but a `{column, line}` object inside `scriptError`. Any column is moved into `column`.
- **`line` comes from the human `position` string.** It is null when `xojoctl` cannot establish it. It is never 0 and never a guess. `line_source` records where the number came from.
- **`source_is_span` marks `source` as the exact region the IDE highlights.** That region can be incomplete on purpose. Note the unclosed parenthesis in the example above. Use it to draw a caret. Do not parse it.
- **`span` says where in its line that region is**, or is null. `code` is the line as Xojo read it, without its indentation. `start` counts from 0 in characters, and `length` is in characters too. A region can cover a whole statement, not only the name in the message, and `code` can differ from the line on disk if the file changed since. It needs Xojo 2026r4 and a project in Agentic Mode, and comes from `XojoCompileErrors.json`, which `analyze --project PATH --discard` and an `analyze` over the agent server both read and delete. Xojo itself counts UTF-8 bytes there and gives the start of a line as -1; `xojoctl` corrects both.

## Which channel answered

`connection.transport` is `"agent_server"` when the agent server answered, and `"unix"` or `"tcp"` for IDE Communicator. `raw.messages` then holds each HTTP reply, with `channel: "agent"`.

## What `result` adds for some commands

- **`analyze --project PATH --discard` adds `result.session`**: `{project, was_open, closed}`, plus `open_issues: true` when the project loaded with non-fatal complaints. `closed: false` means the bracketed session left the project open in the IDE — every such document also carries a `session_not_closed` note, and a clean analyze is promoted to exit 4. Do not edit project files on disk while `closed` is `false`.
- **`--all-warnings` adds `result.warnings`**: `{restored, backup}`. `restored: false` means the project may still be open with every warning on. `backup` is then the path of the file with the project's own settings, and a `warnings_not_restored` note says how to restore them. `session.reopened` appears when the project was open before: `true` once it is open again, or `false` with a `project_not_reopened` note.
- **`reload` adds `result.mechanism`** and a few related fields.
  - `result.mechanism` is one of four values:
    - `"reload_project_item"`: Xojo 2026r3's `ReloadProjectItem` reloaded just the named items.
    - `"reload_project"`: 2026r3's Reload Project reloaded the whole project.
    - `"close_and_reopen"`: the pre-2026r3 fallback.
    - `"reload_changed_files"`: 2026r4's Reload Changed Files, for `--changed`.
  - `result.path` is the front project's path.
  - `result.scope` is `"item"` when you passed `--file` or `--item`, and `"project"` otherwise.
  - `result.items` lists one `{item, file, xml_external, manifest, reloaded}` per target. `item` is the dotted Navigator path that was sent, and `result.item` repeats the first one.
  - Four notes explain a reload that did more than you asked for:
    - **`item_reload_unsupported`**: the IDE is older than 2026r3, so the whole project was reloaded. It carries `ide_version`.
    - **`item_reload_full_fallback`**: some target could not be reloaded on its own, so the whole project was. Its `targets[].reason` gives why: `xml_external`, `manifest` (the `.xojo_project` was among the files), `build_automation` (the Build Automation file), `ambiguous_name` (two items share the name, and the agent server takes no path), or `not_in_ide` (the manifest on disk names an item the IDE's copy does not have yet). `targets[].error` holds the agent server's own words, when it gave any. Over the agent server, only an item the IDE does not have falls back this way. A file it cannot read is an error.
    - **`changed_reload_unsupported`**: `--changed` on an IDE older than 2026r4 reloaded the whole project. It carries `ide_version`.
    - **`reload_keeper_project`**: the fallback held a placeholder project open, because the IDE quits when its last project closes.
  - A Reload Project on a project saved by an older IDE comes back as `outcome: "open_errors"` with exit 0 and an `IDE Version Conflict` warning in `diagnostics`. This is the same result `open` gives for that project.

- **`run` over the agent server adds `result.stopped_by` and `result.stack`** when the app stopped in the debugger, with `outcome: "stopped_in_debugger"`. A stop at a breakpoint exits 0, and one at an exception exits 1. A failed compile gives `project_errors` with the diagnostics.
- **The `ide_quit` note** on `close` or `analyze --project PATH --discard` means the project closed and Xojo then quit, on Windows. Start Xojo again before the next command.
- **`settings` adds `result.settings`**, which maps each setting's name to its value: `{"keep-running": true}`. The value is null when Xojo has never saved the setting. A change also adds `previous` and `changed`.
- **`agent` puts the server's answer in `result.message` and `result.result`**, or the list in `result.commands`.

## What `error` means

`error` stays null when your project has errors. `error` means `xojoctl` failed to get an answer at all. Project diagnostics **are** an answer.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success, including warnings with no errors |
| 1 | The project failed. Errors were reported, or warnings under `-W`, or a `missingFiles` configuration problem, or an empty response that did nothing |
| 2 | Could not connect, or the connection or protocol failed part way through |
| 3 | Timed out waiting for a reply |
| 4 | The result is incomplete. The reply could not be interpreted, a build's completion went unconfirmed, or a bracketed `analyze --project` session could not close the project after an otherwise clean analyze — in that case the diagnostics are complete and `result.session.closed` is `false` |
| 5 | The IDE rejected the script `xojoctl` sent. This is a bug in `xojoctl` |
| 6 | No project is open, or not the one you mean. The IDE answered, but there is nothing to act on |
| 64 | You used a flag or value the tool does not accept, or asked this IDE for something its version cannot do |
| 130 | Interrupted (Ctrl-C) before the command finished; the IDE may still be working on it |

Warnings alone exit 0. Pass `-W` or `--warnings-as-errors` to make them exit 1.

Dropped messages never change the exit code. They appear as a `result_incomplete` note and as `raw.truncated: true`, so a weakened verdict is flagged instead of passing silently.
