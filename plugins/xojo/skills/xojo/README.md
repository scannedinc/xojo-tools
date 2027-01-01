# Agent Skill: xojo

This skill gives an AI agent a local, searchable copy of the official [Xojo documentation](https://documentation.xojo.com). The agent greps two index files to find any class, property, method, event, or deprecation, then reads only the one Markdown page it needs. The skill also documents the Xojo project file formats and the rules for writing Xojo code.

## Layout

| Folder | Contents |
| --- | --- |
| `assets/documentation.xojo.com/` | The downloaded mirror. `sync` writes here. |
| `assets/XojoProjectFormatReference/` | Xojo's own [sample projects](https://github.com/xojo/XojoProjectFormatReference) in text format, with their MIT license. `sync` writes here. |
| `references/documentation/` | The documentation as Markdown, plus the `classes.tsv` and `members.tsv` indexes. `build` writes here. |
| `references/xojo-file-formats/` | A reference for each `.xojo_*` file format in a text project. |
| `references/projects/` | Blank starter projects for each project type, with Agentic Mode on and Xojo's default analysis warnings. |
| `scripts/` | The tools that download, convert, and check. |

## Getting the documentation

The mirror and the generated Markdown are not committed, because both are generated and together they are large. The agent bootstraps them on first use and refreshes them about once a week; `SKILL.md` carries those instructions. To do it by hand:

```sh
python3 scripts/docs.py sync     # download the documentation and samples -> assets/
python3 scripts/docs.py build    # convert the documentation              -> references/
```

`sync` downloads the archive that Xojo publishes for each documentation build (about 180 MB) and imports the pieces it needs. On later runs it replays the archive's `ETag` and `Last-Modified` as a conditional request, so a re-sync is a few small requests and a no-op until the archive changes upstream. A successful sync records its time and release in `assets/documentation.xojo.com/sync-state.json`, which is what the weekly check reads.

`sync` then downloads Xojo's sample projects from GitHub, a small archive, when they have changed. The agent searches them for working examples of controls and project files. If GitHub cannot be reached, `sync` prints a warning and keeps the earlier copy, and the exit code still reports only the documentation. Each update replaces the whole folder, so do not keep your own files in it.

`build` converts the mirror into Markdown and the two indexes. It runs locally and takes a few seconds. A repeat `build` does nothing until the mirror, the deprecation overrides, or the converter changes; `references/documentation/build-state.json` records what the last build read and which pages it wrote. If one of those pages or an index is missing, `build` runs again.

The scripts use only the Python standard library and run on Python 3.9 or later.

### `sync` flags

| Flag | Meaning |
| --- | --- |
| `PATH` (positional) | Where to download the documentation. Default: `assets/documentation.xojo.com/`. With a `PATH`, `sync` does not download the sample projects |
| `--live-site` | After the archive, also fetch every page from the live site with conditional requests. This finds pages that changed after the archive was built, and it is slow: several minutes. |
| `--force-archive` | Download the documentation and the sample projects even when they are unchanged |
| `--archive-release YEARrN` | Import a specific release, for example `2026r1` |
| `--timeout SECONDS` | Per-request timeout |
| `--delay SECONDS` | With `--live-site`: minimum wait between page requests |
| `--retries N` | With `--live-site`: retries per page on network errors, 429, and 5xx |
| `--abort-after N` | With `--live-site`: stop after `N` pages in a row fail every retry |

When the archive host is unreachable and no usable mirror exists yet, `sync` bootstraps from the live site instead. Every response's validators land in `requests.tsv` beside the mirror, so an interrupted or failed sync resumes where it stopped. Exit codes: `0` clean, `1` finished with failures, `2` aborted, `130` interrupted.

### `build` flags

| Flag | Meaning |
| --- | --- |
| `PATH` (positional) | Where to write. Default: `references/documentation/`. `build` deletes only pages that an earlier `build` wrote there |
| `--source PATH` | The mirror to read. Default: `assets/documentation.xojo.com/` |
| `--force` | Rebuild even when the output is already current |
| `--include-all` | Also convert the pages excluded by default |

`build` skips a handful of pages that add no reference material: Spanish translations of existing English pages, license boilerplate, drafts, and the site's own service pages. No API page is affected.

## The indexes

`classes.tsv` has one row per documentation page: name, kind, flags, deprecation release, replacement, note, member count, path, and a one-line summary. `members.tsv` has one row per property, method, event, constant, enumeration, enumeration value, and delegate: name, kind, signature, flags, deprecation release, replacement, note, and path. Both are tab-separated so one `grep` finds any symbol without parsing; `SKILL.md` teaches the agent the exact recipes.

A member with several signatures has one row per signature. Names that only Xojo's own list of deprecations still has are indexed from that list.

`scripts/member-additions.tsv` holds the few members that a page has only in a sentence or a summary table.

`scripts/documentation-corrections.tsv` and `scripts/signature-corrections.tsv` hold names and signatures that the documentation gets wrong. Each was checked against Xojo 2026r4, by compiling it or by reading the framework's own declaration. The index uses the right form, and `note` says what the documentation has. When Xojo fixes a page, its entry stops matching, `test_index_coverage.py` fails, and the entry can be removed.

Every page becomes two Markdown files: a small one with the description, summary tables, and enumerations, and a large `*.members.md` one with the full description of every member. The tree mirrors the site's own layout, so a local path maps to a public URL.

`requests.tsv` is the sync manifest, not a lookup table. It records each response's `ETag` and `Last-Modified`, keyed by the percent-encoded URL, and lives inside the mirror so it travels and resets with the mirror it describes.

## Progress

The slow stages draw an in-place progress bar on a terminal. Through a pipe, which is how an agent runs these scripts, there is no bar: the same code prints one plain line for every few percent of progress, so the output stays short and readable. Set `XOJO_DOCS_COLOR=always` to keep color through a pipe, or `NO_COLOR` to remove it everywhere.

## Checking Xojo source for deprecated APIs

`scripts/check-deprecated.py` reads the indexes and reports the API 1.0 symbols a source file still uses, with what replaced each one:

```console
$ python3 scripts/check-deprecated.py ~/Projects/MyApp/Window1.xojo_code
Window1.xojo_code: 4 deprecated API(s)
  project targets 2026r2
  line 12: ListBox.ListCount -> DesktopListBox.RowCount  [2019r2]
  line 13: InStr -> String.IndexOf  [2019r2]
      INDEX BASE AND SENTINEL CHANGED. InStr returns a one-based position and 0
      when not found; IndexOf returns a zero-based position and -1 when not found.
```

It reads `OrigIDEVersion` from the enclosing `.xojo_project` to learn which release the project targets, and it marks anything deprecated after that release. To avoid false positives, it drops constant, note, and enum blocks whole, strips string literals and comments, and only matches a symbol where the syntax makes it an API reference.

The script works with any coding agent that supports Agent Skills. The `--hook` mode is for Claude Code, whose hooks feature runs a command after each edit: the script reads the hook payload on stdin and checks the edited file. Agents without that feature, Codex included, use the command-line form above. Add the hook to a Xojo project's `.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 /path/to/the/xojo/skill/scripts/check-deprecated.py --hook"
          }
        ]
      }
    ]
  }
}
```

Substitute the real location of the skill. With the plugin installed in Claude Code, that is `~/.claude/plugins/cache/xojo-tools/xojo/<version>/skills/xojo/`.

A hook fires on its event whether or not the skill is loaded. This one exits immediately on any file that is not Xojo source, so it is cheap when it does not apply.
