# Tagged-text generations

Xojo's line-oriented tagged text exists in two generations. Both are built from the same containers — `#tag` regions and `Begin`/`End` object blocks — described in [shared-text-grammar.md](shared-text-grammar.md). They differ in which regions and metadata fields are written, in a small number of value spellings, and in the file extensions used on disk. A reader that must accept projects of any age needs both vocabularies. A writer selects the designer vocabulary from the control class rather than from the file, and IDE output sometimes carries both spellings of a renamed property in the same block.

This document uses **legacy generation** for the `.rb*` companions and **current generation** for the `.xojo_*` companions.

## Extensions

| Item kind | Legacy generation | Current generation |
| --- | --- | --- |
| Language item (class, module, interface, app, build automation) | `.rbbas` | `.xojo_code` |
| Desktop window or container design | `.rbfrm` | `.xojo_window` |
| Menu bar | `.rbmnu` | `.xojo_menu` |
| Desktop toolbar | `.rbtbar` | `.xojo_toolbar` |
| Compiled icon resources | `.rbres` | `.xojo_resources` |
| File type set | `.rbbas` | `.xojo_filetypeset` |
| Multi-file project manifest | `.rbvcp` | `.xojo_project` |

A file type set is the one item whose container changed kind rather than only extension: the legacy generation stores it in a general-purpose `.rbbas` file whose sole content is a `#tag FileTypeSet` region, while the current generation gives it a dedicated extension. Determine the variant from the first outer tag in either generation, not from the extension.

The extension is a strong signal of generation but not a guarantee. A file carrying a legacy extension may still use current-generation designer key spellings. Route on content.

## The project manifest

The manifest grammar is identical across the two generations. Both normally open with the same `Type=`, `RBProjectVersion=` and `MinIDEVersion=` header lines and continue with the same `Kind=Name;relative-path;ID;ParentID;flag` member rows, in the same order, with the same item and parent ID spellings. A legacy-generation manifest is also observed without the `MinIDEVersion=` line, its member rows following `RBProjectVersion=` directly, so a reader must not require that line. Item IDs are stable across a generation change; they are not reissued.

Three things inside that stable frame do differ: the extension inside each member's relative path, the extension recorded for a `FileTypeSet` row, and the `RBProjectVersion` value. `RBProjectVersion` records the version of the writing IDE rather than the generation, so it is not a reliable generation test and must not be copied from an unrelated project.

Where present, `MinIDEVersion` is unchanged by a generation change.

One layout convention differs. In the legacy generation a module that owns a folder of children is commonly stored inside that folder, as `Parent/Module/Module.rbbas`; in the current generation the same module is stored beside the folder, as `Parent/Module.xojo_code`. Both generations accept either arrangement, since the manifest records the path explicitly, but rewriting extensions alone leaves a manifest whose module paths no longer match the paths the current generation would write.

## What is identical

The following carry over unchanged, and code that handles them needs no generation switch:

- The `#tag KIND` / `#tag EndKIND` region syntax, its nesting, and its tab indentation.
- The `Begin <class> <instance-name>` / `End` block syntax and its three-space designer indentation.
- Tab-indented source bodies inside source-bearing regions, and the blank-line and trailing-whitespace conventions within them. Whitespace shape is not a generation signal.
- Line endings. Both generations are predominantly LF, with carriage-return and CRLF files occurring in each. Line-ending style is a property of an individual file, not of a generation.
- `Flags = &h...` scope masks, including `&h0`, `&h1`, `&h21`, `&h1000` and their combinations.
- The `Inherits <name>` superclass form on a class declaration line. Class, module and interface declaration lines are otherwise identical, including their `Protected`, `Private` and `Public` prefixes.
- `#tag Constant` metadata and its serialization: `Name`, `Type`, `Dynamic`, `Default` and `Scope`, with `Default` written as a `\"`-opened escaped string and `Dynamic` spelled `True` or `False`.
- `#tag Note` bodies, which are unescaped indented text in both generations.
- `#tag EnumValues` children of a `ViewProperty`. Both generations write one quoted `"<value> - <caption>"` row per list entry, where `<value>` is normally the integer that row selects rather than its position: values need not be contiguous, ascending or unique, and a row's value can be empty, as in `" - Mixed"`. Negative values are observed only in current-generation files. Both generations attach the region to every `EditorType="Enum"` entry. In current-generation files it is also observed under entries with other editor types, among them `MultiLineEditor` and `Integer`, so a reader accepts the region under any editor type and a conversion copies it as stored.

