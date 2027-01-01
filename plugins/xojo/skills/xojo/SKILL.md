---
name: xojo
description: >-
  Look up the Xojo language and framework in a local copy of the official
  documentation. Use whenever writing, reviewing, explaining or debugging
  Xojo code, and before using any Xojo class, property, method, event or
  constant, to confirm it exists, get its exact signature, and check whether
  it is deprecated. Also for what a Xojo API does, what replaced a removed
  one, which controls exist for Desktop, Web, Mobile or Console, and how a
  feature works. This is the skill for API 1.0 (which Xojo's own
  documentation calls "pre-API 2.0") versus API 2.0: how they differ,
  whether a symbol is deprecated, in which release, and what replaced it;
  the xojo-migrate skill only converts a project, and the user runs it
  themselves. Also use when reading or editing Xojo project files
  (.xojo_project, .xojo_code, .xojo_window), when starting a new project,
  and for Xojo code style: naming case, Var vs Dim, pragmas. Most Xojo
  examples online use the removed API 1.0, so never answer Xojo questions
  from memory: look them up here.
disable-model-invocation: false
---

# Xojo documentation

This skill is a local copy of <https://documentation.xojo.com>, converted to Markdown, with tab-separated indexes. It also contains the rules to write Xojo code and to edit Xojo project files.

**Every path below is relative to this skill's folder—the folder that holds this SKILL.md—not to the project you work in.** Run the commands from that folder, or prefix each path with its location.

**Look facts up. Do not recall them.** Most Xojo code in training data predates API 2.0, so a recalled answer is often the removed API 1.0 form. `MsgBox`, `Dim`, `RecordSet`, `ListBox`, `Ubound`, and hundreds more are deprecated. The indexes below give the replacement for each one.

## First use and refresh

The documentation is generated, not committed, so a fresh install has no `references/documentation/` folder. Before the first lookup, and about once a week after that, run this from the skill root:

```sh
([ -d assets/XojoProjectFormatReference ] \
  && find assets/documentation.xojo.com/sync-state.json -mtime -7 2>/dev/null | grep -q . \
  || python3 scripts/docs.py sync); synced=$?
python3 scripts/docs.py build && (exit $synced)
```

`sync` is skipped when the sample projects are there and the last successful sync is less than a week old. Otherwise `sync` downloads the documentation archive, or answers with a cheap no-op when the archive has not changed. It also downloads Xojo's sample projects from GitHub into `assets/XojoProjectFormatReference/`; if only that part fails, it prints a warning and the command still succeeds. `build` always runs: it converts the mirror, or does nothing when the output is already current, so an interrupted or failed build is finished on the next run. The command fails when either step fails. If the network is unavailable and `references/documentation/` exists, continue with the local copy and tell the user it may be stale.

## Start here

The skill has two tab-separated files. Each file has one row per item. Grep the files.

| File | One row per | Columns |
| --- | --- | --- |
| `references/documentation/classes.tsv` | page | `name  kind  flags  deprecated_in  replacement  note  members  path  summary` |
| `references/documentation/members.tsv` | property, method, event, constant, enumeration, enum value, delegate | `name  kind  signature  flags  deprecated_in  replacement  note  path` |

On a class row, `kind` is what the page declares, for example `Class`, `Method`, `Keyword`, `DataType`, `Interface`, `Module`, `Operator`, or `Constant`. `kind` is empty for guides and index pages.

Index names have the form `Type.Member`. They are for lookup, not code to copy. Call an instance member on a value of the type: `String.Middle` in the index is `myString.Middle(0, 3)` in code. These are called through the type name:

- members with `shared` in `flags`, for example `DateTime.Now`
- constants and enumeration values, for example `SQLitePreparedStatement.SQLITE_TEXT`
- everything in a module (`kind` is `Module` in `classes.tsv`), for example `System.FontAt(0)` and `SpecialFolder.Documents`

`flags` can also hold `read-only`, `deprecated`, and `removed`. A `removed` name does not compile any more, and `deprecated_in` is then the release that removed it or first deprecated it. Do not use a name whose `note` says "Not available in code."

A name with several signatures has several rows. Read them all before you decide that a call is wrong. A kind that starts with `ide script` is a command for scripts that drive the IDE. An app cannot use it.

The documentation has some wrong names and signatures. The index holds what Xojo 2026r4 itself declares, and `note` says what the documentation has. Trust the index.

## Recipes

Everything a class offers:

```
grep -i '^DesktopTextField\.' references/documentation/members.tsv
```

Only the events of a class, or only the methods:

```
awk -F'\t' '$1 ~ /^DesktopTextField\./ && $2=="event"' references/documentation/members.tsv
```

