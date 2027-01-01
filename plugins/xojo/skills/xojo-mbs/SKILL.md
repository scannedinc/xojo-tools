---
name: xojo-mbs
description: >-
  Look up the MBS Xojo Plugins from Monkeybread Software in a local copy of
  their documentation. Use only when the plugins are already in play: the
  project's source uses identifiers ending in "MBS" (CURLSMBS, DynaPDFMBS,
  SQLDatabaseMBS, NSWindowMBS, FolderItem.AbsolutePathMBS), the user names
  MBS or Monkeybread, or MBS plugin files sit in Xojo's Plugins folder.
  Then use it before calling any such symbol, to confirm it exists, get its
  signature, learn which plugin and platforms it needs, and check whether
  it is deprecated and what replaced it. Also for what an MBS plugin offers,
  which plugin a class lives in, which classes cover PDF, charts, SQL,
  barcodes, CURL, Cocoa, or Windows APIs, and the example projects and FAQ.
  A developer may not own these plugins: never add MBS to a project that
  has none unless the user asks. Do not answer from memory; the plugins
  change every release. Xojo itself is covered by the xojo skill.
disable-model-invocation: false
---

# MBS Xojo Plugins documentation

This skill is a local copy of the documentation that ships with the MBS Xojo Plugins, converted to Markdown, with tab-separated indexes. The public site is <https://www.monkeybreadsoftware.net>.

The MBS Xojo Plugins are a product of Christian Schmitz Software GmbH, Nickenich, Germany, and "Monkeybread Software" is a registered trademark of Christian Schmitz. The names appear here only to identify the software this skill documents. This skill was not produced, reviewed, or endorsed by Christian Schmitz Software GmbH and has no affiliation with it. The documentation itself is not redistributed; the skill downloads it from the publisher on first use and converts it locally.

**Every path below is relative to this skill's folder—the folder that holds this SKILL.md—not to the project you work in.** Run the commands from that folder, or prefix each path with its location.

**Look facts up. Do not recall them.** The plugins expose tens of thousands of members that change every release, so a recalled signature is often wrong. The indexes below give the exact signature, the plugin, the platforms, and the replacement for a deprecated member.

## Only where the plugins already are

A Xojo developer may or may not own the MBS plugins, and a project that uses even one plugin class compiles only on machines that have that plugin installed. **Never introduce an MBS dependency into a project that has none unless the user asks for it.** Before writing the first MBS call, confirm the plugins are in play by at least one of these:

- The project's source already uses identifiers ending in `MBS`. In a text-format project this finds them: `grep -rlE '[A-Za-z0-9_]+MBS\b' /path/to/project`.
- The user named the plugins, Monkeybread Software, or one of the products, such as DynaPDF or ChartDirector.
- MBS plugin files exist in the Plugins folder beside the Xojo application, or in a subfolder of it, named like `MBS Xojo Main Plugin.xojo_plugin`. Each installed Xojo version has its own Plugins folder, and the version part of the folder name varies (`Xojo 2026r2`, `xojo2026r2.1_arm64`), so search with a wildcard:

  ```sh
  find /Applications -maxdepth 6 -name 'MBS*.xojo_plugin' 2>/dev/null | head        # macOS
  find /opt/xojo -maxdepth 4 -name 'MBS*.xojo_plugin' 2>/dev/null | head            # Linux, e.g. /opt/xojo/xojo2026r2.1_arm64/Plugins
  Get-ChildItem 'C:\Program Files\Xojo\*\Plugins' -Recurse -Filter 'MBS*.xojo_plugin'   # Windows, e.g. C:\Program Files\Xojo\Xojo 2026r2\Plugins
  ```

  When several Xojo versions are installed, the one the project builds with is what counts; ask when it is not clear which that is.

When none of these hold and the task would need a plugin, do the work with Xojo's own classes where they suffice. When it is unclear whether the user wants the plugins involved, for example because the plugin files are installed but the project does not use them yet, or the task is far easier with a plugin, just ask whether they want to use the MBS plugins for it.

## First use and refresh

The documentation is generated, not committed, so a fresh install has no `references/documentation/` folder. Before the first lookup, and about once a week after that, run this from the skill root:

```sh
(find assets/monkeybreadsoftware.de/sync-state.json -mtime -7 2>/dev/null | grep -q . \
  || python3 scripts/mbsdocs.py sync); synced=$?
python3 scripts/mbsdocs.py build && (exit $synced)
```