## Region kinds

No `#tag` kind is confined to the legacy generation. The current generation adds kinds, and every legacy kind survives:

Present in both: `Class`, `Module`, `Interface`, `Window`, `WindowCode`, `Menu`, `Toolbar`, `FileType`, `FileTypeSet`, `BuildAutomation`, `Method`, `Property`, `ComputedProperty`, `Getter`, `Setter`, `Constant`, `Event`, `Hook`, `MenuHandler`, `ExternalMethod`, `DelegateDeclaration`, `Enum`, `EnumValues`, `Structure`, `Note`, `ViewBehavior`, `ViewProperty`.

Observed only in the current generation: `Using`, `DesktopWindow`, `DesktopToolbar`, `Session`, `Worker`, `ScreenCode`, `Report`, `ReportCode`, `WebPage`, `WebContainerControl`, `WebStyle`, `WebStyleStateGroup`, `MobileScreen`, `MobileContainer`, `IOSLayout`, `iOSLayout`, `IOSScreen`, `IOSView`, `IOSContainerControl`, `IOSLaunchScreen`, `Color`, `ColorGroup`, `MultiImage`, `ImageSpecification`, `ImageRepresentation`.

Most of these belong either to project families that the legacy generation did not target, or to container kinds whose legacy form is outside the scope of this document; their absence is therefore not a removal. Two are directly comparable, because both generations serialize them inside the containers described here:

- `Using` names a namespace import at the head of a language item. It has no legacy counterpart; a legacy file expresses the same code with fully qualified names and writes no region.
- `DesktopWindow` and `DesktopToolbar` are alternative outer tags for a window and a toolbar. A legacy window always opens with `#tag Window`; a current-generation window opens with either `#tag Window` or `#tag DesktopWindow`.

## Member metadata fields

The metadata that follows a member's tag kind gained fields and lost none:

| Field | Legacy generation | Current generation |
| --- | --- | --- |
| `Flags` | Yes | Yes |
| `Name`, `Type`, `Dynamic`, `Default`, `Scope` (on `Constant`) | Yes | Yes |
| `Name` (on `Enum`, `Structure`, `Note`) | Yes | Yes |
| `Type` (on `Enum`) | Yes | Yes |
| `Attributes` (on `Constant`, `Structure`) | Yes | Yes |
| `Attributes` (on `Enum`) | Not observed | Written, rarely |
| `CompatibilityFlags` | Rare, and only on `Method` | Common, and also on `Property`, `ComputedProperty` and `Constant` |
| `Description` | Not written | Written on `Method`, `Property`, `ComputedProperty`, `Constant`, `Event`, `Hook`, `Enum` and `DelegateDeclaration` |
| `Binary` (on `Enum`) | Not written | Written, rarely |
| `Name` (on `Using`) | Not applicable | Yes |

`Description` is the clearest generation marker in a language item: it is a current-generation field only. A legacy file has no place to store an Inspector description, so the information is absent rather than encoded elsewhere.

Compatibility expressions follow the same asymmetry. The legacy generation writes at most a bare target atom such as `TargetHasGUI`; the API-generation atoms `API1Only` and `API2Only`, the parenthesized target expressions, and the all-disabled form `CompatibilityFlags = false` belong to the current generation.

## Inspector behavior (`ViewBehavior`)

The `ViewProperty` field set is where the two generations differ most sharply.

| Field | Legacy generation | Current generation |
| --- | --- | --- |
| `Name` | Always | Always |
| `Group` | Almost always; the empty spelling is not written | Almost always; may be `""` |
| `Type` | Optional | Effectively always present |
| `InheritedFrom` | Common; names the ancestor that declares the property | Rare |
| `Visible` | Normally written only when `true` | Written as `true` or `false` |
| `InitialValue` | Normally written only when non-empty | Written, including as `""` |
| `EditorType` | Normally written only when non-empty | Written, including as `""` |

