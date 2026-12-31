# UI and runtime-specialized `.xojo_code` variants

These variants combine a designer `Begin` tree with source tags. Designer properties are class-specific and evolve across Xojo versions; copy a nearby same-platform item and preserve unknown properties.

## Web pages and dialogs

Both use outer `#tag WebPage` / `#tag EndWebPage`. The root `Begin` class distinguishes them:

```text
#tag WebPage
Begin WebPage MainPage
   ...
End
#tag EndWebPage
```

```text
#tag WebPage
Begin WebDialog AboutDialog
   Position = 1
   ...
End
#tag EndWebPage
```

Child controls are nested `Begin WebButton`, `Begin WebLabel`, and similar blocks. Code follows in `WindowCode`; control handlers use `Events <name>`; Inspector metadata follows in `ViewBehavior`.

Web containers use `#tag WebContainerControl` around `Begin WebContainer` and otherwise follow the same arrangement. The manifest kind is `WebContainer`.

### Layout breakpoints

Since Xojo 2026r4 a web page, dialog or container can hold layout breakpoints: maximum widths at which some of its controls take other property values. These are unrelated to debugger breakpoints, which are never stored in a source file. An item with layout breakpoints states them in a region of their own, after the designer's closing tag:

```text
#tag EndWebPage

#tag Breakpoints
	Begin Breakpoint 1024
		Begin Button1
			Left            =   380
			LockLeft        =   False
			LockRight       =   True
		End
	End
	Begin Breakpoint 576
		Height          =   700
		Begin Label1
			FontSize        =   24.0
			TextColor       =   &cFF000000
			Visible         =   False
		End
		Begin Arr(1)
			Left            =   10
		End
	End
#tag EndBreakpoints

#tag WindowCode
```

One blank line stands before the region and one after it. An item without layout breakpoints has no region. Unlike the designer tree, the region indents with tabs.

- `Begin Breakpoint <width>` opens one breakpoint. The width is in pixels, and the breakpoint applies at that width and below. A breakpoint that changes nothing is an empty block.
- `Height`, when present, is the height the Layout Editor shows the breakpoint at. It precedes the control blocks and is not a control override.
- `Begin <control>` holds the overrides of one control. It names the control only, with no class. An element of a control set is written with its index, as in `Arr(1)`. The blocks are flat: a control nested in another has its block beside its parent's.
- The properties that can be overridden are `Left`, `Top`, `Width`, `Height`, `LockLeft`, `LockTop`, `LockRight`, `LockBottom`, `Visible`, `FontSize`, `Bold`, `Italic`, `Underline`, `TextAlignment` and `TextColor`. The Inspector offers the last six for labels and links only.
- Breakpoints inherit from wide to narrow. A property a breakpoint does not state has the value of the next wider breakpoint that states it, or else the value in the designer tree.

The IDE writes breakpoints from the widest to the narrowest, controls in the order of the designer tree with a parent before its children, and properties by name. It arranges a region this way when it loads a project, whether or not the item is opened in the Layout Editor, and the next save that rewrites the item's file states the result. Loading also joins all blocks of the same width, takes the last `Height` stated for a width, spells a control's or property's name in its declared case, and drops an override of any other property or of a control that does not exist. A control block left without overrides is dropped too, while its breakpoint stays. An override that repeats the inherited value is kept, and so is the spelling of a value. When several blocks of one width name the same control, their properties are joined and the last value of each property wins. XML and RbBF differ in this case: only the last group for that control is kept, whole.

The `ViewBehavior` of a web page, dialog or container saved by Xojo 2026r4 also has a hidden `ViewProperty` named `_mBreakpoints`, whether or not the item has layout breakpoints. It is an ordinary framework entry and holds none of this data. A binary project also stores an empty `_mBreakpoints` property on each placed web container, dialog, `WebPagePanel`, `WebTabPanel` and `WebRectangle`; the text form does not state it.

In XML and RbBF the breakpoints are records of the item's block; see [xojo-binary-project.md](xojo-binary-project.md#web-layout-breakpoints).

## Legacy Web styles

Legacy Web projects store a style as a `WebStyle` manifest item and a `.xojo_code` file with this form:

```text
#tag WebStyle
WebStyle WarningText
Inherits WebStyle
	#tag WebStyleStateGroup
		text-color=FF0000FF
	#tag EndWebStyleStateGroup
	#tag WebStyleStateGroup
	#tag EndWebStyleStateGroup
	#tag WebStyleStateGroup
	#tag EndWebStyleStateGroup
	#tag WebStyleStateGroup
	#tag EndWebStyleStateGroup
End WebStyle WarningText
#tag EndWebStyle
```