The `find` test passes when the last check is less than a week old, and then `sync` is skipped. A check counts when the newest archive is on disk, and also when a newer one was downloaded but unusable while an older archive still serves; a fresh install with no archive retries on every run. Otherwise `sync` reads the publisher's download listing and downloads the newest documentation archive only when it is newer than the one on disk. `build` always runs: it converts the archive, or does nothing when the output is already current, so an interrupted or failed build is finished on the next run. The command fails when either step fails. If the network is unavailable and `references/documentation/` exists, continue with the local copy and tell the user it may be stale. `references/documentation/build-state.json` records which plugin version the copy describes.

## Start here

The skill has two main tab-separated files. Each file has one row per item. Grep the files.

| File | One row per | Columns |
| --- | --- | --- |
| `references/documentation/classes.tsv` | class, control, module, interface | `name  kind  topic  plugin  since  platforms  targets  flags  replacement  superclass  members  path  source  summary` |
| `references/documentation/members.tsv` | property, method, event, delegate, constant, global function | `name  kind  signature  topic  plugin  since  platforms  targets  flags  replacement  path  source  summary` |

Column values:

- `kind` in `classes.tsv` is `class`, `control`, `module`, or `interface`. In `members.tsv` it is `property`, `method`, `event`, `delegate`, `constant`, or `global`. A global function has no class prefix in `name`.
- `topic` is the documentation's own grouping, such as `DynaPDF`, `CURL`, or `Cocoa Controls`. `plugin` is the plugin file that provides the item, such as `MBS MacCocoa Plugin`.
- `since` is the plugin version that added the item, for example `15.0`.
- `platforms` is a string of letters: `M` macOS, `W` Windows, `L` Linux, `I` iOS. `targets` is the documentation's own wording: `All`, `Desktop only`, `Desktop, Console & Web`, `Desktop & iOS`, `iOS only`, and a few more.
- `flags` is a comma-separated list. On classes: `deprecated`, `abstract` (the documentation says you cannot create an instance with `New`), `console-unsafe` (the documentation lists the class as not console safe), `extension` (a Xojo class that MBS adds members to, such as `FolderItem`). On members: `deprecated`, `private`, `read-only`, `shared`, `extension`.
- `replacement` holds the replacement named by the deprecation notice, as text. Where the notice says only "the non ANSI function", it names that function.
- `summary` is the first sentence of the description. For a constant without one, it is the heading above its group, such as `Flash Modes`.
- `source` is the original page and anchor, which is also how to cite the public site (see below).

Three smaller indexes give the segmentation: `topics.tsv` (`name  classes  functions  path  source  summary`), `plugins.tsv` (`name  platforms  parts  path  source`), and `faq.tsv` (`question  section  path  source`). `examples.tsv` (`name  plugins  modified  path  source`) lists the shipped example projects.

## Recipes

Does this symbol exist, and what is its signature?

```
grep -i '^CURLSMBS\.OptionURL' references/documentation/members.tsv
```

Everything a class offers, or only its events:

```
grep -i '^DynaPDFMBS\.' references/documentation/members.tsv
awk -F'\t' '$1 ~ /^CURLSMBS\./ && $2=="event"' references/documentation/members.tsv
```

A class also has the members of its superclasses, and each member is indexed only under the class that declares it. When a member seems to be missing, look up the `superclass` column of `classes.tsv` and search there, up the whole chain.

Which classes have a given member (`awk`, because the stock macOS `grep` has no `-P`):

```
awk -F'\t' 'tolower($1) ~ /^[a-z0-9_]+\.render$/' references/documentation/members.tsv
```

Find a class when you do not know the exact name, or every class in a topic or a plugin:

```
grep -i 'barcode' references/documentation/classes.tsv | cut -f1,2,3,4
awk -F'\t' '$3=="DynaPDF"' references/documentation/classes.tsv | cut -f1,8
awk -F'\t' '$4=="MBS SQL Plugin"' references/documentation/classes.tsv | cut -f1
```

Is this API current, and if not, what replaced it? Everything that works on Linux? Everything added in one version?

```
awk -F'\t' '$9 ~ /deprecated/' references/documentation/members.tsv | cut -f1,10
awk -F'\t' '$6 ~ /L/' references/documentation/classes.tsv | cut -f1
awk -F'\t' '$6=="26.3"' references/documentation/members.tsv | cut -f1
```

Which plugin does a class need, and what else is in that plugin?