`InheritedFrom` and `Type` are complements rather than a rename. A legacy entry for an inherited property may carry `InheritedFrom` and omit `Type`, may carry both, or may carry `Type` alone for a locally declared property. A current-generation entry almost always carries `Type` and normally omits `InheritedFrom`, so the name of the declaring ancestor is not recorded. When rewriting a legacy entry that has `InheritedFrom` but no `Type`, the type must be resolved from the property declaration; it cannot be recovered from the entry itself.

The declaring ancestor can be a class that a plugin provides, whose declaration is not in the project. A current IDE that can resolve such an ancestor is observed to keep each entry inherited through it that carries `InheritedFrom`, including entries for properties that a framework class above the plugin-provided class declares, and each inherited entry of a list in which no entry carries `InheritedFrom`; it renames a kept `HelpTag` entry to `Tooltip`. It writes each kept entry without `InheritedFrom` and with the `Type` and `EditorType` of the property's current definition, replacing a stored editor type, and keeps the entry's stored `Visible`, `Group` and `InitialValue` values and its `EnumValues` rows, so a kept entry can state `EditorType="Integer"` followed by `#tag EnumValues`. In a legacy list, whose inherited entries carry `InheritedFrom`, an entry that carries `Type` alone is observed to be dropped when the class declares no property of that name, even where the ancestor declares one. A current IDE that cannot resolve the ancestor, as when the plugin that provides it is not installed, is observed to drop every entry inherited through it except `Name`, `Index`, `Super`, `Left` and `Top`, keeping only those five and the entries for properties that the class or a project ancestor declares; nothing in the file records the entries that were dropped. A conversion that cannot resolve such an ancestor has no declaration from which to supply a missing `Type`; it should keep each such entry as stored, `InheritedFrom` included, rather than drop it or invent a `Type`.

The other four rows are omission conventions, not vocabulary changes. Where the legacy generation normally omits a field, the current generation writes its empty or false spelling explicitly. `Visible=false`, `InitialValue=""`, `EditorType=""` and `Group=""` are therefore current-generation shapes, and their absence from a legacy entry does not mean the property is invisible or has no editor.

`Type` spellings are not normalized between the generations. Both spell the same Xojo type names, in mixed case — `Boolean` and `boolean`, `Double` and `double`, `Single`, `Integer` — and both leave user-defined class and enumeration names as written. Compare type names case-insensitively; do not rewrite them.

The entries a writer keeps are observed to keep their relative order within a `ViewBehavior` region, across the two generations and across a resave, but a writer can rename, add and drop entries, so an entry's position is not stable. A current IDE is observed to write the entries it renames, such as `Tooltip` for a stored `HelpTag`, and the entries it supplies from an ancestor class's definition as one run at the start of the list, ahead of the kept entries, so a renamed entry normally moves to the start of the list as well as changing its name. An entry it adds for a property the class itself declares follows the kept entries, and `LastControlIndex` on a `MobileContainer` subclass is placed directly after the `Index` entry when that entry leads the list and at the end of the list otherwise. Match entries by `Name`, not by position.

## Designer property values

Value spellings inside `Begin`/`End` blocks changed in four ways. Legacy spellings are still valid input and must be read, but should not be produced when writing current-generation files.

| Concern | Legacy spellings | Current spelling |
| --- | --- | --- |
| Color | `&hAARRGGBB` | `&cRRGGBBAA` |
| Color | `&hRRGGBB` | `&cRRGGBB`, six digits, no transparency byte appended |
| Color | a plain decimal integer such as `16777215` | `&cRRGGBB00`, eight digits, with an opaque transparency byte |
| Number | Exponent notation such as `3.99e+2` and `4.42e+2` occurs alongside plain decimals | Plain decimal only; exponent notation is not written |
| Unset object reference | `""` — for example `Backdrop = ""`, `MenuBar = ""` | `0`, except that a `DesktopMenuBar` or `iOSImage` reference the project holds as empty is written `""`, as is an empty reference held for a control whose class the writer cannot resolve |
| Unset boolean or number | `""` | The typed default, such as `False`, `0` or `0.0` |

A stored real may carry an exponent marker with no exponent after it — `0.0e+`, a mantissa followed by `e+` and nothing else. It is read as the mantissa alone, so a project holding it states `0.0` once written to tagged text; the truncated form belongs to the stored representation and is not a value the text format carries.

The empty-string convention is the largest single source of difference between the two generations, because the legacy generation uses one spelling — `""` — for the unset state of every property type, while the current generation writes a value of the property's own type. Do not translate a legacy `""` to a current-generation `""` without knowing the property's type.