The observed files always retain four ordered state groups, including empty ones. State properties are unquoted CSS-like rows such as `text-color`, `text-font`, `text-size`, `text-align`, `text-decoration`, `misc-background`, per-edge borders, corner radii, and padding. The state-order semantics were not isolated; preserve all four groups and their order.

## Web toolbars

A Web toolbar added to a project as an item of its own has the manifest kind `WebToolbar` and a `.xojo_code` companion whose outer tag is `Toolbar`:

```text
WebToolbar=WebToolbar1;WebToolbar1.xojo_code;&h000000005F7B9FFF;&h0000000000000000;false
```

```text
#tag Toolbar
#tag EndToolbar
```

The outer tag is the one a legacy desktop `.xojo_toolbar` uses, so the file extension and the manifest kind, not the tag, identify the item as a Web toolbar. A toolbar's buttons are created in code at run time, not in a designer, so the companion never holds a button tree. A toolbar with no code of its own is the bare tag pair, with nothing between the tags.

The toolbar's own code does not go between the tags either. Event handlers, methods and properties follow the closing tag as ordinary source regions, with each tag at the left margin and its body indented one tab, and each region followed by two blank lines:

```text
#tag Toolbar
#tag EndToolbar
#tag Event
	Sub Opening()
	  MessageBox "Hello"
	End Sub
#tag EndEvent


#tag Method, Flags = &h21
	Private Sub Untitled()
	  MessageBox "Hello"
	End Sub
#tag EndMethod


```

The file has no `Class` wrapper and no `ViewBehavior` region. In a class companion the member tags sit one tab deep inside the class region; here they are at the left margin. In XML and RbBF the same members are ordinary `HookInstance`, `Method` and `Property` children of the block, placed after `Compatibility` and before the property defaults.

In XML the item is a `WebToolbar` block, and in RbBF a block tagged `xWTb`. Both hold far more than the text form states. The block is class-like: it carries `IsClass` `1`, `Superclass` `WebToolbar`, `ItemFlags` `1`, a `PropertyVal` default for each of the toolbar's own properties (`Position`, `FullWidth`, `Title`, `Indicator`, the lock and geometry properties and others), and a complete `ViewBehavior` of 24 `ViewProperty` entries. The text companion states none of that for an item whose defaults are the ones a new item holds, so a reader building the binary or XML form from text must supply the whole set. A default changed in the Inspector, such as `Title` or `Position`, is held only in the block's `PropertyVal`. Xojo 2026r3.1 does not state it in the text companion either, so it does not survive a save as text by that version. Xojo 2026r4 still loses a changed `Title` this way. A property added to the item, whatever its scope, adds no entry to the block's `ViewBehavior`.

The item is a class a page can place. An instance is written in the page's designer tree with the item's name as its `Begin` class, in the same way a container instance is:

```text
Begin WebToolbar1 WebToolbar11
   FullWidth       =   False
   Position        =   0
   Title           =   ""
   ...
End
```

## Mobile screens

Current Android and current cross-platform mobile projects use:

```text
#tag MobileScreen
Begin MobileScreen Screen1
   Device = 1
   Orientation = 0
   Begin MobileButton OKButton
      ...
   End
End
#tag EndMobileScreen

#tag ScreenCode
...
#tag EndScreenCode
```

Controls use `Mobile...`, `Android...`, custom, or inherited classes. Repeated `AutoLayout` rows store constraints. Each row is a comma-separated positional tuple: first item, first attribute, second item, second attribute, locked flag, multiplier, priority code, relation code, offset (a number, a symbolic expression such as `-*kStdControlGapV`, or empty), constraint name (empty for an unnamed constraint), and active flag. A row reads `AutoLayout = Label2, 11, Label1, 11, False, +1.00, 4, 1, 0, , True`.

The attribute codes follow `iOSLayoutConstraint.AttributeTypes` in declaration order: `0` None, `1` Left, `2` Right, `3` Top, `4` Bottom, `5` Leading, `6` Trailing, `7` Width, `8` Height, `9` CenterX, `10` CenterY, `11` Baseline. The second item may name a control, the enclosing view (`<Parent>`), or a layout guide (`TopLayoutGuide`, `BottomLayoutGuide`). A width or height constraint (first attribute `7` or `8`) states an empty second item with attribute `0`. On any other attribute, an empty second item denotes the enclosing view, and a load writes it back as `<Parent>` with the second attribute mirroring the first.

