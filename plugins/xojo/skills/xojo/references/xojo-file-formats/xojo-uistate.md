# `.xojo_uistate`

This is a binary, IDE-owned editor-state sidecar. It records open editors, selection, window geometry, warnings, breakpoints, bookmarks, and similar transient state; it is not required project source and should normally be ignored by version control.

Meanings of many four-character prefixes remain unknown, so use the structure primarily for inspection and recovery, not generation.

## Location and project-format mapping

The sidecar sits beside the manifest, and its file name is a dot, the project's base name, and `.xojo_uistate`. The base name is the manifest file name with `.xojo_project` removed; where a dot remains, observed files cut the name before it. So `Example.xojo_project` stores UI state as `.Example.xojo_uistate`, `Example 2.0.xojo_project` as `.Example 2.xojo_uistate`, and `Example.Tool.xojo_project` as `.Example.xojo_uistate`. The project's resources file ordinarily takes the same base name, as in `Example 2.xojo_resources`; see [xojo-resources.md](xojo-resources.md). Where the name is cut when more than one dot remains is not established, so a reader should try the name cut at the first remaining dot and at the last. A writer that matches Xojo names both files this way. The manifest does not list the sidecar; its location follows this naming convention. A reader can derive the path, or the two candidates for a name with several dots, without scanning for or consuming arbitrary unreferenced siblings. A missing sidecar is not an error.

The complete sidecar is a sequence of the typed records described below, without an `RbBF` file header, `Blok` wrapper, padding, or `EOF!` marker. Those records correspond to the contents of the Xojo Binary Project `pUIs` block and the Xojo XML Project `UIState` block. A direct text-to-binary conversion can retain record order, string padding, and group IDs exactly. Conversion through XML preserves represented values but may assign different group IDs because XML does not serialize them. The IDE does not keep group IDs either: in observed Save As output, whether binary or text, no UI-state group ID repeats a UI-state group ID of the project that was opened, so a sidecar and the `pUIs` block of the binary it was saved from differ in their group IDs even where every other value agrees. Whether a plain Save also renumbers them is not established. A reader must not use group IDs to match UI-state records between two saves.

## Typed records

Each record begins with an eight-byte ASCII tag. The last four characters name the value type.

### Integer (`Int `)

```text
8-byte tag + raw big-endian 32-bit value
```

Signedness depends on the field. Geometry/count-like fields may be interpreted as signed or unsigned according to their semantics, while project IDs must be matched as raw bit patterns. Examples include `EdptInt `, `SEIdInt `, `StSTInt `, and `dataInt `.

### Rectangle (`Rect`)

```text
8-byte tag + four signed big-endian 32-bit values
```

`rEdtRect` (`EditBounds`) stores the IDE project window's frame as left, top, width, height.

### String (`Strn`)

```text
8-byte tag + big-endian uint32 byte length + bytes + space padding
```

The payload is text in the observed cases. Padding uses ASCII spaces until the next four-byte boundary and is not included in the string length. Examples are `SELnStrn`, `SEPtStrn`, `iDDvStrn`, and `nameStrn`.

`MoMk` (`MobileGoogleMapsAPIKey`) is a UI-state record despite naming a build setting: it appears in the sidecar, the `pUIs` block, and the XML `UIState` block, and never in the project block or the `.xojo_project` manifest. An Android project that sets the key therefore carries it only in the sidecar.

### Group (`Grup`)

```text
8-byte group tag
big-endian uint32 payload length
big-endian uint32 group ID
nested typed records
ASCII "EndGInt "
big-endian uint32 matching group ID
```

The payload length spans the group ID and nested records, but excludes the 12-byte `EndGInt ` plus matching-ID terminator. Thus, after reading the length at offset 8, the terminator tag begins at `12 + payload_length`, and the next record begins 12 bytes after that. Groups nest. Validate the declared boundary and matching ID instead of searching blindly for terminator bytes inside strings.

Observed group tags include `WLPvGrup`, `SwStGrup`, `SEdsGrup`, `SEdrGrup`, `WrnPGrup`, `brkGGrup`, `bkGPGrup`, and, in legacy files, `WnStGrup` and `OTabGrup`. Treat all tags as extensible.

## Project item and editor references

