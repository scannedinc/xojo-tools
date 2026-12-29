# Xojo language module for BBEdit

Two codeless language modules for [BBEdit](https://www.barebones.com/products/bbedit/). `Xojo.plist` gives syntax coloring, folding, function navigation and completion for the files of a Xojo project in the Xojo Project text format, and for IDE scripts. `XojoProject.plist` does the same for the project manifest, which is a different language: `Key=Value` lines with no code in them.

A codeless language module is the current way to add a language to BBEdit without writing a compiled plug-in: one property list file per language, described in the [Codeless Language Module Reference](https://www.barebones.com/support/develop/clm.html) and its [supplement for BBEdit 11 and later](https://www.barebones.com/support/technotes/language-module-changes.html). The modules are written in the shape of the `Make.plist` that ships inside BBEdit 16, uses keys that the BBEdit 11 supplement introduced, and was tested with BBEdit 16.0.3.

## Install

1. Copy `Xojo.plist` and `XojoProject.plist` into `~/Library/Application Support/BBEdit/Language Modules/`. Create the folder if it does not exist.
2. Quit and relaunch BBEdit.

BBEdit then claims these extensions for Xojo: `.xojo_code`, `.xojo_window`, `.xojo_menu`, `.xojo_toolbar`, `.xojo_report`, `.xojo_script`, `.xojo_image`, `.xojo_color`, `.xojo_filetypeset` and `.xojo_database_connection`, plus the older `.rbbas`, `.rbfrm`, `.rbmnu` and `.rbtbar`. It claims `.xojo_project` and the older `.rbvcp` for Xojo Project.

If a file does not color after the relaunch, check the language popup in the window's navigation bar: BBEdit sets a file to "(none)" when it rejects a module, and the Console app shows why.

## What Xojo colors

- **Keywords** — the Xojo language keywords and the built-in data types, plus `Begin`, which pairs with `End` in designer blocks, and the joined spellings the IDE writes for segmented controls, such as `BeginSegmented`.
- **Preprocessor** — the compiler directives `#If`, `#ElseIf`, `#Else`, `#EndIf` and `#Pragma`, and the `#tag` region markers of the project text format.
- **Predefined names** — the global functions, the compiler constants such as `TargetMacOS`, and every class, module, interface and enumeration in the current documentation. A dotted name such as `System.DeviceData` colors as its first word.
- **Comments** — `//` and `'` to the end of the line, and `Rem` when it starts a statement. A note is prose, so all of it colors as a comment, from `#tag Note` to `#tag EndNote`.
- **Strings** — double-quoted, with the doubled quote `""` as the only escape in source. The `\"` strings of `#tag` lines follow their own backslash escapes, and the base64 `SaveInfo` data of an image colors as a string. A string that is missing its closing quote ends at the end of the line.
- **Numbers** — decimals with an optional exponent, with or without a leading zero, and the `&h`, `&b`, `&o`, `&c` and `&u` literals.

Deprecated API is not in the lists on purpose. A name that stays uncolored is a hint that the documentation no longer lists it, which is easy to see in a project that still uses the API that Xojo calls "pre-API 2.0".

Comments are spell-checked and code is not. Un/Comment Selection uses `//`. The reference-lookup command searches documentation.xojo.com for the selected symbol.

## Function navigation and folding

The function popup lists, and folding covers, the body of every method, event handler and menu handler, from its `Sub` or `Function` line to its `End`. It also lists, as one-line entries, each `Declare`, delegate declaration, event definition, class, module and interface declaration, each `#tag Events` block for a placed control, each named constant, enumeration and structure, each `Begin` line of a designer object, so a window's controls show up by name, and each connection set of a database connection, under the name on its `Name` line. The one-line entries deliberately span only their own line: a class that spanned its whole body would hide the methods inside it, because BBEdit does not look for functions inside a function. A named note is the opposite case on purpose: its entry spans the whole note, so the note folds and a line of its text that reads like a declaration is not listed. A note without a name, as on a computed property, is skipped and not listed.

## What Xojo Project colors

The manifest has no comments, strings or code, so the Xojo rules would misfire on it: an apostrophe in an app name would comment out the rest of the line. The manifest module colors only words from a fixed vocabulary, and numbers.

- **Keywords** — the header keys and every known setting key, such as `Type`, `BuildFlags` and `OSXBundleID`. A key that stays uncolored is one the format reference does not know yet.
- **Predefined names** — the kind at the start of a project item row, such as `Class`, `DesktopWindow` and `Folder`, including the legacy spellings, plus `True` and `False`.
- **Numbers** — the `&h` item IDs and the plain integers and decimals of the settings.

The `=` and `;` delimiters and most names, paths and free-text values keep the plain text color. A codeless language module cannot tie a color to a position on the line, so a key or kind word also colors where it occurs inside an item name or a path, and digits color inside a free-text value; a three-part version such as `1.0.3` colors only in part. The function popup lists every project item by name, from its `Kind=Name;Path;&hID;&hParentID;Boolean` row, with or without the further fields that a picture row carries, so a window, class or folder is one click away. Un/Comment Selection does nothing, because the format has no comments.

## Regenerating the modules

`build.py` writes `Xojo.plist` and `XojoProject.plist`. The Xojo keyword list and the manifest keys and item kinds are curated in the script; the types, functions, constants and class names come from the documentation index that the `xojo` skill in this repository builds, so the module follows the documentation. To regenerate after a documentation refresh, from the repository root:

```sh
python3 plugins/xojo/skills/xojo/scripts/docs.py sync
python3 plugins/xojo/skills/xojo/scripts/docs.py build
python3 bbedit/build.py
```

The script needs only the Python standard library. The patterns are Perl-compatible regular expressions in BBEdit's extended syntax; a quick way to try a change is to paste the pattern into BBEdit's Find window, in Grep mode, over a project file.