What values does an enumeration take? Each value has its own row, for example `Crypto.RSASignModes.PKCS1v15_SHA256`. Never guess a value name:

```
grep -i '^Crypto\.RSASignModes' references/documentation/members.tsv
```

On an `enum value` or `constant` row, `signature` holds the number where the documentation gives one, and `path` leads to the table that describes it.

Is this API current, and if not, what replaced it? Grep both files. A whole deprecated class is a page, and each individually deprecated member is also a page:

```
grep -ih 'ListBox.ActiveCell' references/documentation/*.tsv
```

Which classes have a given member (`awk`, because the stock macOS `grep` has no `-P`):

```
awk -F'\t' 'tolower($1) ~ /\.rowcount$/' references/documentation/members.tsv
```

Find a class when you do not know the exact name:

```
grep -i 'listbox' references/documentation/classes.tsv | cut -f1,2,3,5
```

Everything deprecated in one release:

```
awk -F'\t' '$5=="2021r3"' references/documentation/members.tsv
```

## Reading a page

The `path` column points at the file. Each class has two files:

- `<class>.md` — the description, and summary tables of every property, method, and event, and the values of each enumeration. Read this file to learn what a class offers.
- `<class>.members.md` — the full description of each member, with sample code. Read this file for one specific member. This file is much larger.

Open the small file first. The members file is several times as large.

Member anchors match the `path` fragment, so `api/…/desktoptextfield.members.md#desktoptextfield.active` lands on that member. Most enumerations are in the small file, and their `path` points there.

## Citing the public page

`references/documentation/` mirrors the layout of the site, so the `path` column *is* the URL path. To turn a path into a link that a person can open:

1. Remove `.md` or `.members.md`, then append `.html`. Both local files come from one public page. There is no `.members.html`.
2. Percent-encode the path. Only `'` `(` `)` `+` `^` need encoding, on a handful of pages. Every other path is already URL-safe.
3. To rewrite an anchor, lowercase it, then change each run of non-alphanumeric characters into one `-`. **The local `.` becomes a `-`.**

```
api/user_interface/desktop/desktoptextfield.md
  → https://documentation.xojo.com/api/user_interface/desktop/desktoptextfield.html

api/user_interface/desktop/desktoptextfield.members.md#desktoptextfield.active
  → https://documentation.xojo.com/api/user_interface/desktop/desktoptextfield.html#desktoptextfield-active

api/language/operators/mathematical/+.md
  → https://documentation.xojo.com/api/language/operators/mathematical/%2B.html
```

Encodings: `'` `%27`, `(` `%28`, `)` `%29`, `+` `%2B`, `^` `%5E`.

**Apply the rule. Do not look the URL up in `assets/…/requests.tsv`.** That file records the URL in percent-encoded form, but the local filename is decoded. So a grep for the local path misses every page that needs encoding, and those are the only pages worth a lookup. The grep returns nothing, not an error. The file also carries no anchors.

If you want the authoritative answer instead of the rule, use `objects.inv`. That file records the exact URI that Sphinx generated for every page. The file is zlib-compressed, so read it with:

```
python3 -c "
import zlib,sys
d=open(sys.argv[1],'rb').read()
rows=zlib.decompress(d.split(b'zlib.\n',1)[1]).decode().splitlines()
q=sys.argv[2].removesuffix('.members.md').removesuffix('.md')
for r in rows:
    p=r.split(' ',4)
    if p[0]==q and p[1]=='std:doc': print('https://documentation.xojo.com/'+p[3])
" assets/documentation.xojo.com/objects.inv \
  'api/language/operators/mathematical/+'
```

## Deprecation

`flags` contains `deprecated` for each item removed from API 2.0. When `flags` contains `deprecated`, `deprecated_in` gives the release, and `replacement` gives the current API:

```
ListBox.ListCount       →  DesktopListBox.RowCount        (2019r2)
DesktopListBox.AddRows  →  DesktopListBox.AddAllRows      (2023r3)
MsgBox                  →  MessageBox or MessageDialog    (2019r2)
RecordSet               →  RowSet                         (2019r2)
```

A few hundred deprecated members have no recorded replacement. Either the docs state that there is no replacement, or the deprecation notice does not name one. In that case, read the page of the member. The prose usually explains the alternative.

A few rows are maintained by hand in `scripts/deprecation-overrides.tsv`, because the documentation cannot state them deterministically:

- replacements the docs get wrong: the `Window` function's page suggests `Application.Window`, which is itself deprecated
- calls the current docs no longer describe, like the removed `FolderItem.CreateBinaryFile` family
- the hazard notes in the `note` column: the INDEX BASE, EPOCH, and ERROR MODEL warnings
- advice on a symbol that is not deprecated at all: `Redim` still compiles and carries no `deprecated` flag, but its row points at `ResizeTo`, which the docs prefer

`build` merges them into both indexes, so the same greps find them. (`Val`, `Str`, `Format`, `Hex`, `CStr`, `Asc`, and `Chr` are **not** deprecated, even though most of them have API 2.0 siblings; only the byte variants `AscB` and `ChrB` are.)

## Renaming is not enough: some indexes changed

**This is the most dangerous part of the move from API 1.0 to API 2.0.** Several replacements changed their counting base, their not-found value, their epoch, or their failure behavior at the same time as the rename. If you substitute the new name and keep the old logic, the code compiles cleanly but produces silent bugs.

| API 1.0 | API 2.0 | What changed |
| --- | --- | --- |
| `Mid(s, start, len)` | `s.Middle(start, len)` | The first character is **1** in `Mid` and **0** in `Middle`. Subtract 1 from `start`. `Mid` also clamped a start below 1, so `Mid(s, 0)` was legal and its direct conversion is not: audit loops that start at 0. |
| `InStr(s, find)` | `s.IndexOf(find)` | `InStr` returns a **one-based** position and **0** when not found. `IndexOf` returns a **zero-based** position and **-1** when not found. Change the `> 0` test to `>= 0`. Adjust the returned value everywhere the code uses it as a position. |
| `MidB`, `InStrB` | `MiddleBytes`, `IndexOfBytes` | Same shifts as above. |
| `Date.TotalSeconds` | `DateTime.SecondsFrom1970` | The epoch moves from **1904** to **1970**. A stored `TotalSeconds` value read as `SecondsFrom1970` is 66 years wrong, so rebase every stored value. |
| `f.CreateBinaryFile(type)` | `BinaryStream.Create(f)` | Failure returned **`Nil`** before and raises an **`IOException`** now. The `<> Nil` guard becomes dead code, and the exception has no handler. The other file open and create calls changed the same way. |

The docs confirm these changes: the `Mid` page says "the first character is numbered 1", `String.Middle` says "numbered 0", `Date.TotalSeconds` counts from 1904 while `DateTime.SecondsFrom1970` counts from 1970, and the `BinaryStream.Create` page says an `IOException` will be raised.

The `note` column spells out these hazards for every item that carries one:

```
grep -h 'INDEX BASE\|EPOCH\|ERROR MODEL' references/documentation/*.tsv
awk -F'\t' '$6!=""' references/documentation/classes.tsv     # every class note
awk -F'\t' '$7!=""' references/documentation/members.tsv     # every member note
```

**Before you apply a replacement, open the page of the new API. Compare the parameter meanings to the old API.** A replacement name is often not a straight rename. `ListBox.Cell` became `DesktopListBox.CellTextAt`, and several `CellBorder*` properties collapsed into one `PaintCellBackground` event.

## Projects and file formats

Xojo has three project formats: Xojo Project, Xojo Binary Project, and Xojo XML Project. Only the Xojo Project format works well with source control and with an agent, because it is text. This skill supports only that format: the `.xojo_project` manifest plus companion files with extensions such as `.xojo_code`, `.xojo_window`, and `.xojo_menu`. This skill does not support the Xojo Binary Project format (`.xojo_binary_project`) or the Xojo XML Project format (`.xojo_xml_project`); ask the user to save a copy in Xojo Project format instead.

**Before you read or edit any `.xojo_*` file, read the format reference for that file.** `references/xojo-file-formats/index.md` names the right document for each extension and states the safety rules for generators and editors. Start with `shared-text-grammar.md` for the `#tag` and `Begin`/`End` syntax that most formats share. The official overview is `references/documentation/getting_started/using_the_ide/project_file_information.md`.

Xojo has five project types: Desktop, Console, Web, iOS, and Android. Assume a desktop project unless the user or the project indicates a different type. Blank starter projects of all five types are in `references/projects/`. Use them as the base for a new project. They have Agentic Mode on (`AgenticMode=True`), so keep it on in a project you create from one, unless the user does not want it.

**Replace the placeholders when you create a project from a starter.** If you do not know the app's name, the company name or the prefix for the bundle identifier, ask the user. Do not invent them or leave the placeholders in. Make these changes before you open the project in the IDE:

- **File names:** rename `My <Type> App.xojo_project` and its `.xojo_resources` file to the app's name. Change the resources file name in the manifest's `AppIcon` key to match. Rename the hidden `.My <Type> App.xojo_uistate` file the same way, and keep its leading dot. It holds only the default analysis warnings.
- **App name:** replace it in every key that the manifest has: `MacCarbonMachName`, `WindowsName` (keep the `.exe`), `LinuxX86Name`, `iOSName`, `MobileName` and `WebHostingAppName` (no spaces).
- **Bundle identifier:** replace `com.mycompany.` and the name after it in `OSXBundleID`. Every project type uses this key, Android included.
- **Company name:** replace `My Company` in `WinCompanyName`. Android does not have this key.

Then search the new project for `com.mycompany`, `My Company` and `My <Type> App`, to confirm that none is left.

**Search Xojo's own sample projects before you write a control block by hand.** For a working example of a control in a layout, look in `assets/XojoProjectFormatReference/`, for example `grep -rn 'Begin DesktopListBox' assets/XojoProjectFormatReference/`. The samples hold nearly every control of each project type in text format. They are references, not templates: never start a project from one. If the folder is missing, look at <https://github.com/xojo/XojoProjectFormatReference>.

## Writing code

These defaults hold unless the user instructs otherwise:

- **Use API 2.0.** API 2.0 is the current standard, so do not call it by name. Say "API 2.0" explicitly only when you discuss legacy code. Read `references/documentation/topics/api_design/moving_to_api_2.0.md` for what changed. If you see API 1.0 code in a project, warn the user to migrate the code to API 2.0, and tell them to run the migration skill themselves when they want that done (`/xojo:xojo-migrate` in Claude Code, `$xojo-migrate` in Codex): it only starts when they ask for it.
- **Name the old API "API 1.0".** That is this plugin's term, and it is the one to write. Xojo's own documentation rarely names that generation, and calls it "pre-API 2.0" when it does; use Xojo's term when you quote them or when a reader needs to find the same thing in their docs. The two mean one generation, so treat them as the same term when you search. Never call it "legacy": that word carries a judgment this plugin does not make.
- **In Web projects, use only Web 2.0 features.**
- **Use `Var`, not `Dim`.**
- **Follow the naming guidelines.** Read and follow `references/documentation/topics/api_design/api_design_and_naming_guidelines.md`. Class names and class members are PascalCase (upper camel case). Parameter names are camelCase (lower camel case), as in `safeInfo As String`.
- **Name local variables in camelCase.** Use lowercase for a common abbreviation: `json`, `sql`, `url`. Use a single lowercase letter for an obvious, tightly scoped purpose: `g As Graphics`, or `x` and `y` for coordinates. Use snake_case only when the name mirrors an external name, for example a field from a JSON API.
- **Write a call with no arguments without parentheses**: `Me.Refresh`, not `Me.Refresh()`. **Write a call that passes arguments with parentheses**: `list.AddRow("Apple")`. Xojo makes the parentheses optional in both cases, so this is a deliberate style choice, not a syntax rule.
- **When you edit an existing project, match its code**, unless the user instructs otherwise. Match:
  - the API usage of the project
  - the variable case
  - the choice of `Var` or `Dim`
  - the parenthesization of calls
  - the other style choices

  The API 1.0 warning above still applies. Deliver the warning, but do not rewrite the code of the project uninvited.
- Declare several variables of the same type on one line (`Var apples, bananas As Integer`), not on sequential lines.
- When a variable exists only to hold a function result that no code reads afterward, the compiler warns about the variable. Either add `#Pragma Unused VariableName`, or remove the assignment and use the `Call` keyword instead.
- With `ExecuteSQL` and `SelectSQL`, bind values through the `values()` ParamArray parameter, not through the PreparedStatement classes.
- A method whose last parameter uses `Assigns` can have several parameters before that parameter.
- Identifiers are not case-sensitive: `myVariable`, `MyVariable`, and `MYVARIABLE` are the same variable.
- `#Pragma BreakOnExceptions` accepts the values `True`, `False`, and `Default`.

## Editing project files

The Xojo IDE writes and reads `.xojo_code`, `.xojo_window`, and the other files in a project. These files were never meant for people or for third-party software to read.