Attribute `11` (Baseline) survives a text load and is stored by a binary save, but a binary *load* rewrites it to `10` (CenterY) on both ends of the constraint, for every control class; Baseline alignment therefore does not survive a binary save-and-reopen cycle. The relation and priority codes' full numeric mappings are not established (`1` is the equal relation); clone an IDE-produced row rather than constructing those fields from guessed numbers.

Rows written by 2016r3 and 2017r1.1 are observed to hold only the first ten items, with no active flag, and rows written by 2018r2 and later releases hold all eleven; the release that added the eleventh item is not established. A current IDE reads a ten-item row as an active constraint and writes it back with `True` as the eleventh item.

In the binary form each row is one `HLCn` group of the control's `Ctrl` group, and a control's rows follow its `HLCn` groups in order. The row's items are the group's eleven records in record order: `Cni1`, `Ci1a`, `Cni2`, `Ci2a`, `CnLk`, `CnMP`, `CnPr`, `CnRo`, `CnPv`, `HCnm` and `HCla`. The two item names, the offset and the constraint name are strings (`Strn`), written verbatim. The attribute, priority and relation codes are integers (`Int `) written in decimal. The locked and active flags are the integers `0` and `1`, written `False` and `True`. The multiplier is stored as an integer holding the multiplier times 100 and is written with two decimal places; a positive value takes a leading `+` and zero is written `0.00`, so `100` is `+1.00`, `80` is `+0.80` and `133` is `+1.33`. How a negative multiplier is written is not established. A control with constraints also carries an `AutoLayout` `PDef` group of type `Custom` in Inspector group `Auto-Layout` with an empty value; the rows are written from the `HLCn` groups, not from that value. The XML form holds the same records under the names given in [the tag mapping](xojo-binary-xml-mapping.md).

## Mobile containers

`#tag MobileContainer` encloses `Begin MobileContainer`. It uses `ScreenCode` and the same event/ViewBehavior regions as a screen. Placed controls are nested inside the root block. The manifest kind is `MobileContainer`.

## iOS custom table cells and older containers

The outer tag is `IOSContainerControl` (capital IOS). The root class identifies the actual kind. A custom table cell appears as:

```text
#tag IOSContainerControl
Begin MobileTableCustomCell InvoiceCell
   AllowDynamicHeight = False
   Begin MobileLabel InvoiceNumber
      AutoLayout = ...
   End
End
#tag EndIOSContainerControl
```

Other examples use container/view root classes. Code may be under `WindowCode`, despite the item being mobile. The code-region tag follows the project's target rather than the designer family: an iOS-target item writes `WindowCode` and an Android-target item writes `ScreenCode`, and a launch screen or a legacy container follows the same split. Preserve the existing code-region name rather than normalizing it.

## iOS layouts and layout trees

Three tag spellings occur and they are not interchangeable. An item that subclasses `iosScreen` is tagged `IOSScreen`. Otherwise the tag follows the generation the item belongs to: the layout generation writes `IOSLayout` and the screen generation writes `iOSLayout`. Neither is obsolete: a project newly created by Xojo 2026r3 belongs to the layout generation. It is the same generation split the manifest states as `DefaultLayout`/`DefaultTabletLayout` against `DefaultScreen`/`DefaultTabletScreen`, so a project's manifest and its layout files always agree. The two layout spellings are otherwise identical in structure.

A layout is not a control designer. It stores supported orientations and a nested navigation tree:

```text
#tag IOSLayout
	OrientationPortrait = True
	OrientationLandscapeLeft = False
	OrientationLandscapeRight = False
	OrientationPortraitUpsideDown = False
	Begin ScreenContent
		ItemName = Events
		Target = 1656041471
		Icon = 0
	End ScreenContent
#tag EndIOSLayout
```

For a leaf, `Target` is normally the referenced screen's low 32-bit project ID pattern written as signed decimal. A root node may instead hold `-1` or `-2` as a structural sentinel: a `-2` root represents a tab container and a `-1` root a split container. `Icon` is zero or an image reference using the same signed-decimal convention. Nested `ScreenContent` nodes form tab/navigation hierarchies. Empty top nodes occur. Do not reorder nodes; their order is UI order.

Indentation in this region is written with tabs. The orientation lines and a root `Begin ScreenContent`/`End ScreenContent` pair sit at one tab, and a node's `ItemName`, `Target`, and `Icon` lines sit one tab deeper than that node's own `Begin`. A nested node is not written at its parent's depth plus one tab: its `Begin` and `End` lines sit one tab deeper than the parent's property lines, so a second-level node opens and closes at three tabs and carries its fields at four. A nested `End ScreenContent` matches the indentation of its own `Begin`, not that of the enclosing node. A root holding two tab children is written as:

```text
#tag iOSLayout
	OrientationPortrait = True
	OrientationLandscapeLeft = True
	OrientationLandscapeRight = True
	OrientationPortraitUpsideDown = True
	Begin ScreenContent
		ItemName = 
		Target = -2
		Icon = 0
			Begin ScreenContent
				ItemName = Tab 0
				Target = 1373085695
				Icon = 0
			End ScreenContent
			Begin ScreenContent
				ItemName = Tab 1
				Target = 947228671
				Icon = 0
			End ScreenContent
	End ScreenContent
#tag EndiOSLayout
```

An empty `ItemName` keeps the separator and its trailing space. This tab-based scheme belongs to the layout tree alone. Designer regions such as `DesktopWindow`, `WebPage`, `WebContainerControl`, `MobileScreen`, `MobileContainer`, and `IOSContainerControl` indent with spaces instead: every line is written at three spaces per enclosing `Begin` block, whether it is a field or a further `Begin`, so a block's fields and its child blocks share one depth.

Legacy `IOSScreen` files use the same orientation and `ScreenContent` grammar but a different outer tag/project item kind.

In the binary and XML forms a layout carries content properties that its `.xojo_code` companion does not state, and a writer producing either form from text derives them from the `ScreenContent` tree. `Content` holds the root node's `Target`, a sentinel included. Under a `-2` root, `Tab_0_Content` holds the first child's `Target` and `Tabs` is empty; no property records the later tabs. Under a `-1` root, `Left_Content` and `Right_Content` hold the first and second children's targets. In the binary form each is a `PDef` group in Inspector group `Screen Layout` with visibility `1` and a string value, a target being written as signed decimal; `Content` has type `ViewsSplitTabEditor`, `Tab_0_Content` `ViewsSplitEditor`, `Left_Content` and `Right_Content` `ViewsTabEditor`, and `Tabs` `Custom`. Both forms store the four orientation properties in the reverse of the companion's order, `OrientationPortraitUpsideDown`, `OrientationLandscapeRight`, `OrientationLandscapeLeft`, `OrientationPortrait`, followed by `Tab_0_Content` and `Tabs` or by `Right_Content` and `Left_Content` where the root calls for them, and then `Content`.

An iOS layout, under any of the three tags, has five Inspector entries in the binary and XML forms, although its companion has no `ViewBehavior` region: `Index`, `Left`, `Name`, `Super` and `Top`, in that order. All are visible; `Index`, `Name` and `Super` are in group `ID` and `Left` and `Top` in group `Position`. `Index`, `Left` and `Top` are typed `Integer`, with the initial values `-2147483648`, `0` and `0`; `Name` and `Super` are typed `String` and have no initial value. The IDE is observed to supply exactly these entries when it writes a binary project from text, and a writer producing a binary or XML project from text must do the same.

## Launch screens

A launch screen's companion is tagged `IOSLaunchScreen`; `iOSLaunchScreen` is its manifest kind, not a tag spelling. The tag wraps a designer root, `Begin iosView LaunchScreen` or `Begin MobileScreen LaunchScreen`. The root class is the item's stored superclass, which a save keeps, so one release writes either class and the root class does not identify the release that wrote the file. The root states each of the item's designer properties except `Index`, together with `Compatibility`, `Device` and `Orientation`; in the binary and XML forms those three are item records (binary `Comp`, `devT` and `orie`; XML `Compatibility`, `DeviceType` and `Orientation`) rather than properties, and those forms may also carry an `Index` property that the companion does not state. Those forms can also hold one property twice with two values, as a launch screen written by Xojo 2026r3.1 holds `BackgroundColor` once as `16777215` and once empty; the companion states the property once, with the value stored last. A companion written by an older release may omit `Device` and `Orientation`, and a reader must accept their absence; a current IDE writes both when it saves such a file. An empty `WindowCode` region follows, then a `ViewBehavior` region listing the item's Inspector entries. A companion may omit the `ViewBehavior` region, and a reader must accept its absence. Launch artwork referenced as an image set is separately represented by `.xojo_image` with manifest kind `LaunchImages`.

## Web sessions

A Web session is an ordinary class inheriting `WebSession`, plus an unindented settings region inside the class:

```text
#tag Session
  interruptmessage=...
  disconnectmessage=...
  confirmmessage=
  AllowTabOrderWrap=True
  ColorMode=0
  SendEventsInBatches=False
  LazyLoadDependencies=True
#tag EndSession
```

