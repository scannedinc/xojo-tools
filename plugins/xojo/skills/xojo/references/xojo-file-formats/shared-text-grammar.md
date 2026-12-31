# Shared grammar of Xojo text-project files

Most Xojo project companions are line-oriented text assembled from two simple containers: `#tag` regions and `Begin`/`End` object blocks. This document covers the syntax shared by `.xojo_code`, `.xojo_window`, `.xojo_menu`, `.xojo_report`, `.xojo_toolbar`, `.xojo_image`, `.xojo_color`, and `.xojo_filetypeset`. The same two containers are used by the legacy tagged-text generation — `.rbbas`, `.rbfrm`, `.rbmnu`, `.rbtbar` and `.rbres` — whose region kinds, metadata fields and value spellings differ in the ways described in [xojo-code-generations.md](xojo-code-generations.md).

A file's lines end in any one of the three conventions — line feed, carriage return plus line feed, or bare carriage return — and one project may hold files of all three. Re-saving, including Save As, keeps each file's own convention rather than converting it. A parser must accept all three, and a writer that reproduces a file byte for byte must keep the file's convention rather than normalize it.

## `#tag` regions

A region starts with `#tag KIND`, may carry comma-separated metadata, and ends with the matching `#tag EndKIND`:

```text
#tag Class
Protected Class Example
	#tag Method, Flags = &h0
		Sub Run()
		End Sub
	#tag EndMethod
End Class
#tag EndClass
```

Regions nest. Indentation normally reflects nesting, but parsers should match tag kinds rather than depend on a fixed number of tabs. Tag spelling is not uniform across kinds: both `#tag IOSLayout` and `#tag iOSLayout` occur, and which one an item uses is determined rather than arbitrary — see [xojo-code-ui.md](xojo-code-ui.md). Localized-constant children use capitalized `#Tag Instance`.

The metadata after a tag kind is not general CSV. Known fields include `Flags`, `CompatibilityFlags`, `Description`, `Name`, `Type`, `Dynamic`, `Default`, `Scope`, `Attributes`, and `Binary`. `Description` is written only by the current tagged-text generation, and `CompatibilityFlags` is common there but rare in the legacy one; a reader of legacy files must not require either. A comma inside a metadata-serialized value is escaped as `\x2C`, so split only on unescaped metadata commas. This does not apply to the Xojo source declaration inside a region: commas there remain ordinary source punctuation.

## Blank lines between regions

Blank lines inside a code region are structural. A code region — the body of `#tag Class`, `#tag Module`, `#tag Interface`, `#tag WindowCode`, `#tag ScreenCode` and their relatives — holds its item regions in runs of one kind at a time, and the blank lines mark where one run ends and the next begins:

- no blank line before the first item region;
- one blank line between two item regions in the same run;
- two blank lines wherever the run changes.

Stored properties and computed properties form a single run, and so do methods, external methods and delegate declarations. Every other item kind is a run of its own: implemented events, event definitions, menu handlers, constants, enumerations, structures, notes, and `#tag Using`. A closing `#tag ViewBehavior` counts as one more run, so two blank lines separate it from the item above it and none precede it when it is the region's only content. One pair of runs is the exception: a `#tag Using` region that follows an enumeration is separated from it by one blank line, as if the two were one run. After a constant, a property, a method or a structure it takes the usual two.

The runs stand in one order: implemented events, menu handlers, methods, event definitions, notes, properties, constants, structures, enumerations, `#tag Using`, and `#tag ViewBehavior` last. A region holds at most one run of each kind, so two items of one kind are never separated by an item of another. A writer adding the first item of a kind to a region places its run at that kind's position in this order, and a writer adding an item of a kind the region already holds adds it to the existing run.

A language item need not carry a `#tag ViewBehavior` region at all, and its absence is a property of the file rather than of the item: a class, module, interface or designer may state one or state nothing. The run break survives the region either way. A class that holds item regions and states no `ViewBehavior` still closes on the two blank lines that would have separated the last run from it, so `End Class` follows two empty lines; a class that holds no item regions closes immediately, with none. A reader must not treat the missing region as an error, and a writer must not add one, because the binary and XML forms carry an Inspector schema on every such item whether or not the text stated it—their having one is no evidence that the text did. Toolbar and report companions, and iOS layout companions under any of the layout's three tags, are observed never to state the region, although the binary and XML forms carry Inspector entries for those items; [xojo-toolbar.md](xojo-toolbar.md), [xojo-report.md](xojo-report.md) and [xojo-code-ui.md](xojo-code-ui.md) give their shapes.

`#tag Class`, `#tag Module` and `#tag Interface` close immediately after their last region: no blank line stands between it and `End Class`, `End Module` or `End Interface`. A designer's `#tag WindowCode` or `#tag ScreenCode` instead closes on two blank lines when it holds any item region, and closes immediately when it is empty.