Quoting of designer values is not uniform in either generation, and it is not a reliable generation signal. Integers, booleans and floating-point numbers occur both bare and quoted; quoted forms are more frequent in the current generation. Preserve the quoting an existing file uses rather than normalizing it.

Boolean spelling is unchanged. `True` and `False` dominate in `Begin` blocks in both generations, with lowercase `true` and `false` appearing in both; inside `ViewProperty` entries the lowercase spelling dominates in both, and quoted `"True"` and `"False"` appear in both.

## Designer property names and control classes

Many desktop control properties have two names — a classic spelling and a later alias — and the pair is a property of the **control class**, not of the tagged-text generation:

| Classic spelling | Later alias |
| --- | --- |
| `AcceptFocus` | `AllowFocus` |
| `AcceptTabs` | `AllowTabs` |
| `AutoDeactivate` | `AllowAutoDeactivate` |
| `UseFocusRing` | `AllowFocusRing` |
| `BackColor` | `BackgroundColor` |
| `HasBackColor` | `HasBackgroundColor` |
| `Border` | `HasBorder` |
| `CloseButton` | `HasCloseButton` |
| `MaximizeButton`, `MinimizeButton` | `HasMaximizeButton`, `HasMinimizeButton` |
| `FullScreenButton` | `HasFullScreenButton` |
| `MinWidth`, `MinHeight` | `MinimumWidth`, `MinimumHeight` |
| `MaxWidth`, `MaxHeight` | `MaximumWidth`, `MaximumHeight` |
| `Minimum`, `Maximum` | `MinimumValue`, `MaximumValue` |
| `TickStyle` | `TickMarkStyle` |
| `ListIndex` | `SelectedRowIndex` |
| `Frame` | `Type` |
| `Placement` | `DefaultLocation` |
| `TextAlign` | `TextAlignment` |
| `TextFont`, `TextSize`, `TextUnit` | `FontName`, `FontSize`, `FontUnit` |
| `HelpTag` | `Tooltip` |
| `LimitText` | `MaximumCharactersAllowed` |
| `Mask` | `ValidationMask` |
| `Styled` | `AllowStyledText` |
| `ScrollbarVertical` | `HasVerticalScrollbar` |
| `EnableDrag` | `AllowRowDragging` |
| `TabStop` | `AllowTabStop` |
| `Mode` | `RunMode` |
| `ButtonStyle` | `MacButtonStyle` |

`Hint` is not a member of this table. It is the placeholder text of a text-entry control and is unrelated to `HelpTag`, which is the hover help; a block states both, and only text-entry classes state `Hint` at all.

The class name predicts which spelling a block carries but does not determine it. A `Begin Label` block normally uses the classic spellings unless a binary or XML save has renamed them, a `Begin DesktopLabel` block normally uses the aliases, and the same tendency holds for `Window` against `DesktopWindow`, `PushButton` against `DesktopButton`, `TextField` against `DesktopTextField`, and the rest of the `Desktop`-prefixed family. But either spelling occurs on either class: a `Begin RadioButton` block may carry `TextSize` or `FontSize`, and a `Begin DesktopLabel` block may carry either as well. What a block carries depends on the class and on the writer that last saved the project. A current IDE saving in the binary or XML format is observed to write each control property under the name that the current Inspector definition of the control's class uses, whether or not the item is open in an editor. It normally renames a stored spelling where the two differ, and the two formats agree control for control. Its tagged-text save is observed to follow the class family instead. A `Desktop`-prefixed class, or a class derived from one, is written with the names of its current definition for most pairs, in place of a held classic spelling or beside it, while a classic control class such as `PushButton`, `Label`, `RadioButton` or `TabPanel` normally keeps the spelling the project holds, even on a `DesktopWindow`. A property the writer supplies because the project does not hold it takes the name the current definition uses, such as `FontUnit` on a classic `Label`. The tagged-text save also writes the alias in place of a held classic spelling in the own properties of a `WebPage` and on a `Timer` placed on a mobile screen; in the own properties of a classic `ContainerControl` both outcomes are observed, and what governs the choice is not established. A project that has never been through a renaming writer keeps the older names.

A class's current definition need not use the alias for every pair, so one block can state classic and current names side by side:

