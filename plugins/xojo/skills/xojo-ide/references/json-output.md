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

## Three fields that need explaining

The IDE's own shapes are awkward, so `xojoctl` normalizes them.

- **`location` is always a string, or null.** The IDE sends a string inside `buildError` but a `{column, line}` object inside `scriptError`. Any column is moved into `column`.
- **`line` comes from the human `position` string.** It is null when `xojoctl` cannot establish it. It is never 0 and never a guess. `line_source` records where the number came from.
- **`source_is_span` marks `source` as the exact region the IDE highlights.** That region can be incomplete on purpose. Note the unclosed parenthesis in the example above. Use it to draw a caret. Do not parse it.

## `result` fields commands add

- **`analyze --project` adds `result.session`**: `{project, was_open, closed}`, plus `open_issues: true` when the project loaded with non-fatal complaints. `closed: false` means the bracketed session left the project open in the IDE — every such document also carries a `session_not_closed` note, and a clean analyze is promoted to exit 4. Do not edit project files on disk while `closed` is `false`.
- **`reload` adds `result.mechanism`** and a few related fields.
  - `result.mechanism` is one of three values:
    - `"reload_project_item"`: Xojo 2026r3's `ReloadProjectItem` reloaded just the named items.
    - `"reload_project"`: 2026r3's Reload Project reloaded the whole project.
    - `"close_and_reopen"`: the pre-2026r3 fallback.
  - `result.path` is the front project's path.
  - `result.scope` is `"item"` when you passed `--file` or `--item`, and `"project"` otherwise.
  - `result.items` lists one `{item, file, xml_external, manifest, reloaded}` per target. `item` is the dotted Navigator path that was sent, and `result.item` repeats the first one.
  - Three notes explain a reload that did more than you asked for:
    - **`item_reload_unsupported`**: the IDE is older than 2026r3, so the whole project was reloaded. It carries `ide_version`.
    - **`item_reload_full_fallback`**: some target could not be reloaded on its own, so the whole project was. Its `targets[].reason` gives why: `xml_external`, `manifest` (the `.xojo_project` was among the files), or `not_in_ide` (the manifest on disk names an item the IDE's copy does not have yet).
    - **`reload_keeper_project`**: the fallback held a placeholder project open, because the IDE quits when its last project closes.
  - A Reload Project on a project saved by an older IDE comes back as `outcome: "open_errors"` with exit 0 and an `IDE Version Conflict` warning in `diagnostics`. This is the same result `open` gives for that project.
- **`agentic` adds `result.state`** and the fields that explain it.
  - `result.state` is `"on"` or `"off"`, the front project's Agentic Mode after the command. `result.state_source` is `"agent_files"`: the IDE has no getter, so the state is read from whether turning it on wrote the agent files.
  - `result.requested` is `"on"`, `"off"`, or `"toggle"`.
  - `result.toggles` counts the toggles sent: 1, or 2 when the first went the wrong way.
  - `result.path` is the front project's full path.
  - `result.files` lists every agent file the IDE wrote, as `{name, path, existed, action}`. `action` is one of five values:
    - `"restored"`: the IDE overwrote the file and `xojoctl` put the original back.
    - `"unchanged"`: the IDE rewrote the file with the content it already had.
    - `"created"`: the file did not exist before; the IDE's version is left in place.
    - `"kept_xojo_version"`: `--keep-agent-files` left the IDE's version over the original.
    - `"restore_failed"`: the original could not be written back. The entry adds `backup`, the path of a copy in the temp folder, and `error`, and the command fails.
  - Five notes can accompany it:
    - **`agentic_per_project`**: always given; the mode covers the front project only.
    - **`agentic_toggled_twice`**: the first toggle went away from the requested state.
    - **`agentic_files_restored`**, **`agentic_files_created`**, and **`agentic_files_kept`**: what happened to the agent files. Each carries `files`, a list of names.
  - A toggle the IDE refuses comes back with `outcome: "script_error"`, exit 5, and `error.code: "agentic_refused"`. The usual cause is Enable AI Features being off. The state is unchanged.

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
| 5 | The IDE rejected the script `xojoctl` sent. This is a bug in `xojoctl`, except for `agentic`, where the IDE refused the toggle (`error.code: "agentic_refused"`) |
| 6 | No project is open. The IDE answered, but there is nothing to act on |
| 64 | You used a flag or value the tool does not accept, or asked this IDE for something its version cannot do |
| 130 | Interrupted (Ctrl-C) before the command finished; the IDE may still be working on it |

Warnings alone exit 0. Pass `-W` or `--warnings-as-errors` to make them exit 1.

Dropped messages never change the exit code. They appear as a `result_incomplete` note and as `raw.truncated: true`, so a weakened verdict is flagged instead of passing silently.
