# Xojo language module for BBEdit

`Xojo.plist` is a codeless language module that gives [BBEdit](https://www.barebones.com/products/bbedit/) syntax coloring, folding, function navigation and completion for the files of a Xojo project in the Xojo Project text format, and for IDE scripts.

A codeless language module is the current way to add a language to BBEdit without writing a compiled plug-in: a single property list file, described in the [Codeless Language Module Reference](https://www.barebones.com/support/develop/clm.html) and its [supplement for BBEdit 11 and later](https://www.barebones.com/support/technotes/language-module-changes.html). This module is written in the shape of the `Make.plist` that ships inside BBEdit 16, uses keys that the BBEdit 11 supplement introduced, and was tested with BBEdit 16.0.3.

## Install

1. Copy `Xojo.plist` into `~/Library/Application Support/BBEdit/Language Modules/`. Create the folder if it does not exist.
2. Quit and relaunch BBEdit.

BBEdit then claims these extensions for Xojo: `.xojo_code`, `.xojo_window`, `.xojo_menu`, `.xojo_toolbar`, `.xojo_report`, `.xojo_script`, `.xojo_image`, `.xojo_color`, `.xojo_filetypeset` and `.xojo_database_connection`, plus the older `.rbbas`, `.rbfrm`, `.rbmnu` and `.rbtbar`. The `.xojo_project` manifest is left alone, because it holds no Xojo code.

If a file does not color after the relaunch, check the language popup in the window's navigation bar: BBEdit sets a file to "(none)" when it rejects a module, and the Console app shows why.

## What it colors

- **Keywords** — the Xojo language keywords and the built-in data types, plus `Begin`, which pairs with `End` in designer blocks.
- **Preprocessor** — the compiler directives `#If`, `#ElseIf`, `#Else`, `#EndIf` and `#Pragma`, and the `#tag` region markers of the project text format.
- **Predefined names** — the global functions, the compiler constants such as `TargetMacOS`, and every class, module and interface in the current documentation.
- **Comments** — `//` and `'` to the end of the line, and `Rem` when it starts a statement.
- **Strings** — double-quoted, with the doubled quote `""` as the only escape. A string that is missing its closing quote ends at the end of the line.
- **Numbers** — decimals with an optional exponent, and the `&h`, `&b`, `&o`, `&c` and `&u` literals.

Deprecated API is not in the lists on purpose. A name that stays uncolored is a hint that the documentation no longer lists it, which is easy to see in a project that still uses the API that Xojo calls "pre-API 2.0".

Comments are spell-checked and code is not. Un/Comment Selection uses `//`. The reference-lookup command searches documentation.xojo.com for the selected symbol.

## Function navigation and folding

The function popup lists, and folding covers, the body of every method, event handler and menu handler, from its `Sub` or `Function` line to its `End`. It also lists, as one-line entries, each `Declare`, delegate declaration, event definition, class, module and interface declaration, each `#tag Events` block for a placed control, each named constant, enumeration, structure and note, each `Begin` line of a designer object, so a window's controls show up by name, and each connection set of a database connection, under the name on its `Name` line. The one-line entries deliberately span only their own line: a class that spanned its whole body would hide the methods inside it, because BBEdit does not look for functions inside a function.

## Regenerating the module

`build.py` writes `Xojo.plist`. The keyword list is curated in the script; the types, functions, constants and class names come from the documentation index that the `xojo` skill in this repository builds, so the module follows the documentation. To regenerate after a documentation refresh, from the repository root:

```sh
python3 plugins/xojo/skills/xojo/scripts/docs.py sync
python3 plugins/xojo/skills/xojo/scripts/docs.py build
python3 bbedit/build.py
```

The script needs only the Python standard library. The patterns are Perl-compatible regular expressions in BBEdit's extended syntax; a quick way to try a change is to paste the pattern into BBEdit's Find window, in Grep mode, over a project file.
