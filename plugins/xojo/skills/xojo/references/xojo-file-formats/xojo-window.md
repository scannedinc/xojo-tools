# `.xojo_window`

Desktop window and desktop container layouts use this text companion. Both current `DesktopWindow` and legacy `Window` files occur. Both variants combine a designer object tree, source code, control events, and Inspector metadata.

## File shape

```text
#tag DesktopWindow
Begin DesktopWindow MainWindow
   Backdrop        =   0
   MenuBar         =   0
   Width           =   600
   Height          =   400
   Begin DesktopButton OKButton
      Caption         =   "OK"
      InitialParent   =   ""
      Left            =   20
      Top             =   20
   End
End
#tag EndDesktopWindow
#tag WindowCode
   ...methods, properties, constants and handlers...
#tag EndWindowCode
#tag Events OKButton
   #tag Event
      Sub Pressed()
      End Sub
   #tag EndEvent
#tag EndEvents
#tag ViewBehavior
   ...ViewProperty records...
#tag EndViewBehavior
```

The outer and root kinds are normally both `DesktopWindow`. A desktop container uses `#tag DesktopWindow` with `Begin DesktopContainer`. Legacy projects instead use `#tag Window` and `Begin Window`. Preserve the variant already used by the project.

The root `Begin` declaration can carry interfaces or class attributes after the instance name:

```text
Begin DesktopWindow MainWindow Implements AppearanceChangedHandler
Begin DesktopContainer ResultViewer Attributes ( DefaultEvent = "ValueChanged" )
```

These suffixes belong to the root class metadata, not to its instance name. XML stores them as `Interfaces` and `Attributes`; RbBF stores them as `Intr` and `Atrb`.

## Object tree and controls