- After a binary or XML save, a classic control class states `TabStop` beside `Tooltip` and `AllowAutoDeactivate`, and `DesktopHTMLViewer` states `Tooltip` beside `AutoDeactivate`. `TabStop` is observed to be kept rather than renamed on most desktop and web control classes, and tagged text can state `TabStop` where the binary form holds `AllowTabStop`.
- A class that has no alias for a property, such as a report control's `TextFont` or `BackColor` or a mobile control's `TextFont`, keeps the classic name.
- A control class that a plugin provides, and a project class derived from one, carries the names the plugin declares, which need not follow the table: such a class can state `Tooltip` beside `AutoDeactivate`, `AcceptTabs` and `TabStop`. A writer that has the plugin is observed to write `Tooltip` for a stored `HelpTag` on such a control and to keep the other three, whether or not its item is open in an editor.
- A writer that cannot resolve a control's class, as when the plugin that provides it is not installed, is observed to rename none of the properties the project holds for that control.
- A classic `Window` that holds the classic spelling of a pair is observed to keep it beside the alias that a binary or XML save adds, and tagged text states only the classic spelling of that pair.

A writer must not normalize such a mixture, and a reader must not take it for a sign of a damaged or hand-edited file.

A reader must therefore accept both spellings on every class and must not treat one as invalid on the strength of the class name. Read the `Begin` class name rather than the file extension as a guide, but do not rely on it as a rule.

The renaming is not exhaustive, so the pairing cannot be inferred from a spelling rule. `Caption` on a button or group box, `Text` on a label or text field, `Value` on a checkbox, and the misspelled `Resizeable` on a window are all carried into the `Desktop`-prefixed classes unchanged. Only the pairs listed above are defined.

A block may carry both members of a pair. Their values normally match but need not: a writer is observed to add an alias beside a held classic spelling at the alias's default value, and a block can state `TextSize = 12.0` beside `FontSize = 0.0`. Which member governs when the two differ is not established. This is a compatibility superset, not an inconsistency; preserve both rows.

Control class names themselves follow the same pattern. `StaticText` is observed only in the legacy generation, having been superseded by `Label`. The `Desktop`-prefixed classes — `DesktopWindow`, `DesktopLabel`, `DesktopButton`, `DesktopCheckBox`, `DesktopTextField`, `DesktopTextArea`, `DesktopListBox`, `DesktopCanvas`, `DesktopMenuItem`, `DesktopPopupMenu`, `DesktopProgressBar`, `DesktopContainer`, `DesktopScrollBar`, `DesktopToolbar` and their siblings — are observed only in the current generation, alongside the `Web`- and `Mobile`-prefixed families. Class names are not interchangeable: a class name determines which property vocabulary, `ViewBehavior` entries and event signatures are legal for the block.

## Constructs with no counterpart

When a construct exists in one generation only, the other generation writes nothing for it rather than substituting an equivalent. Consequences for a tool that rewrites one generation into the other:

- Converting current to legacy loses `Description` text, `Using` imports, API-generation compatibility expressions, and any item whose kind has no legacy container.
- Converting legacy to current loses the `InheritedFrom` ancestor name, and requires a `Type`, resolved from the property declaration, for every `ViewProperty` that lacked one. An entry whose declaration cannot be resolved is kept as stored instead, as described under [Inspector behavior](#inspector-behavior-viewbehavior).
- A legacy file type set must be moved from a `.rbbas` container into a `.xojo_filetypeset` container, and the manifest path updated accordingly.

Neither direction is lossless, so neither should be performed by mechanical extension rewriting.

## Reading rules

1. Accept both vocabularies on input. Resolve a designer key against the enclosing `Begin` class, not against a global table: a few names, `Type` and `Value` among them, denote different properties on different classes.
2. Choose output property names per block from its `Begin` class rather than once per file, and do not normalize a block that mixes classic and current names.
3. Do not treat an omitted `ViewProperty` field as equivalent to its written empty spelling. In the legacy generation omission is the normal encoding of the empty state; in the current generation the empty spelling is written out.
4. Do not treat a designer `""` as a string when the property is an object reference, a boolean or a number.
5. Preserve quoting, exponent notation, color notation and duplicate compatibility keys exactly as found when round-tripping a file you are not deliberately converting.
