# Agent Skill: xojo-mbs

This skill gives an AI agent a local, searchable copy of the documentation of the indispensable [MBS Xojo Plugins](https://www.monkeybreadsoftware.net) by Monkeybread Software. The agent greps a few index files to find any class, member, global function, topic, or plugin, then reads only the one Markdown page it needs. It complements the `xojo` skill, which covers Xojo itself.

A Xojo developer may or may not own these plugins, so the skill tells the agent to use them only where they already are: when the project's source uses MBS identifiers, when you name the plugins, or when the plugin files sit in Xojo's Plugins folder. The agent does not add an MBS dependency to a project that has none unless you ask.

## Layout

| Folder | Contents |
| --- | --- |
| `assets/monkeybreadsoftware.de/` | The downloaded documentation archive and `sync-state.json`. `sync` writes here. |
| `references/documentation/` | The documentation as Markdown, plus the tab-separated indexes. `build` writes here. |
| `scripts/` | The tools that download, convert, and test. |

## Getting the documentation

The archive and the generated Markdown are not committed, because both are generated and together they are large. The agent bootstraps them on first use and checks for a new release about once a week; `SKILL.md` carries those instructions. To do it by hand:

```sh
python3 scripts/mbsdocs.py sync     # download the newest archive -> assets/
python3 scripts/mbsdocs.py build    # convert it                  -> references/
```

Monkeybread Software publishes the documentation of each release as one zip file in a plain directory listing. `sync` reads that listing, picks the archive with the largest release number, and downloads it only when it is newer than the one on disk. The documentation of a release does not change after it ships, so there is nothing to revalidate: a repeat `sync` is one small request, and it records the time of the check in `assets/monkeybreadsoftware.de/sync-state.json`, which is what the weekly check reads. A new release replaces the previous archive. When a downloaded archive turns out to be unusable, `sync` deletes it, keeps the previous archive, and still records the check, so the weekly gate waits a week before downloading it again; with no previous archive, nothing is recorded and the next run retries.

`build` reads the pages straight out of the zip and writes the Markdown and the indexes. It runs locally and takes under a minute. A repeat `build` does nothing until the archive or the converter changes; `references/documentation/build-state.json` records what the last build read and which pages it wrote. If one of those pages or an index is missing, `build` runs again. The output is about a hundred megabytes; `--no-examples` leaves out the example project listings, which are the largest part after the class pages.

The scripts use only the Python standard library and run on Python 3.9 or later.

### `sync` flags

| Flag | Meaning |
| --- | --- |
| `PATH` (positional) | Where to download. Default: `assets/monkeybreadsoftware.de/` |
| `--force` | Download the listing's newest archive even when it is already on disk. Any other archive in the folder is removed afterwards, a newer one you placed by hand included; use `--release` to pin one |
| `--release NNN` | Download a specific release by archive number, for example `263` for version 26.3 |
| `--timeout SECONDS` | Per-request timeout |

Exit codes: `0` current, `1` the listing or the download failed, `130` interrupted. When the listing is unreachable and an archive is already on disk, `sync` leaves it alone and exits `1`; a `build` that follows finds the same archive and the existing output stays as it is.

### `build` flags

| Flag | Meaning |
| --- | --- |
| `PATH` (positional) | Where to write. Default: `references/documentation/`. `build` deletes only pages that an earlier `build` wrote there |
| `--source PATH` | The folder holding the archive. Default: `assets/monkeybreadsoftware.de/` |
| `--force` | Rebuild even when the output is already current |
| `--no-examples` | Leave out the example project listings |
| `--jobs N` | Convert the classes and examples in `N` processes. Default: one per CPU. `1` converts them one after another, which is also what happens where processes cannot be forked (Windows) |

## The indexes

`classes.tsv` has one row per class, control, module, or interface: name, kind, topic, plugin, version added, platforms, targets, flags, deprecation replacement, superclass, member count, path, source page, and a one-line summary. `members.tsv` has one row per property, method, event, delegate, constant, and global function, with the same descriptive columns plus the signature. `topics.tsv`, `plugins.tsv`, `faq.tsv`, and `examples.tsv` index the smaller page families. All are tab-separated so one `grep` finds any symbol without parsing; `SKILL.md` teaches the agent the exact recipes.

Every class becomes two Markdown files: a small one with the description and a summary table per member kind, and a large `*.members.md` one with the full description of every member, merged from the several pages the site spreads them over. Every page starts with YAML frontmatter that states the item's kind, topic, plugin, version added, platforms, targets, flags, source page, and public URL, and each member's entry repeats those facts on one labeled line, so a page read alone carries its context. The `source` column keeps the original page name and anchor, so a local row maps to a public URL.

## Progress

The slow stages draw an in-place progress bar on a terminal. Through a pipe, which is how an agent runs these scripts, there is no bar: the same code prints one plain line for every few percent of progress, so the output stays short and readable. Set `XOJO_DOCS_COLOR=always` to keep color through a pipe, or `NO_COLOR` to remove it everywhere.

## Not a Monkeybread Software product

The MBS Xojo Plugins are a product of Christian Schmitz Software GmbH, Nickenich, Germany. "Monkeybread Software" is a registered trademark of Christian Schmitz, and "MBS" and the plugin names appear here only to identify the software this skill documents. Christian Schmitz Software GmbH did not produce, review, or endorse this software, and this software has no affiliation with it. The documentation itself is not redistributed here: the skill downloads it from the publisher on first use and converts it locally.