Xojo 2026r4 adds a `Compact` line to `DesktopRadioGroup` and a `Multiline` line to `DesktopTextField`; see [xojo-code-ui.md](xojo-code-ui.md#designer-properties-and-controls-added-in-xojo-2026r4).

Nested `Begin <class> <name>` blocks describe the root and placed controls. Their physical nesting is meaningful, and some controls also carry a `Parent` field naming the container. `InitialParent` is an independent Inspector property: do not synthesize it merely because a block is nested, because IDE-written XML and RbBF can omit it while the text tree remains nested. Examples include buttons, labels, text controls, canvases, list boxes, page panels, tab panels, separators, scroll bars, timers, sockets, threads, toolbars, custom subclasses, and many framework controls. The block grammar is open-ended: use the class name and fields emitted by the target Xojo version rather than a fixed control whitelist.

Common geometry fields are `Left`, `Top`, `Width`, `Height`, `LockLeft`, `LockTop`, `LockRight`, and `LockBottom`. Common identity/state fields include `Name`, `Index`, `Scope`, `TabIndex`, `TabStop`, `Visible`, `Enabled`, and `InitialParent`. Class-specific properties follow in the same block.

Some controls placed on a desktop window or container state no geometry. A control of a non-visual class, such as a `Timer`, a `Thread`, a socket or a non-visual class provided by a plugin, states none of `Left`, `Top`, `Width`, `Height`, `LockLeft`, `LockTop`, `LockRight`, `LockBottom`, `TabIndex`, `TabStop` and `Visible`, although it still states `LockedInPosition`. A placed toolbar states none of them except `Visible`. A `Line` states its endpoints as `X1`, `Y1`, `X2` and `Y2` and has no `Left`, `Top`, `Width` or `Height`. Older files can store `Left`, `Top`, `Width` and `Height` on all three kinds, and on a non-visual control sometimes `TabIndex`, `TabStop` and `Visible` as well. When the IDE rewrites such an item and can resolve the control's class, it drops these properties in every view, and their values are not recorded anywhere else; an item the IDE has not rewritten keeps them. Every other placed control keeps its stored geometry when the IDE rewrites it, provided the IDE can resolve the control's class and every class that class inherits from; see [controls whose class cannot be resolved](#controls-whose-class-cannot-be-resolved). A reader must accept a placed control with or without geometry and must not require it. The behavior this paragraph describes is observed rather than established.

`Index = -2147483648` is the normal sentinel on controls that are not members of a control set. Other index values occur, but not every control-set rule is assigned. Treat `Scope` and other numeric designer enums as opaque unless a same-class example establishes them.

Panel membership is represented by the object-tree nesting, optional `Parent`, and fields such as `TabPanelIndex`. Do not flatten nested blocks or renumber panel indexes. A key may repeat; identical duplicate property rows collapse to one property in IDE-written binary/XML, while differently valued repeats must be retained for analysis. Newer mobile-style constraint fields can also appear on custom controls.

An indexed control set is written as separate sibling `Begin` blocks with the same instance name and distinct integer `Index` values. The event source appears once under that shared name, and applicable event signatures include an `index As Integer` parameter. `TabIndex` is independent of the control-set `Index` even when both happen to use the same sequence.

Nested page and tab panels use literal `Begin` nesting together with `Parent` names; `Parent` is the field that states which container a control belongs to, and `InitialParent` is not a substitute for it. `TabPanelIndex` identifies panel membership and is not derived from physical depth; nested panels restart their child panel numbering. Preserve the stored combination of tree position, parent name, and panel index rather than attempting to calculate one from the others.

Legacy `Window` text uses several old/new property pairs asymmetrically. IDE-written XML and RbBF can contain both `BackColor`/`BackgroundColor`, `HasBackColor`/`HasBackgroundColor`, `Placement`/`DefaultLocation`, `Frame`/`Type`, `MaxHeight`/`MaximumHeight`, `MaxWidth`/`MaximumWidth`, `MinHeight`/`MinimumHeight`, `MinWidth`/`MinimumWidth`, and the `FullScreenButton`, `MinimizeButton`, `MaximizeButton`, and `CloseButton` names alongside their `Has…` forms even when tagged text writes only the legacy name. Legacy `PushButton.ButtonStyle` similarly becomes `MacButtonStyle`. The paired color properties use the legacy integer-backed `Color` type.

Legacy `SegmentedButton` and `SegmentedControl` designer blocks retain those names as XML group elements rather than using the generic XML `Control` element. Their RbBF group tags are `segB` and `segC`, respectively. Current desktop segmented controls use the exceptional text opener `BeginDesktopSegmentedButton <class> <name>` with no space after `Begin`; the corresponding RbBF/XML mapping is `Dseg`/`DesktopSegmentedButton`. A parser that recognizes only `Begin <class> <name>` will omit these controls and can incorrectly attach their properties to the surrounding control.

## References to project items

Properties such as `MenuBar`, `Backdrop`, and `Icon` can contain a project item reference as a signed 32-bit decimal. Zero means no referenced item in the observed files. For a negative value, compare its two's-complement 32-bit pattern with the low 32 bits of manifest IDs; legacy IDs are often sign-extended to 64 bits in `.xojo_project`. Do not mistake these values for Navigator indexes. See [xojo-project.md](xojo-project.md#ids-and-cross-references).

## Window source and events

`WindowCode` contains the same member tags used by classes: methods, stored and computed properties, constants, event definitions, external methods, enums, structures, notes, and menu handlers. Their syntax is covered by [xojo-code-language.md](xojo-code-language.md).

Implemented control events are grouped by control instance:

```text
#tag Events SaveButton
   #tag Event
      Sub Pressed()
        Save
      End Sub
   #tag EndEvent
#tag EndEvents
```

The group name must match the placed control. A `MenuHandler` lives in `WindowCode`, not in the menu file. Window-level event implementations can be serialized with the window's own event source in the same general form.

In RbBF, a control does not contain its event behavior directly. Its `CBix` record indexes the block's preceding `CBhv` table, and the selected behavior's `Supr` class matches the control's `ccls`. Controls with no implemented events can share a class-compatible behavior; control-set members can share an event-bearing behavior. A text-to-binary writer must construct this table from the `Events <instance>` owner names and assign matching indexes rather than pairing behavior regions and controls solely by their respective list positions.

The control group's `ccls` and `name` records both contain the control class. The placed instance name is instead the value of the nested `PDef` whose `name` is `Name`. Substituting the instance name into the group's direct `name` record produces a project the IDE rewrites on save.

## Control bindings

A legacy `Window` can declare bindings between its placed controls. They are written in their own region, between the window's code region and its control events:

```text
#tag EndWindowCode

#tag Bindings
	#tag BeginBinding
		SourceItem = NamesList
		DestinationItem = RemoveButton
		ItemType = enablingBinder
		ItemDescription = Enable RemoveButton when NamesList has a selection
		SourceBindData = getSelectionProvider
	#tag EndBinding
#tag EndBindings
#tag Events NamesList
```

The region is written only when the window has a binding. It takes the place where the first `#tag Events` region would otherwise begin: after the blank line that follows `#tag EndWindowCode`, with the next region following `#tag EndBindings` directly and no blank line between them. Each binding is a `#tag BeginBinding` … `#tag EndBinding` block indented by one tab. Each line inside it is `<Key> = <value>` indented by two tabs, with the keys in this order:

| Key | Value | RbBF record |
| --- | --- | --- |
| `SourceItem` | instance name of the source control | `BnSr` |
| `DestinationItem` | instance name of the destination control | `BnDs` |
| `ItemType` | the binder, such as `enablingBinder` or `stringBinder` | `type` |
| `ItemDescription` | free text | `desc` |
| `SourceBindData` | optional source-side data, such as `getSelectionProvider` or `columnValueProvider_0` | `BbSd` |

`ItemDescription` is not derived from the control names and can name controls that have since been renamed. A binding without source data omits the `SourceBindData` line.

In RbBF each binding is a `Bind` group in the window's `pVew` block, after the block's last `Ctrl` group. Its records are `BnSr` and `BnDs`, both `Int `, then `type`, `desc` and an optional `BbSd`, all `Strn`, in that order. `BnSr` and `BnDs` identify the source and destination controls by number rather than by name: each equals that control's zero-based position in the block's sequence of `Ctrl` groups, in which a control nested inside a container in the text counts at its place in the flat sequence. They are not `TabIndex` values. The placement of the region and of the `Bind` group is observed.

Whether the IDE reads `BnSr` and `BnDs` as `Ctrl` positions or as indexes into the block's `CBhv` table is not established. The two coincide when each control has its own behavior in control order. A text-to-binary writer that allocates behaviors that way, and resolves each name to the position of that control in the `Ctrl` sequence it writes, produces a binding that reads the same under either interpretation.

The binding vocabulary also includes the keys `SourceData`, `DestBindData` and `DestData`, corresponding to `BnSd`, `BbDd` and `BnDd`; these keys and records are unobserved. Not established: the values of those three keys, their positions among a binding's lines and among the `Bind` group's records, the layout of several bindings in one window, a binding to one member of a control set, the region's successor in a window with no `#tag Events` region, bindings in `DesktopWindow` or container designers, and the XML spelling.

## Controls whose class cannot be resolved

A placed control's class can be provided by a plugin rather than by the framework or by the project. No record in a binary project and no line in tagged text marks such a class as coming from a plugin: the control is an ordinary `Ctrl` group, its selected `CBhv` entry names the class in `Supr`, and tagged text writes it as an ordinary `Begin <class> <name>` block. When the IDE can resolve the class, because the plugin that provides it is installed, it writes the control by the rules for a control of a framework class: definitions that lack a type or an Inspector group are completed from the class's declarations, the `Super` group's `PrGp` is `ID`, and the control's view is either rebuilt from current class definitions or written from its stored records as any other view is (see [xojo-binary-project.md](xojo-binary-project.md#semantic-mappings)). The rest of this section describes a control whose class the IDE cannot resolve, typically because the plugin that provides it is not installed. The behavior this section describes is observed rather than established.

Such a control is written in one of two forms. The form is decided view by view, so one project can hold controls in both forms.

- **Stored form.** The control's stored `PDef` groups are written back under their names, completed as described under [fallback property metadata](#fallback-property-metadata).
- **Placeholder form.** The control's `PDef` groups are replaced by a fixed set that keeps little more than its name, class and position, and every property value outside that set is discarded. See [the placeholder form](#the-placeholder-form).

A control takes the placeholder form in a view that the IDE writes from a live layout, and the stored form in every other view. On a desktop window, the view written from a live layout is that of the window whose block ID is the `Edpt` of the project's selected editor, the `SEdr` group whose `SEId` equals `StST` (see [xojo-uistate.md](xojo-uistate.md#editor-state)), whatever that editor shows: the layout, one of the window's members or one of its controls. A window open in an editor tab that is not selected keeps the stored form, and so does every window of a project whose UI state has no `SwSt` group. A control on a mobile screen takes the placeholder form when the editor state selects the screen, and also when the screen is one that an iOS layout's `Content` property names; whether a control on any other mobile screen does is not established.

This applies to a control whose own class, the one its `ccls` names, cannot be resolved. An instance of a project class that inherits from such a class is written differently; see [instances of a subclass of an unresolved class](#instances-of-a-subclass-of-an-unresolved-class).

One release of the IDE can therefore write the same control in the ordinary form of a resolved class, in the stored form or in the placeholder form, depending on whether the class's provider is available when the project is saved and on the saved editor state. Neither unresolved form records that the class was unresolved, and a later save that can resolve the class does not restore what the placeholder form discarded. A reader must accept all three forms. A writer must not drop such a control. It should write the ordinary form when it can resolve the class and the stored form when it cannot, because the placeholder form discards values that nothing else in the file records.

### The placeholder form

On a desktop window a placeholder control holds exactly these `PDef` groups:

```text
name           type     PrGp      visi  Enco        PVal
Height         Integer  ""        0                 Int   32
Index          Integer  ID        1                 Int   stored value
Left           Integer  Position  1                 Int   stored value, else 0
Name           String   ID        1     as stored   Strn  instance name
Super          String   ID        1     134217984   Strn  control class
TabPanelIndex  Integer  ""        0                 Int   stored value
Top            Integer  Position  1                 Int   stored value, else 0
Width          Integer  ""        0                 Int   32
```

The groups take the order the file uses for every control's groups, which in a current save is by name. The control keeps its position but not its size: `Width` and `Height` are always 32, and a control that stored no position is given `Left` and `Top` of 0.

On a mobile screen the set is `AutoLayout` (`type` `Custom`, `PrGp` `Auto-Layout`, `visi` 1, a `Strn` holding the stored value), `Height`, `Left`, `Name`, `Super`, `Top` and `Width`. The four geometry groups are `Integer` with an empty `PrGp` and `visi` 1 and hold the control's frame, and the control's `HLCn` constraint records are kept.

The rest of the control group is written as for any control: `ccls` and `name` still name the class, `CBix` and `iLck` keep their values, and the selected `CBhv` entry keeps its `Supr` and its event implementations.

In tagged text a placeholder is an ordinary `Begin` block stating the same properties other than `Name` and `Super`, plus `LockedInPosition`:

```text
Begin PluginView View1
   Height          =   32
   Index           =   -2147483648
   Left            =   20
   LockedInPosition=   False
   TabPanelIndex   =   0
   Top             =   20
   Width           =   32
End
```

A placeholder that contains other controls keeps them nested inside its block, and its event implementations are written in a `#tag Events` region as for any control. A mobile placeholder states `Height`, `Left`, `Top` and `Width` twice each, as adjacent lines holding the one stored value, although its binary form holds each once. A control whose class resolves can also state geometry lines twice (see [a class may state one property twice](shared-text-grammar.md#a-class-may-state-one-property-twice)), so doubled lines do not by themselves identify a placeholder. In XML a desktop placeholder is a `Control` element with the same eight `PropertyVal` rows.

The eight-group set is what a save that rebuilds the control writes. A placeholder saved again in a view written from its stored records is not rebuilt: it is completed like any control in the stored form. While its class still cannot be resolved, it gains `TabIndex` and `TabStop` groups and the `PrGp` of its `Super` group is written empty. Once its class resolves, its groups take the types, Inspector groups and visibility the class declares, and it gains groups for properties the class declares and it lacks, such as `Enabled` and `Visible`. Either way `Width` and `Height` stay 32, because the file does not record the size the control had before it became a placeholder. Files written by earlier releases can hold placeholders too. No format marks a control as a placeholder, and a reader cannot tell one from a control whose class has only these properties.

### Fallback property metadata

A control kept in the stored form has no Inspector schema behind it, and its `PDef` groups are completed from what they hold.

- A group stored as `name`, an optional `Enco` and `PVal` alone is written with `type` `String`, an empty `PrGp` and `visi` 1. Its value becomes a `Strn` in the same lexical form, so an `Int ` of 433 becomes the string `433`, and the group carries `Enco` `134217984` when the value is nonempty and `1536` when it is empty.
- A group that already states `type` and `visi` keeps them, its value and its `Enco`. A missing `PrGp` is written empty.
- The `Super` group's `PrGp` is written empty, where a control whose class resolves states `ID`.
- `TabIndex` and `TabStop` groups the control lacks may be added, as `Integer` and `Boolean` with an empty `PrGp`.

An empty `PrGp`, or a `String` definition with an empty `PrGp`, does not by itself indicate an unresolved class. Older binaries leave the `Super` group's `PrGp` empty on controls whose class resolved, and in a view written from its stored records the IDE writes an empty `PrGp` on a resolved control's completed `Scope` and on a stored property its class does not declare.

Because such a binary declares numeric and Boolean properties `String`, tagged text written from it quotes them, as it quotes any `String` property: `Height = "433"`, `Index = "-2147483648"`, `Enabled = "True"`. A reader must accept these spellings. A writer that can resolve the class should restore the class's own types and the spellings they call for.

### Instances of a subclass of an unresolved class

A placed instance of a project class whose superclass is a class the IDE cannot resolve is written without `Height`, `Left`, `TabIndex`, `TabStop`, `Top`, `Visible` and `Width` groups, whatever the editor state; a placed non-visual control does not state these either. The instance's other stored groups are kept by name, although their types and values may be completed: a property the project class itself declares takes its declared type, and its value is rewritten in that type's primitive, so a lexical `3` for an `Integer` property becomes an `Int `. Groups may also be added for properties the class declares. When the instance's window is the one the editor state selects, the groups for properties inherited from the unresolved ancestor may be dropped as well. In tagged text such an instance's `Begin` block has no position, size, tab-order or visibility lines. The position and size the instance had before are not recorded anywhere in the file. Whether an instance of a deeper subclass of an unresolved class is written the same way is not established.

None of this applies once the superclass can be resolved. The IDE then writes the instance as it writes an instance of a project subclass of a framework class. When the superclass is a visual control, the instance keeps its `Height`, `Left`, `TabIndex`, `TabStop`, `Top`, `Visible` and `Width` groups with their stored values, and its other groups are updated as those of a control of the superclass are. When the superclass is non-visual, the instance states none of those groups, as described under [object tree and controls](#object-tree-and-controls).

## Inspector metadata

The trailing `ViewBehavior` region controls how root and custom properties appear in the Inspector. It is metadata, not the current value of a placed control. See [shared-text-grammar.md](shared-text-grammar.md#inspector-behavior-viewbehavior).

When hand-editing a window, preserve unknown root and control properties, and place a new property line at its name position within its block, as [the shared grammar](shared-text-grammar.md#property-order-inside-a-begin-block) describes. Designer defaults and duplicate legacy fields vary substantially by IDE generation.