- Follow the file format strictly, as documented in `references/xojo-file-formats/`. Do not add XML-style comments. Do not add any style or structure that the format does not define.
- Preserve unknown tags, keys, and values. Never invent or renumber project item IDs; other files reference them.
- Keep items in the order the format defines. The IDE sorts a file only when it rewrites that file, so an item left out of place stays there. The exact comparison is in `references/xojo-file-formats/shared-text-grammar.md`, sections "Item order inside a code region", "Blank lines between regions", and "Property order inside a `Begin` block".
  - Put a new method, property, constant, or other item at its sorted position inside the section for its kind. Do not put it at the end of the file or next to related code. Names compare without regard to case, and an underscore sorts after every letter: `MakeObject` comes before `m_color`.
  - Items are grouped in sections by kind. Stored and computed properties are one section. Methods, external methods, and delegates are another. A code region has at most one section of each kind, and the sections go in this order: implemented events, menu handlers, methods, event definitions, notes, properties, constants, structures, enumerations, `#tag Using`, and `#tag ViewBehavior` last. Several `#tag Using` regions go in name order, like the items of any other section. If the section for a new item is missing, create it at its position in that order.
  - Use one blank line between two items of a section and two blank lines between sections. One pair is an exception: a `#tag Using` region that follows an enumeration takes one blank line. Keep the two blank lines that close a code region after its last item; a region that ends with `#tag ViewBehavior` has none.
  - Overloads go in order of their parameter lists, compared as text without regard to case. Write each list without the parameter names: the type of each parameter, `()` after the type of an array, and ` = ` with the default value where there is one, joined by `, ` and closed by `)`. Drop every modifier, except that `ByRef`, `ByVal`, `Extends`, or `Assigns` stays in front of the first type when it is the first word of the list. `(ByRef a As Integer)` is `BYREF INTEGER)` and comes before `(a As Double)`, which is `DOUBLE)`. A space sorts before `(`, then `)`, then `,`. An array thus comes before a scalar of its type, a parameter with a default comes before the same type without one, and a list comes before a longer list that starts the same.
  - Overloads whose parameter lists are the same go in order of return type, compared the same way as text: a `Sub` has no return type and comes first, and `As String` comes before `As String()`. Overloads that are the same in both keep the order they have.
  - `#tag Note` regions go in name order within their own section.
  - Put a new designer property line at its sorted position in its `Begin` block. Repeated `AutoLayout` lines keep their relative order.
  - When you rename an item, or change the parameter types of an overload, move it to its new position.
  - Never reorder the event handlers inside `#tag Events <control-name>`, the fields of a toolbar button or menu item, or build steps. These have no name order.
- Comments with `//` inside method bodies are acceptable. Use them for clarity. Xojo has no multi-line comment.
- Do not reference raw file line numbers. The developer views this code in the IDE, where the numbering of the text file has no meaning. Count within the method instead: "lines 5-7 of the MyFunction function".
- An open IDE does not reliably see disk edits. It keeps the project in memory, and an IDE-side save destroys edits it has not loaded. Use the sibling `xojo-ide` skill:
  - **Have the user save in the IDE before you edit any project file.** A reload discards unsaved changes to what it reloads.
  - **Reload each file you edited:** `xojoctl reload --discard --file <each file>` after every batch of disk edits, also so the user sees your changes as you work. It works on any release. On IDEs older than 2026r3 it closes and reopens the project for you.
  - **Do this in Agentic Mode too** (`AgenticMode=True` in the `.xojo_project`). The IDE reloads changed files itself in that mode, but it can be late, and it stops without notice after a whole-project reload. The other rules for the mode are in `references/xojo-file-formats/agentic-mode.md`.

## Validating project changes

After creating or editing a project in Xojo Project format, first validate it with the `xojo-lint` skill, which ships beside this one. Its `xojo_lint.py` script checks the structure of every `.xojo_*` file, warns about items and designer properties that are out of order, and repairs both together with other safe serialization details. Load that skill for the commands and the diagnostic codes. Never format a project the user has designated read-only.

Then analyze it in Xojo with the `xojo-ide` skill. **Consider an analysis with every warning on**, above all when you finish a piece of work. Xojo leaves several useful warnings off by default: deprecated symbols that have a replacement, conversions that lose precision or a sign, and floating-point comparisons.

- **Use `xojoctl analyze --project PATH --discard --all-warnings`.** It turns the warnings on for that one analysis, and then restores the project's own settings. Do not change those settings any other way, and never turn a warning off.
- **Have the user save in Xojo first.** The command closes the project without saving if it is open, and opens it again at the end.
- **Fix the warnings that your own code causes.** For a parameter that an event handler does not need, add `#Pragma Unused` with the parameter's name.
- **Report warnings in code that you did not write, but do not fix them unasked.** An older project can have very many.

## Scope

This skill covers the current documented API and everything that Xojo marks deprecated. This skill does not cover:

- the IDE itself
- licensing
- third-party plugins. The MBS Xojo Plugins have their own skill, `xojo-mbs`, which ships beside this one: use it for any identifier that ends in `MBS`. Do not reach for those plugins unprompted: a developer may not own them, so add an MBS dependency only to a project that already uses the plugins, or when the user asks.

The build excludes Spanish translations, drafts, and legal pages.