The region stands immediately after the `Inherits WebSession` line and before anything else the class holds, and it states all seven fields in the order shown whether or not the project has assigned them. The three message fields are written in lower case; the other four keep their Inspector spelling.

The manifest kind is `WebSession`. Keep message text unquoted and to end of line; these entries do not use designer-string quoting.

## Workers

A Worker is an ordinary class inheriting `Worker`, with a settings region:

```text
#tag Worker
  CorePercent=50
  MaximumCoreCount=4
  ProjectItemsToInclude=WordCounter
#tag EndWorker
```

Worker events and properties then use ordinary source tags. The manifest kind is `Worker`. `ProjectItemsToInclude` is a name/list field, not a project ID. For multiple items the value remains on one physical line and joins names with literal `\n` escapes:

```text
ProjectItemsToInclude=JobClass\nUtilities\nUtilities.Record
```

Names may be namespace-qualified. The field is always present in the observed Worker settings region. An explicitly empty list is written as `ProjectItemsToInclude=` with nothing after the equals sign; it must not be confused with an omitted Worker region.

## Threads and notification centers

Threads are not separate file formats. They are class items inheriting `Thread`, or placed nonvisual controls such as `Begin Thread` inside a designer. Notification centers likewise use a `Class` outer tag and inherit `MobileNotifications`; only the manifest kind is specialized.

## Designer properties and controls added in Xojo 2026r4

Xojo 2026r4 writes the following lines, which earlier versions do not. Save As adds them to an existing project, and so does a save of a layout that has been changed. The type, Inspector group and visibility are those of the `PDef` record in binary, where a reader building one from text must supply them.

| Block | Line | Type | Group | Visible |
| --- | --- | --- | --- | --- |
| `WebPage`, `WebDialog` and `WebContainer` roots and placed instances, `WebPagePanel`, `WebTabPanel` | `BackgroundColor =   &c000000FF` | `ColorGroup` | `Behavior` | yes |
| the same | `HasBackgroundColor=   False` | `Boolean` | `Behavior` | yes |
| `DesktopRadioGroup` | `Compact         =   False` | `Boolean` | `Appearance` | yes |
| `DesktopTextField` | `Multiline       =   False` | `Boolean` | `Appearance` | yes |
| `iOSMobileTable` | `AllowExpandableRows=   False` | `Boolean` | `Behavior` | no |
| `iOSMobileTable` | `RowSelectionType=   0` | `iOSMobileTable.RowSelectionTypes` | `Behavior` | no |

- A web `BackgroundColor` holds a color literal or the bare name of a color group. The root and the panel classes also gain a `ViewProperty` for each of the two properties, with the defaults shown.
- `RowSelectionType` is `0` for single and `1` for multiple selection.
- A `DesktopDateTimePicker` accepts a further `DisplayMode`, `3`, and the `ViewBehavior` of a subclass lists it as `"3 - CalendarDatePicker"`.

Three controls are new to Android layouts, and one to iOS layouts:

- `Begin MobileTable` is the Android table. It is a different class from the iOS `iOSMobileTable`: it has no `AutoLayout`, `ControlCount`, `Format`, `_ClosingFired` or `_OpeningCompleted` line. Its own properties are `AllowExpandableRows`, `AllowRefresh`, `AllowSearch`, `BackgroundColor`, `EditingEnabled`, `EstimatedRowHeight`, `InitialValue`, `RowSelectionType`, `SectionBackgroundColor`, `SectionCount`, `SectionTextColor`, `SelectedRowColor` and `TintColor`. `RowSelectionType` is declared as `MobileTable.RowSelectionTypes`, and the visible ones belong to the Inspector group `Mobile Table`. The `ViewBehavior` of a subclass gives `RowSelectionType` an empty default, so an instance of the subclass can state `RowSelectionType=   ""`.
- `Begin MobileSearchField` exists in iOS layouts too. On Android its own properties are `HasScopeBar`, `Hint`, `InitialScopeTitles`, `SelectedScopeIndex`, `SelectedScopeTitle` and `Text`, in the group `Search Field`, and `TintColor`. The iOS form declares them in the group `Behavior`, hidden, so the metadata of a `PDef` depends on the project type as well as the class.
- `Begin MobilePrinterPicker` on Android and `Begin MobileDocumentScanner` on iOS are non-visual controls. Each states `Left`, `LockedInPosition`, `PanelIndex`, `Parent`, `Scope` and `Top` only.