```
grep -i '^NSWindowMBS\b' references/documentation/classes.tsv | cut -f4
cat references/documentation/plugins/mbsmacbaseplugin.md
```

An example project that uses a class: the class page ends with "Some examples using this class", and `examples.tsv` lists every project with the plugins it needs.

## Reading a page

The `path` column points at the file, relative to `references/documentation/`: prefix it with that folder. Every page starts with YAML frontmatter that names the item and its kind, topic, plugin, version added (`since`), platforms, targets, flags, deprecation replacement, superclass, member count, source page, and public URL, so a page read on its own carries its facts. Each class has two files:

- `<class>.md` — the description, example code, and a table per member kind with one-line summaries. Read this file to learn what a class offers.
- `<class>.members.md` — the full description of each member: its signature, a labeled line with its topic, plugin, version added, platforms, targets, and flags, then the deprecation notice, description, example, and cross-references. Read this file for one specific member. This file is much larger.

Open the small file first. Member anchors match the `path` fragment, so `classes/curlsmbs.members.md#curl-curlsmbs-method-a1` lands on that member; grep for the anchor id.

Other folders: `controls/`, `modules/`, and `interfaces/` hold the same two files for those kinds. `globals/` has one file per global function, with one section per overload. `topics/` gives each topic's description and everything in it. `plugins/` gives each plugin's parts, with console safety and the classes of each part. `faq/` and `examples/` hold the FAQ entries and the source listings of the shipped example projects. `release-notes.md` is the version history.

## Citing the public page

Every page exists online, and each page's frontmatter carries its `url`. The `source` column of the indexes is the original page name and anchor; replace `.html` with `.shtml` and prefix the site:

```
class-curlsmbs.html                    → https://www.monkeybreadsoftware.net/class-curlsmbs.shtml
curl-curlsmbs-method.html#a1           → https://www.monkeybreadsoftware.net/curl-curlsmbs-method.shtml#a1
topic-dynapdf.html                     → https://www.monkeybreadsoftware.net/topic-dynapdf.shtml
```

## Deprecation

`flags` contains `deprecated` for an item the documentation marks deprecated, and `replacement` gives what the notice says to use instead. A whole deprecated class carries the flag on its `classes.tsv` row; each deprecated member carries it on its own row. The `since` column is the version that added the item, not the one that deprecated it: the documentation does not record that.

## Writing code that uses the plugins

- **Every MBS identifier ends in `MBS`.** That suffix is how a reader tells plugin classes from Xojo's own. Use the casing the index records.
- **Check the plugin and the platforms.** A class exists only when its plugin file is installed in Xojo's Plugins folder, and many classes are for one platform. The `plugin` and `platforms` columns say which; guard platform-specific code with `#If TargetMacOS` and its siblings.
- **Check `targets` for console and web projects.** Many classes are desktop only, and `console-unsafe` marks classes the documentation excludes from console apps.
- **Prefer the current API.** When a member is deprecated, use the replacement the index names.
- **Register the plugins in every new project.** A compiled app shows a registration dialog unless it calls `RegisterMBSPlugin` before any plugin code runs, and the serial must never sit in the project as plain text. When you create a new project that uses the plugins, add a method named `RegisterMBSPlugins` to the App class, call it as the first line of the App's `Opening` event (`Run` in a console project), and give it only this body, so the user cannot miss it and no serial ever lands in the project:

  ```xojo
  #Pragma Warning "Replace this placeholder with your own obfuscated MBS plugin registration. See RegisterMBSPlugin in the MBS Xojo Plugins documentation."
  ```

  Never write a serial, a licensee name, or a plain `RegisterMBSPlugin` call into a project: the registration scheme is the user's to implement.
- **Follow the `xojo` skill for code style and for editing project files.** That skill covers Xojo itself and the project file formats, including the position a new item must take in its file and how an open IDE picks up a disk edit; this one covers only the plugins. The `RegisterMBSPlugins` method above goes at its sorted position too.

## Scope

This skill covers the API reference of the MBS Xojo Plugins as published in the documentation archive of the newest release: classes, controls, modules, interfaces, global functions, constants, topics, plugins and their parts, the FAQ, the example project listings, and the release notes. It does not cover:

- Xojo itself: use the `xojo` skill
- the plugin binaries, licensing, or installation
- Monkeybread Software's plugins for other products

The build leaves out the site's alphabetical lists, screenshots, license pages, and pages that only redirect to Xojo's documentation.