Several integers are project item IDs written as raw 32-bit values. For example, an observed `EdptInt ` value `0x74A997FF` matches the manifest ID of the screen shown in the editor tab that holds it. High-bit patterns also occur: `0xB7E87A7C` matches manifest ID `&hFFFFFFFFB7E87A7C`, even though a signed decimal rendering would be negative. `PtIDInt ` in a breakpoint group similarly matches the source item's low 32 bits. Older projects can use wider manifest IDs, so this observation must not be generalized into an ID-generation rule.

An observed `Edpt` does not always name a project item. In a binary project, the build-settings tab for a build target can name an empty `pItm` block, which has no XML block or text manifest row; see [xojo-binary-project.md](xojo-binary-project.md#opaque-and-target-omitted-structures). An `Edpt` can also match no block at all; for an item held in an external project-item file, it can hold the item's ID inside that file rather than the ID of the project's reference block. In a sidecar, the `Edpt` of a build-settings or build-step tab matches no manifest row.

## Record order

In observed files from 2013 and later IDE versions, the top-level records appear in this order, each optional except `SwSt`: `WrnP`, `iDDv`, `iArc` or `MoMk`, bookmark and breakpoint groups, then `SwSt`, except that a file from a 2015 IDE version can place `WrnP` after `SwSt`. A reader must accept either position. Files from earlier versions hold `WnSt` instead of `SwSt`, followed by `WrnP` when present; see [Legacy window state](#legacy-window-state). A `WLPv` group, described under [Web layout preview](#web-layout-preview), also precedes `SwSt`.

## Editor state

`SwSt` (`StudioWindowState`) records the IDE project window and its open editor tabs. Files from current IDE versions use this form:

```text
SwStGrup
  rEdtRect     window frame: left, top, width, height
  MaxWInt      window maximized: 0 or 1
  SEdsGrup
    SEdCInt      number of tabs, n (at least 1)
    SEdrGrup     one per tab, repeated n times
      SEIdInt      tab index: 0 through n-1, in order
      SELnStrn     editor location
      SEPtStrn     editor path
      EdptInt      project item ID (optional)
      iOriInt      iOS layout-editor orientation (optional)
      iVTyInt      iOS layout-editor view type (optional)
      SEPtStrn     editor path, repeated
    EndGInt
    StSTInt      selected tab index
  EndGInt
EndGInt
```

The XML names of these records are `EditBounds`, `WindowMaximized`, `Editors`, `EditorCount`, `Editor`, `EditorIndex`, `EditorLocation`, `EditorPath`, `EditingPartID`, `IOSLayoutEditorViewOrientation`, `IOSLayoutEditorViewType` and `SelectedTab`; see [xojo-binary-xml-mapping.md](xojo-binary-xml-mapping.md). In observed files `SEdC` equals the number of `SEdr` groups, and `StST` is at least 0 and less than `SEdC`, so it always names one of the tabs.

The tab whose `SEId` equals `StST` is the selected editor. In observed binary saves it also decides which views the IDE writes from a live layout, rebuilding their placed controls from the controls' current class definitions; see [xojo-binary-project.md](xojo-binary-project.md#semantic-mappings).

`Edpt`, when present, identifies the project item the tab shows, as described under [Project item and editor references](#project-item-and-editor-references). In observed files `iOri` and `iVTy` occur together, directly after `Edpt`, exactly when `Edpt` names a screen of an iOS project; the tab of an Android screen omits them. Their values are opaque.

`SELn` is the location shown in the tab, written as a dotted navigator path: an item name, qualified through its containing modules when the item is nested, optionally followed by a member or control path, as in `App`, `Module1.Class1`, `App.Opening`, `Window1.Controls.PushButton1` and `Window1.Controls.PushButton1.Pressed`. A path can also end with a dot, as in `Window1.`. A Build Automation step's tab uses `Build Automation.<platform>.<step> Layout`, and a build-settings tab holds a build target's product name. In observed files a tab without `Edpt` has an empty `SELn`, and a tab with `Edpt` can also have an empty `SELn`: a tab for a property-list item always does, and tabs for other item kinds sometimes do. A reader identifies a tab's item from `Edpt`, not by parsing `SELn`, and must tolerate an `Edpt` that names no item.

In observed files the two `SEPt` strings of a tab hold the same value. It is usually empty; when set, it is a dotted prefix ending in `.`, such as `Window1.` or `Module1.Class1.`, and need not agree with `SELn`. Its meaning is opaque.

`rEdt` and `MaxW` describe the window of the session that saved the file; any component of `rEdt` can change from one save to the next.

Earlier writers use shorter forms, which a reader must accept. In observed files from IDE versions 2013r1 through 2015r4.1, `SwSt` contains only `SEds`, and by 2016r4.1 `rEdt` and `MaxW` precede it. Through 2015r2.4 an `SEdr` has no second `SEPt`; by 2015r4.1 it ends with one. The releases that introduced these records are not established.

## Legacy window state

Observed files from IDE versions through 2012r2.1 carry `WnSt` in place of `SwSt`, and 2013r1 and later versions write `SwSt`.

```text
WnStGrup
  OTabGrup   one or more, one per open tab, in tab order
  LsLcStrn   location shown when the project was saved
  rEdtRect   window frame: left, top, width, height
EndGInt
```

In observed files every `OTab` child is an `Int `. The first `OTab` is the project tab: `Cont` = 0, then `eSpt`, `plSC`, `plCD`; that form occurs in no other position. Each later tab takes one of these forms:

| Children | Tab |
|---|---|
| `Cont`, `AltE`, `LSpt`, `EEst`, optional `ciID` | code editor for a class, module or window |
| `Cont`, `LSpt`, `RSpt`, `ScrX`, `ScrY`, `lstH`, `lstV`, then zero or more `Ctrl` | window layout editor |
| `Cont`, `RSpt` | menu editor |
| `Cont` | file-type set or toolbar editor |
| none | a tab that shows no project item; present whenever `LsLc` is `(Search)` or empty |

In a later tab that carries it, `Cont` holds the ID of the item the tab shows. For an item held in an external project-item file, `Cont` is the item's ID inside that file rather than the ID of the project's reference block, so it matches no block of the project file. Where `LsLc` names a member of an item, that item's code tab carries `ciID`; the converse does not hold.

The meanings of the other integers are opaque. In observed files `AltE` is 1, `EEst` is 0 or 1, and `ciID` and the layout tab's `Ctrl` integers are 0. This `Ctrl` is an `Int `, distinct from the placed-control group of the same tag.

`LsLc` is `(Home)`, `(Search)`, empty, or a dotted path that begins with an item name, optionally followed by ` Layout`. Later segments name members, nested items, controls and events. A member segment can carry its parameter list and, for a function, its return type (`App.AddItem(String)`, `Module1.Rate(Integer) as Double`), a control-array element carries `()` (`Window1.PushButton1().Action`), and a path ending in ` Layout` can name a control property (`Window1.StaticText1.Text Layout`). A segment can name an event handler the item does not implement. Unlike `SELn`, a control path has no `Controls` segment. A reader must not require `LsLc` to resolve to an item.

A current IDE that opens a project whose UI state is `WnSt` does not carry that state forward. Observed saves write `SwSt` with the saving session's window frame in `rEdt`, `MaxW` 0, and a single empty tab: `SEdC` 1, one `SEdr` holding `SEId` 0, an empty `SELn`, two empty `SEPt` strings and no `Edpt`, then `StST` 0. Other top-level groups keep their values and relative order and are written before `SwSt`. A conversion that must produce current-form UI state from a legacy project can write this form.

## Breakpoints

This section describes debugger breakpoints. The breakpoint group is:

```text
brkGGrup
  PtIDInt   project item ID
  nameStrn  control/item name
  unTYStrn  source-unit kind
  unIDStrn  source signature
  lnNMInt   source line number
EndGInt
```

Established `unTY` values are `Event Handler`, `Method`, and `Computed Property`. `unID` carries signatures such as `Sub Pressed()`, `Sub Untitled()`, and `Get As Integer`. `name` is the placed-control or computed-property name when that context is needed and is empty for an ordinary method or class event handler. `lnNM` is one-based within the source unit. IDE scripts do not support breakpoints. The current IDE has no conditional-breakpoint feature, so there is no conditional variant to serialize.

In observed binary projects from 2011 and 2012 IDE versions, breakpoints are stored in the source instead, and the UI state has no breakpoint groups. Each breakpoint is an `srbp` (`SourceLineBreakpoint`) `Int ` record inside a member's `sorc` group, placed directly after the `srcl` line it marks and holding that line's zero-based index among the group's `srcl` records. Observed saves by a current IDE discard `srbp` and create no `brkG` or `bkGP` group from it. The IDE version that moved breakpoints into the UI state is not established.

## Web layout preview

Xojo 2026r4 records the size the Layout Editor shows a web item at. The group is observed for items that have [layout breakpoints](xojo-code-ui.md#layout-breakpoints):

```text
WLPvGrup
  PtIDInt   project item ID
  itWdInt   width shown
  itHtInt   height shown
EndGInt
```

The width is the breakpoint's while a breakpoint's layout is shown, and the item's own `Width` while the default layout is shown. The group is also written to the `pUIs` block of a binary project. The `UIState` block of an XML project omits it. Its position relative to records other than `SwSt`, which it precedes, is not established. The breakpoints themselves are project data and are not stored here.

## Bookmarks

Bookmarks use `bkGPGrup` and contain the same five records in the same order as `brkGGrup`:

```text
bkGPGrup
  PtIDInt   project item ID
  nameStrn  control/item name or empty
  unTYStrn  source-unit kind
  unIDStrn  source signature
  lnNMInt   one-based source line number
EndGInt
```

Bookmarks are established for methods, computed-property accessors, class event handlers, and control event handlers. A source line may have both a `bkGP` bookmark group and a `brkG` breakpoint group; neither replaces the other.

## Warning preferences

`WrnP` (`WarningPreferences`) is an optional group holding the project's choices in the IDE's Project > Analysis Warnings dialog, which decide what Analyze Project reports. It stores them as alternating `name` and `data` `Int ` records, one pair per warning:

```text
WrnPGrup
  nameInt   warning code
  dataInt   1 = reported, 0 = not reported
  ...       further name/data pairs
EndGInt
```

In XML the pairs are `ItemName` and `ItemData` children of `WarningPreferences` inside the `UIState` block; the `Int ` typing of `name` and `data` in this context is listed in [xojo-binary-xml-mapping.md](xojo-binary-xml-mapping.md). A code occurs at most once in a group. Pairs need not be sorted by code, and an IDE that loads a group keeps its set and order.

The codes correspond to the dialog's rows as follows. `Item1` and `Item2` are the dialog's own placeholders for the names a reported warning fills in. The default is the state in Xojo 2026r4 of a project that has no `WrnP` group.

| Code | Warning | Default |
| --- | --- | --- |
| 1 | Item1 is deprecated | on |
| 2 | Item1 is deprecated.  You should use Item2 instead | off |
| 3 | Old-style constructor methods are no longer supported.  You should use "Constructor" instead | on |
| 4 | Unknown pragma name | on |
| 5 | Converting from Item1 to Item2 causes a possible loss of precision, which can lead to unexpected results | off |
| 6 | Converting from Item1 to Item2 causes the sign information to be lost, which can lead to unexpected results | off |
| 7 | Performing a Item1 comparison on floating-point values can yield unexpected results due to their inexact binary representation. | off |
| 8 | Custom warning string (the text of a `#Pragma Warning`) | on |
| 9 | Item1 is an unused local variable | on |
| 10 | Item1 is an unused method parameter | on |
| 11 | Item1 is an unused event parameter | on |
| 12 | This property shadows one already defined by Item1 | on |
| 13 | This constant shadows one already defined by Item1 | on |
| 14 | Before 2014r3, this would have referred to the Item1, but now it refers to the Item2. | off |
| 16 | Show API 2 Desktop control deprecations | off |
| -2 | none; accompanies code 2 | off |

Code -2 has no row of its own. Toggling the row for code 2 inverts both values, so the two normally agree. Code 2 alone decides whether that row is checked and whether the warning is reported; the purpose of -2 is otherwise opaque. Code 15 is unassigned.

A missing group and a missing code mean different things. Without a `WrnP` group, every warning has its default. Within a group, a code that is absent is on, whatever its default, except that 16 is off. A writer that emits a group must therefore state 0 for each warning that is to stay off: a group that lists only code 2 also turns on 5, 6, 7 and 14. A group that states the defaults holds codes 2, 5, 6, 7, 14, 16 and -2, all 0.

## Source-control policy

Do not edit this file to add code constructs. Delete/ignore it when resolving merge conflicts and allow the IDE to recreate it. If a tool needs to preserve it, retain unknown records byte-for-byte, including ordering, padding, and group IDs.