At file scope in a designer companion the order is the designer block, one blank line, the `#tag Breakpoints` region and another blank line when a web item has [layout breakpoints](xojo-code-ui.md#layout-breakpoints), the code region, one blank line, then the `#tag Events` regions written one after another with no blank line between them, and finally `#tag ViewBehavior` immediately after the last of them—or one blank line after the code region when the file has no `#tag Events` region at all. A legacy `Window` with control bindings places its `#tag Bindings` region directly after the blank line that follows the code region, and its first `#tag Events` region follows `#tag EndBindings` with no blank line; see [xojo-window.md](xojo-window.md#control-bindings).

Blank lines inside a source body are a different thing: they belong to the source, are stored line for line, and carry no layout meaning. The separators above are stored nowhere — neither the Xojo Binary Project nor the Xojo XML Project has a record for them — so a writer emitting text reconstructs them from the kinds of the items it writes.

## `Begin`/`End` blocks

Designer objects use nested blocks:

```text
Begin DesktopWindow MainWindow
   Width = 600
   Begin DesktopButton SaveButton
      Caption = "Save"
   End
End
```

The start line is normally `Begin <class> <instance-name>`, where the instance name is the remainder of the line and can contain spaces (for example the `Mac OS X` build-step list). Some report bands have an empty class position (`Begin  PageHeader`), and `ScreenContent` uses `End ScreenContent` rather than a bare `End`. Property spacing is cosmetic: all of `Key=Value`, `Key = Value`, and aligned `Key          =   Value` occur.

The same key can occur repeatedly. In particular, mobile controls use one `AutoLayout = ...` row per constraint. Preserve order and duplicates.

### Two spellings of the same property

A group of appearance properties has two names, an older and a current one: `TextSize`/`FontSize`, `TextFont`/`FontName`, `TextUnit`/`FontUnit`, `HelpTag`/`Tooltip`, `AutoDeactivate`/`AllowAutoDeactivate`, `TextAlign`/`TextAlignment`, `TabStop`/`AllowTabStop`, `Mode`/`RunMode` and `ButtonStyle`/`MacButtonStyle`.

Both forms occur in tagged text, and both occur on the same class, so the class name does not determine which one a block carries. A `Begin RadioButton` block may carry either `TextSize` or `FontSize`. Which one it carries depends on what the project holds and on the writer, in ways that are observed rather than established. A binary or XML save by a current IDE writes the current name wherever the control's framework class defines the pair, on classic and `Desktop`-prefixed classes alike, so a project that has been through such a save holds the current name there; a property of the same name that a project class declares itself is not one of these pairs and keeps its name. A tagged-text save does not always state the spelling the project holds. On a control whose class is a `Desktop`-prefixed framework class, it states the current name of each pair the class defines even where the project holds only the older one, and may state the older name beside it; a class that defines only the older name, as `DesktopHTMLViewer` does for `AutoDeactivate`, keeps it. On a web control it states `Tooltip` where the project holds only `HelpTag`, alone or beside `HelpTag`. On a classic desktop control, such as a `PushButton` or a `Timer`, it normally states the spelling the project holds. `TabStop`/`AllowTabStop` follows neither the binary-save rule nor the tagged-text one: a writer can state `TabStop` where the project holds `AllowTabStop`, and a tagged-text save can keep `TabStop` where a binary save writes `AllowTabStop`.

A writer renames a property only on a control whose class it can resolve, and on a class a plugin provides it renames fewer pairs. A control whose class a plugin provides, or whose class inherits from such a class, keeps `HelpTag` through a save by an IDE that does not have the plugin, wherever that save still writes the control's properties, and carries `Tooltip` once saved by an IDE that has it, so one project can hold `HelpTag` on some controls and `Tooltip` on others. Resolving such a class does not rename its other pairs: `AutoDeactivate` and `TabStop` keep their older names, so one block can state `Tooltip` beside `AutoDeactivate`, and one project can hold `AutoDeactivate` on those controls beside `AllowAutoDeactivate` on framework controls. Older and current spellings can be mixed within one block and within one project.

A reader must therefore accept both spellings for these properties and must not treat one as invalid. A writer must preserve the spelling it was given rather than normalizing to either form, because doing so would change the file for every project that had the other.

A block usually carries one of the two, but it may carry both, and a reader must not treat a block that states both as malformed. Where both are present the values agree, and both rows are preserved rather than collapsed. The both-form is confined to the current-generation classes for the font and text-alignment pairs, and occurs on classic-named classes as well for `HelpTag`/`Tooltip` and `AutoDeactivate`/`AllowAutoDeactivate`.

Two further pairs belong to single control families, and they do not follow the rule above in full. A classic `CheckBox` names its three-state value `State` or `VisualState`, and a classic `PagePanel` or `TabPanel` names its selected panel `Value` or `SelectedPanelIndex`. A reader must treat each pair as one property, on the classic and the `Desktop`-prefixed classes alike.

In observed files a classic `CheckBox` block never states both `State` and `VisualState`, and a legacy-generation block may state neither. Where the project holds the value as `State`, the block states `State` whatever the box's value. Where it holds `VisualState`, the block states `VisualState` when `Value` is `False`, and states `State = 1` with no `VisualState` line when `Value` is `True`; the choice follows `Value` rather than the stored state, so a project holding `VisualState = 1` beside `Value = False` is written with `VisualState = 1`. Where the project holds neither, the block states `VisualState` when `Value` is `False`. A classic block never pairs `Value = True` with an unchecked or mixed state. A binary likewise holds at most one of the two names on a classic `CheckBox`; binaries written by one release may hold either, and a binary save may rewrite `State` as `VisualState` on every classic `CheckBox` in the project, whatever the project held before. A `DesktopCheckBox` block may state `State`, `VisualState` or both, and a `State` line beside `VisualState` may carry its value quoted, as `State = "0"`. On either class `Value = False` may stand beside `VisualState = 1`; only a `DesktopCheckBox` pairs `Value = True` with an unchecked `VisualState`.

A classic `PagePanel` or `TabPanel` is observed to state its selected panel as `Value` and never as `SelectedPanelIndex`, even where the project holds `SelectedPanelIndex`, which a binary saved by a current IDE does for a classic `PagePanel`. A `DesktopPagePanel` states `Value`, and may state `SelectedPanelIndex` beside it; where it states both, `SelectedPanelIndex` is `0` whatever `Value` states, so the two need not agree. A `DesktopTabPanel` states `Value` alone.

### Item order inside a code region

A code region states its constants, its methods, its properties, its menu handlers, its enumerations, its structures, its event definitions, its notes and its `#tag Using` regions each in name order, using the same comparison a `Begin` block uses for its properties: case-insensitive, with an underscore sorting after every letter. `MakeObjectFromClassMethod` therefore precedes `m_blackColor`, and `ExecuteJavascriptXC` precedes `ExecuteJavascript_Result`. Stored and computed properties share one run and are ordered together, so a `#tag ComputedProperty` may stand between two `#tag Property` regions.

Overloads share a name and are ordered among themselves by their parameter lists, each read as a single text: one class states `IndexOf` for a `DesktopRadioGroup`, then a `RowSet`, then a `WebRadioGroup`, where the project holds them in another order entirely. An external method is ordered by its parameter list in the same way.

The text of a list is built from its parameters in order:

- A parameter is written as its declared type, followed by `()` when it is an array and by ` = ` and its default value when it has one. Its name is left out. The `()` counts wherever the declaration puts it, on the name or on the type.
- The parameters are joined with a comma and a space, and the list is closed with `)`. An empty list is `)` alone.
- A modifier is part of the text only as the first word of the list, and only when it is `ByRef`, `ByVal`, `Extends` or `Assigns`: `ByRef value As Integer` reads `ByRef Integer`. A second modifier on the first parameter is dropped, so `Extends ByRef value As Int64` reads `Extends Int64`, and so is every modifier on a later parameter. `Optional` and `ParamArray` are dropped wherever they stand, so an `Optional Boolean` reads as a plain `Boolean`.

Two texts are compared character by character without regard to case. Because a list is one text, the character that ends a parameter decides between two lists that agree up to that point, and those characters order as space, `(`, `)`, comma. The rest follows from that:

- A parameter with a default precedes the same type without one, whatever follows either: `opacity As Double = 1.0, respectFlipped As Boolean = True` precedes `opacity As Double`.
- Two defaults of one type are ordered by their values as written: `value As Integer = 1` precedes `value As Integer = 2`.
- An array precedes a scalar of the same type, and a scalar with a default precedes both: `value As String = ""`, then `values() As String`, then `value As String`.
- A list precedes a longer one that opens with the same parameters. The number of parameters otherwise plays no part: a class states `Constructor` for a `Color`, then for four `Integer`s, then for a `Ptr`.

Reading a modifier only at the head of the list is what reconciles orders that look contradictory. `ByRef value As Integer` precedes `value As Double` while `value As Boolean` precedes `ByRef value As Variant`, because both are compared with the modifier in front. `first As Integer, second As Color` precedes `first As Integer, ByRef second As Variant`, because there the modifier is not read. `Assigns value As Variant` precedes `value As Boolean`, while `key As String, value As Boolean` precedes `key As String, Assigns value As Variant`.

A method's scope is not part of the text: a `Private` overload takes its place like any other. `theColumns() As String` precedes `paramarray columns As String` because the `ParamArray` form carries no `()` and is therefore the scalar of that pair; where both forms carry `()`, the two tie and the order the project holds stands.

Overloads whose parameter lists tie are ordered by return type: `Operator_Convert() As Double` precedes `Operator_Convert() As Int64`, which precedes `Operator_Convert() As String`, whatever order the project holds them in. The return types are compared without regard to case, so `As alpha` precedes `As Zeta`, and a scalar return precedes an array of the same type: `As String`, then `As String()`. A method with no return type precedes the rest, so `Sub RunModal()` precedes `Function RunModal() As Integer`. Two lists that differ only in that one marks a later parameter `Assigns` have the same text and are ordered the same way: `Sub Value(key As String, Assigns value As Variant)` precedes `Function Value(key As String, default As Variant) As Variant`. Overloads that tie on return type as well keep the order the project holds.

The order is per run, and a run is a section rather than a single kind. Methods, external methods and delegate declarations share one section and are ordered together, so a delegate declaration standing between two methods does not divide them; stored and computed properties share another. No item moves across the blank lines that separate one run from the next.

A type's own implemented events are ordered by name with everything else. A control's handlers are not: the regions inside `#tag Events <control-name>` keep the order the project holds them in, and sorting them is wrong.

### Property order inside a `Begin` block

A `Begin` block lists its properties in one order, case-insensitive by name with an underscore sorting after every letter. A constraint row is an `AutoLayout` property line and takes its place among the rest rather than trailing them; several rows share the one name and keep their own relative order. `LockedInPosition` is a property line like any other and sorts with them, and so is `Compatibility`: it leads a block only where no other property name sorts before it.

The property is never written with an empty value where it would carry a constraint: a control with no constraints states no `AutoLayout` line at all.

Report bands and their controls follow the same order, except that a band states `Type` first. Five families do not follow it, and state their fields in a fixed sequence rather than by name: toolbar buttons ([toolbar format](xojo-toolbar.md)), menu items ([menu format](xojo-menu.md)), database connection sets ([database connection format](xojo-database-connection.md)), build steps ([build automation](xojo-code-build-automation.md)) and the content nodes of a mobile layout ([layout format](xojo-code-ui.md)). A writer must not sort the fields of these blocks.

### The declared type decides a value's form

A designer property's declared type, not its value and not its name, decides how the value is written.

- A property declared `String` or `Text` is quoted, and a property declared anything else is bare; the lower-case spellings follow the same rule, so `string` is quoted and `boolean` or `single` is bare. This governs a value the item stores; an empty stored value takes the empty form of its declared type, described below. A constant reference standing in for a numeric value, `#` followed by the constant's name, is observed to be quoted all the same, as in `Port = "#kPort"`; the referenced constant need not be dynamic.

The declared type is the one the project records, and it need not be the property's natural type. A window may declare `LiveResize` either `Boolean` or `String`, and tagged text written from it states `LiveResize = True` or `LiveResize = "True"` to match; a control may likewise declare `Scope` a `String` and state `Scope = "0"`. Each form is correct for the project it comes from. A reader must accept a quoted value on a property whose natural type is `Boolean` or numeric, and a writer working from a binary states the value by the type the binary declares; it must not correct the quoting from its own knowledge of the class.

In observed files, a binary saved by a Real Studio IDE stores its designer property records with no declared type, although the owning class's `ViewBehavior` entry may state one, as it states `Boolean` for `LiveResize`. When such a project is saved again, each property receives the type that the saving IDE's Inspector schema gives it, or, on a control whose class a plugin provides, the type the plugin's schema gives it, and `String` where no schema has an entry for the property; the `ViewBehavior` entry does not decide it, and a window's `ViewBehavior` entry for `LiveResize` is dropped. A property the framework has retired, such as `Window.LiveResize`, is declared `String`, and a later save keeps that declaration. Some properties it has not retired, such as `Scope`, are declared `String` as well, on classic controls and on controls whose class a plugin provides alike, but that declaration is not fixed: a later save may keep it or replace it with the schema's own type.

An IDE that cannot resolve a control's class, as when the plugin that provides it is not installed, has no schema for the control and is observed to declare every one of its definitions that records no type as `String`; see [fallback property metadata](xojo-window.md#fallback-property-metadata). One project can therefore yield tagged text that states `Height = 23` and `Enabled = True` when its binary was saved by an IDE that had the plugin, and `Height = "23"` and `Enabled = "True"` when it was saved by one that did not, while both state `Scope = "0"`. The two spellings differ only on definitions that were stored without a type, wherever the control's stored definitions are written at all.

Tagged text records no declared type, so a producer rewriting tagged text must supply one, and it makes the same choice: a property its schema does not define is quoted, so a source that states `LiveResize = False` is written back as `LiveResize = "False"`. A writer that has neither a declared type nor a schema for the property must preserve the form its source states.

- A property declared `Color` is written as a `&c` literal, so a stored `0` becomes `&c00000000`. A property declared `ColorGroup` holds a reference rather than a color: a plain number in one is an index and stays as it stands, while a `&h` or `&c` literal it may also hold keeps the `&c` form. `TextColor = 0` and `ColorOff = 0` are both ordinary, and neither can be told from the other by name.
- A designer property the item stores with an empty value is written as the empty form of its declared type: `False` for `Boolean`, `0` for `Picture`, and `0` for an enumeration the framework defines, whether its type is named bare, as `TextAlignments` or `FontUnits`, or qualified, as `Class.Members`. A `ColorGroup` is written with nothing after the `=`. `String` and `Text` are written `""`, and so are the `DataField` and `DataSource` types and the object types `DesktopMenuBar` and `iOSImage`. `AutoLayout`, declared `Custom`, is not written from its stored value at all: its lines are the control's constraint rows, described under [Property order inside a `Begin` block](#property-order-inside-a-begin-block). Observed files also write a property declared `single` and stored empty as `0.0`, and one stored as a whole number with its decimal point, so a stored `100` is written `100.0`, and a `FolderItem` stored empty with nothing after the `=`. A property whose declared type is an enumeration the project itself defines is observed to be written `""` when the item stores no value for it, whether the type is named bare or qualified, and whatever the class's superclass; a value the item does store keeps its stored form, which is normally the member's number.

The form depends on what the item stores as well as on the type. An object reference stored as `0` is written `0`, so a window without a menu bar usually states `MenuBar = 0`; `MenuBar = ""` is the same property stored empty, and both occur in current-generation files. A `Picture` reference is written `0` whether it is stored as `0` or empty. `Backdrop = ""` is observed in current-generation files too, on an instance whose class defines no `Backdrop` property: there the property is declared `String`, like the instance's other properties that its class does not define, such as `DoubleBuffer = "False"`, and is not an empty `Picture` reference.

The declared type is Inspector metadata. A Xojo Binary Project records it, except in a definition that an older writer stored without a type; the Xojo XML Project does not, so a conversion that passes through XML cannot recover which form a given property should use.

### A class may state one property twice

A `Begin` block states a property once per declaration in the class's hierarchy rather than once per value. Where a class declares the same property at two levels, an instance carries the line twice, both copies holding the one value the project stores. `iOSMobileTable` does this with `EditingEnabled`, and so does the legacy `iOSTable` in current output; some earlier releases state the line once on an `iOSTable`.

Some geometry lines on a mobile screen are observed doubled as well, as adjacent lines holding the one value the project stores once. There, a control whose class a plugin provides states `Left` and `Top` twice and `Height` and `Width` once, and a placeholder written for a control whose class the saving IDE could not resolve states all four twice; see [the placeholder form](xojo-window.md#the-placeholder-form). In current output, each doubled geometry line on a mobile screen is one whose property definition in the binary form records an empty Inspector group, but a control on a desktop window states each geometry line once whatever its group. Some earlier releases also state all four twice for a non-visual control on an iOS mobile screen, such as a `URLConnection`, where a current IDE states each at most once, so doubled geometry lines do not by themselves mark an unresolved class. A reader takes each value once and must not treat the second line as a conflicting value.

### Two generations of mobile designer

A mobile screen or container is written in one of two forms, and a file uses one or the other throughout.

| | Android target | iOS target |
|---|---|---|
| code region | `#tag ScreenCode` | `#tag WindowCode` |
| `Device`, `Orientation` | padded like every other property | written `Device = 1`, with single spaces |

The padding follows the project rather than the designer family: in an iOS project every designer writes those two properties unpadded, whether it is a screen, a container, a launch screen or a legacy view, and in an Android project every one of them pads. No file mixes the two.

`Device` and `Orientation` are not Inspector properties and are stored as records of their own. The record naming the device differs between the generations, and both are written as `Device`.

A screen states both. A container states `Orientation` always, and states `Device` only on the iOS side: an Android container states none.

### Which control a control is nested inside

Two properties name a control's container, and they are not interchangeable. `Parent` is the one the nesting follows: a control whose `Parent` names another control is written inside that control's `Begin` block. `InitialParent` agrees with `Parent` wherever both are set, but a control nested inside another may carry only `Parent`, so a reader that consults `InitialParent` alone will place such a control at the top level.

The nesting is stated, not derived. It is not recoverable from the controls' positions, and a control need not sit within its parent's bounds.

A control that belongs to a control set is addressed as `Name$Index`, so a child of the member at index 0 names `GroupBoxes$0`. A control outside any set is addressed by bare name.

### Control-set index

A desktop or web designer states `Index` on every control, carrying the sentinel `-2147483648` where the control is not part of a control set. A mobile or iOS designer states no `Index` line at any nesting level.

### A type's compatibility condition

A class, module or interface states its own compatibility condition as `#tag CompatibilityFlags` **inside** its body: indented one tab like a member region, standing after the declaration and any `Inherits` or `Implements` line, and before the first member. It is not written outside the declaration, and a type available on every target states nothing.

This is distinct from the `CompatibilityFlags` field that a member region carries in its own `#tag` metadata.

### Which root blocks state a compatibility condition

A designer's root block states `Compatibility`, empty when the item is available on every target, in these families only: mobile screens and containers, web pages and containers, and legacy iOS views, containers and launch screens. A desktop window, an iOS layout, a class, a module and an interface state no such line.

## Scalar values

Observed scalar spellings include:

| Kind | Examples | Notes |
| --- | --- | --- |
| Boolean | `True`, `False`, `true`, `false` | Casing varies by subformat. |
| Decimal integer | `0`, `-2147483648`, `726177791` | Designer references use signed 32-bit decimal representations. A 32-bit value may also be stated in its unsigned spelling: `Index = 2147483648` occurs where the sentinel is elsewhere spelled `-2147483648`, both naming the bit pattern `0x80000000`, and re-saving keeps the stated spelling. |
| Hex integer/bitmask | `&h21`, `&h00000000548D0FFF` | Xojo notation. Width is significant for project IDs. |
| Floating point | `50.00`, `+1.00`, `0.3800000000000000044409`, `3.99e+2` | Do not shorten designer values merely for aesthetics. Exponent notation occurs in legacy-generation designer files; current-generation files write plain decimals only. |
| String | `"Save"`, `""` | Designer strings are quoted. |
| Empty | `BackgroundColor =`, `MenuBar = ""` | Empty is distinct from absent. Legacy-generation designer files write `""` for the unset state of an object reference, boolean or number, where current-generation files write the empty form of the declared type, such as `0` or `False`; a current file still writes `""` for an empty `DesktopMenuBar` or `iOSImage` reference. See [The declared type decides a value's form](#the-declared-type-decides-a-values-form). |
| Color | `&cRRGGBBAA`, `&cRRGGBB`, `LabelColor`, `0` | In `&c` notation the last byte is transparency; `00` is opaque. The six-digit form omits the transparency byte and denotes the same value as the eight-digit form ending `00`; both occur in current IDE output, and re-saving keeps the stated spelling. A color value is never quoted. Where a property references a color group rather than holding a color, the value is the group's name or its index written plainly, so `TextColor = LabelColor` and `TextColor = 0` are both ordinary. Legacy-generation designer files also spell a color as `&hRRGGBB`, as a plain decimal integer, or as a quoted `"&cRRGGBB"`. |
| Reference | `Icon = 204128255` | Usually the low 32-bit project ID pattern rendered as signed decimal. |

Designer strings use backslash escapes such as `\n` and carry non-ASCII bytes unescaped. Constant metadata uses a different serialization: a string starts with `\"` and ends with `"`. Preserve unknown escapes byte-for-byte. The IDE does not: when Xojo 2026r4 reads a designer string, it drops a backslash that starts no known escape and keeps the character after it, so `"a\xZb"` is saved again as `"axZb"`, and it drops a backslash that ends the string.

A constant's `Default` and an instance's `Definition` are escaped byte by byte:

- Tab, line feed, carriage return, backslash, double quote, apostrophe and question mark take the named forms `\t`, `\n`, `\r`, `\\`, `\"`, `\'` and `\?`. An apostrophe and a question mark carry their escapes even though neither is a delimiter.
- Comma is written `\x2C` and equals `\x3D`.
- Every byte at or above `0x80` is written `\xNN` with two uppercase hexadecimal digits, one escape per byte. A UTF-8 character therefore appears as the escapes of its encoded bytes (`ø` is `\xC3\xB8`), and these two fields never contain a raw non-ASCII byte.
- Every other printable ASCII byte is written as itself.
- Backspace and form feed are observed to take the named forms `\b` and `\f`, and bytes `0x00` and `0x01` to be written `\x00` and `\x01`.

How the remaining control bytes (`0x02` to `0x07`, `0x0B`, `0x0E` to `0x1F`, and `0x7F`) are written is not established; a reader should accept either a named escape or `\xNN` for them. A reader decodes each `\xNN` to one byte, not to a code point, and unescaping yields the stored bytes exactly. The `Attributes` field is the exception to this rule; it escapes only equals and comma, as described under [Descriptions, attributes and comments](#descriptions-attributes-and-comments).

Designer strings and source lines carry bytes at or above `0x80` as stored, so a stored designer string that is not valid UTF-8 is observed to produce a companion file that is not valid UTF-8. Constant metadata is unaffected, because it escapes every byte at or above `0x80`. A reader must accept and preserve such bytes rather than reject the file or substitute replacement characters.

## Source item flags and scope

Methods, stored properties, computed properties, delegates, external methods, enums, and structures carry a `Flags = &h...` value. The following scope correlations are established across these member kinds:

| Flags | Declaration form | Practical meaning |
| --- | --- | --- |
| `&h0` | no access keyword | Public/default scope |
| `&h1` | `Protected` | Protected scope |
| `&h21` | `Private` | Private scope |
| `&h4` | public properties also exposed in the control Inspector | Public plus an Inspector-related bit; only two examples |
| `&h1000` | legacy high bit combined with an ordinary scope value | Historical method metadata; preserve it, but do not infer it from inheritance |

Do not compute flags solely from this table. The source declaration is the clearest scope signal, and unknown bits may carry IDE state. When changing scope, use a same-kind IDE-produced example; otherwise preserve the full mask.

`Shared` is source syntax, not a separate tag field:

```text
#tag Method, Flags = &h0
	Shared Function Create() As Thing
#tag EndMethod
```

The same applies to extension methods (`Extends`) and assigning setters (`Assigns`): they are part of the serialized declaration.

## Compatibility expressions

An entire class-like item may begin with:

```text
#tag CompatibilityFlags = (TargetWeb and (Target32Bit or Target64Bit))
```

Members place the same field on their opening tag:

```text
#tag Method, Flags = &h0, CompatibilityFlags = API2Only and ( (TargetDesktop and (Target32Bit or Target64Bit)) )
```

Observed atoms are `API1Only`, `API2Only`, `Target32Bit`, `Target64Bit`, `TargetAndroid`, `TargetConsole`, `TargetDesktop`, `TargetHasGUI`, `TargetIOS`, and `TargetWeb`, combined with lowercase `and`, `or`, `false`, and parentheses. These expressions are the inclusion rules for project family, word size, and API generation. An all-disabled member is written `CompatibilityFlags = false`; a default member omits the field. The IDE emits API 1 and API 2 forms asymmetrically, for example:

```text
CompatibilityFlags = API1Only or ( (TargetConsole and (Target32Bit or Target64Bit)) or ... )
CompatibilityFlags = API2Only and ( (TargetConsole and (Target32Bit or Target64Bit)) or ... )
```

Preserve the IDE's operator choice, spacing, target list, and parenthesization. In particular, do not simplify the API 1 expression using ordinary boolean-algebra assumptions.

## Descriptions, attributes and comments

Member Inspector descriptions are hex-encoded UTF-8 bytes on the tag header:

```text
#tag Method, Flags = &h0, Description = 5365747320746865...
```

A region that states no flags still leaves the slot they would occupy, so its first stated field is preceded by a space as well as a comma. An event carrying a description therefore opens:

```text
#tag Event , Description = 507572706F73653A...
```

Language attributes are part of the declaration line:

```text
Attributes( Deprecated = "Replacement" ) Sub OldMethod()
Attributes( Hidden ) Sub InternalMethod()
Attributes ( PrimaryKeyName = "ID", Version = 123 ) Protected Class TestClass
```

This declaration-line form is ordinary Xojo source syntax. Commas and equals signs remain unescaped inside quoted attribute values, double quotes inside strings are doubled, and non-ASCII characters are stored directly as UTF-8. Preserve the source text rather than applying tag-metadata escaping.

Attributes of a structure, a constant or an enumeration appear in tag metadata instead, as a quoted string:

```text
#tag Structure, Name = GtkRequisition, Flags = &h21, Attributes = \"StructureAlignment \x3D 1"
```

In the metadata form the value opens with `\"` and closes with `"`, as a constant's `Default` does. Its content is the attribute text as the declaration line would state it, with only equals escaped as `\x3D` and comma as `\x2C`: a double quote, including one doubled in the source, an apostrophe and a UTF-8 character all stand as written. `Deprecated = "IconTypeMask"` is therefore written `Attributes = \"Deprecated \x3D "IconTypeMask""`, ending on two quotes. This rule applies to every metadata `Attributes` field. `Attributes` is observed to be the last field wherever it occurs, and its value runs to the final quote on the line, so a reader must not end it at the first unescaped quote; a comma inside the value is always escaped, so where another field follows, the next unescaped comma ends it. Class, module, method, property, and event-definition attribute declarations use the declaration-line form instead.

Code comments are ordinary Xojo source (`//` or `'`) inside source-bearing tags. Navigator Notes use `#tag Note` and contain unescaped, indented text.

## Inspector behavior (`ViewBehavior`)

Classes and designer items commonly end in a `#tag ViewBehavior` region with one `ViewProperty` per Inspector-visible or inherited property:

```text
#tag ViewProperty
	Name="Mode"
	Visible=true
	Group="Behavior"
	InitialValue="0"
	Type="Modes"
	EditorType="Enum"
	#tag EnumValues
		"0 - First"
		"1 - Second"
	#tag EndEnumValues
#tag EndViewProperty
```

A `ViewBehavior` entry is the authority on what an instance of that class states, and it does not have to correspond to a property the class declares in code: a class may re-expose an inherited property to the Inspector without declaring it. An entry of that kind carries its own `Type`, and an instance states the line with that type's zero value. An entry that is both undeclared and `Visible=false` is a different matter — it is a backing field rather than a property, and an instance states nothing for it.

A class whose `ViewBehavior` is empty is given five entries — `Name`, `Index` and `Super` in group `ID`, `Left` and `Top` in group `Position` — since every class carries those in the Inspector. The application object is the exception: its `ViewBehavior` stays empty, and one that does hold entries holds them because the project stores them rather than because they are supplied.

When a current IDE writes a class, it is observed to rebuild the class's `ViewBehavior` against the Inspector definition the class has at that moment: the entries that its framework ancestor, or an ancestor a plugin provides, defines for the Inspector, and the properties declared in the project by the class and its project ancestors. A stored entry that matches neither is not written, even one naming a property that an ancestor declares in code but does not list for the Inspector. The entries kept retain their stored relative order. Entries the ancestor's definition supplies that the stored list lacked, including a renamed property such as `Tooltip` in place of `HelpTag`, stand together at the start of the list, ahead of every kept entry, so a list whose only renamed entry is `Tooltip` begins with it; entries added for properties the class itself declares are appended at the end. No entry is written with `InheritedFrom`. Whether a save supplies every entry the ancestor's definition holds is not established. Observed: a class whose direct superclass is a project class declared `Private` gains none of its project ancestors' entries.

A class whose superclass chain ends in a class the saving IDE cannot resolve, as when the plugin that provides the ancestor is not installed, has no ancestor definition to match. It is observed to be written with the five universal entries, an entry for each public, non-shared, non-array property that the class itself declares with an enumeration type or a primitive type other than `Variant`, and any stored entry for another property the class declares; an entry missing for such a property is added after the stored entries. Entries for properties inherited from the unresolved ancestor are not written, even when the project stored them, and nothing in the file records what was removed. The class's superclass name (`Inherits` in text, `Supr` in a binary) and member declarations that name unresolved types are written unchanged.

The core fields are `Name`, `Visible`, `Group`, `InitialValue`, `Type`, and `EditorType`. A further field, `InheritedFrom`, names the ancestor that declares the property; it is characteristic of the legacy tagged-text generation and is rare in current-generation files, which carry `Type` on almost every entry instead. Current-generation files also write the empty and false spellings `Visible=false`, `InitialValue=""`, `EditorType=""` and `Group=""`. Legacy-generation files normally omit all four; `Group=""` is not written there at all, and the other three occur only rarely. Observed editor types are `MultiLineEditor`, `Enum`, `Color`, `ColorGroup`, `SegmentEditor`, `DataField`, `DataSource`, `FolderItem`, `PanelEditor`, `Boolean`, `String`, `Integer`, `Double`, `Picture` and `MenuBar`. Lower-case spellings such as `boolean`, `string`, `single` and `enum` also occur, as does the class name `Window`. Editor names are case-sensitive data; treat them as extensible. An entry's editor type is not a function of its `Type`: entries of one type state different editor types or none, and `MultiLineEditor` occurs on numeric entries as well as on `String` ones. An entry whose editor type is `Enum`, in either letter case, always has an `EnumValues` list. The reverse does not hold: in current-generation files an entry with another editor type can also carry a list, such as a `String` entry whose editor type is `MultiLineEditor` or an `Integer` entry whose editor type is `Integer`. A conversion between forms copies the editor type and the list exactly as stored, and must not derive, normalize or drop either.

The binary and XML forms store an Inspector field only when it has a value, so the current-generation empty and false spellings stand for fields those forms do not store: `Visible=false` for an entry with no visibility record, and `Group=""`, `InitialValue=""` and `EditorType=""` for an entry with no stored group, initial value or editor type. A stated editor name is the stored name unchanged, letter case included. `#tag EnumValues` is written when the entry stores a list, with the same rows in the same order, whatever the editor type. One exception is observed, on an entry that a save adds for a property the class itself declares: its binary form can store no editor type and no list while its tagged text states `EditorType="MultiLineEditor"` for a property of a string type, or `EditorType="Enum"` with the enumeration's members as its `EnumValues` list for a property of an enumeration type.

`ViewBehavior` describes the Inspector; it does not store the current value of a control instance. Current values live in the enclosing `Begin` block. A custom public property can therefore have a code declaration, a ViewProperty definition, and one value in each placed control instance.
