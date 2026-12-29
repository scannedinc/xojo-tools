# `.xojo_toolbar`

A desktop toolbar companion is a tagged designer tree with a `DesktopToolbar` root and nested toolbar buttons.

```text
#tag DesktopToolbar
Begin DesktopToolbar MainToolbar
Inherits DesktopToolbar
	Style = 0
	Begin DesktopToolbarButton NewButton
		Caption = "New"
		Tooltip = "Create a document"
		ButtonStyle = 0
		Icon = 204128255
		Symbol = ""
	End
	Begin DesktopToolbarButton FlexibleSpace
		ButtonStyle = 6
	End
End
#tag EndDesktopToolbar
```

A toolbar region is indented with tabs, not spaces, in both generations. `Inherits` is the exception to the nesting: it belongs to the root block but is written at zero indentation, where the root's own properties sit at one tab. Where it is present it names the root's own class. A `DesktopToolbar` root always states it; a legacy `Toolbar` root may state it or omit it, and both occur.

`Style` is a root field of a `DesktopToolbar` only, and it is optional there. A legacy `Toolbar` root states no properties of its own.

## Button classes

Three button classes occur, and the class decides both the vocabulary and the field set. The class is not implied by the root: a legacy `Toolbar` root may hold `ToolbarButton` children, which state the current spellings.

| Class | Always states | May state | Never states |
| --- | --- | --- | --- |
| `ToolButton` | `Caption`, `HelpTag`, `Style` | `Icon`, `Pushed` | `Symbol`, `Tooltip`, `ButtonStyle` |
| `ToolbarButton` | `Caption`, `Tooltip`, `ButtonStyle` | `Symbol` | `HelpTag`, `Style` |
| `DesktopToolbarButton` | `Caption`, `Tooltip`, `ButtonStyle` | `Symbol`, `Icon`, `Enabled` | `HelpTag`, `Style` |

`HelpTag`/`Tooltip` and `Style`/`ButtonStyle` are the same two properties under their older and current names, and a block states one spelling of each, never both.

## Field order

A button states its fields in one fixed order, and the two renamed pairs occupy the position of their counterpart rather than one of their own:

`Caption`, `Enabled`, `HelpTag` or `Tooltip`, `Style` or `ButtonStyle`, `Symbol`, `Pushed`, `Icon`

The order holds in both generations. A field the block does not state is skipped without disturbing the order of the rest, so this is not the case-insensitive name ordering other designer families use — it is a fixed sequence, and sorting a toolbar button's fields by name produces a file the format does not write.

Observed button fields are `Caption`, `Tooltip`, `ButtonStyle`, `Symbol`, optional `Enabled`, and `Icon`. `Icon` is the referenced image's low 32-bit project ID pattern written as signed decimal. For example, image ID `&h000000000C2ABFFF` becomes `204128255`; a value with bit 31 set is negative. It is not an image-array index. See the conversion rule in [xojo-project.md](xojo-project.md#ids-and-cross-references).

The following style uses are established:

| `ButtonStyle` | Observed use |
| --- | --- |
| `0` | Regular clickable button |
| `1` | Separator |
| `5` | Fixed space |
| `6` | Flexible space |

Style `3` occurs on buttons associated with charts and dates, but its general meaning is not established. Preserve unknown style values.

Toolbar action code is attached where the toolbar is placed or through normal event handlers; it is not embedded in this companion. Web and mobile toolbars are never `.xojo_toolbar` companions. A mobile toolbar button is a designer control inside its screen source. A Web toolbar is either a control placed on a page or a `WebToolbar` project item with a `.xojo_code` companion; see [xojo-code-ui.md](xojo-code-ui.md#web-toolbars).

## Legacy toolbar

A legacy manifest uses `Toolbar` rather than `DesktopToolbar`, and its companion has a `Toolbar` root with `ToolButton` children:

```text
#tag Toolbar
Begin Toolbar MainToolbar
Inherits Toolbar
	Begin ToolButton General
		Caption = "General"
		HelpTag = ""
		Style = 2
		Pushed = True
		Icon = 204128255
	End
End
#tag EndToolbar
```

The legacy text names `HelpTag`, `Style`, and `Pushed` correspond to XML `ItemHelp`, `ItemStyle`, and bit 0 of `ItemFlags`. The XML block type is `Toolbar`, represented by the RbBF block tag `pTbr`; the current `DesktopToolbar` block instead uses `pDTb`.

Both toolbar generations can carry XML `ToolbarStyle`, `ToolItemSymbol`, and `ToolItemAllowMulticolorSymbol`, whose RbBF tags are respectively `tbs `, `tis `, and `tims`; the spaces in `tbs ` and `tis ` are significant. In a toolbar block written by 2026r2.1, `tbs ` (`Int `) follows the block's `VwBh`, before the first `ti  ` group, and in each `ti  ` group `tis ` (`Strn`) and `tims` (`Int `) follow `text`, so a toolbar with no items carries only `tbs ` of the three. Toolbar blocks written by 2025r2.1 and earlier are observed to contain none of the three records and nothing in their place; the release that introduced them, after 2025r2.1 and no later than 2026r2.1, is not established. A reader treats the absent records as `0`, empty, and `0`, and a current IDE writes those values when it resaves such a toolbar. The toolbar companion is observed to have no multicolor field, so a writer producing a single-file toolbar from it supplies `ToolItemAllowMulticolorSymbol = 0`/`tims = 0` for each item.

The `pDTb` block's `VwBh` holds nine Inspector entries that the toolbar companion does not state: `Name`, `Index`, and `Super` in group `ID`; `Left`, `Top`, `Width`, and `Height` in group `Position`; and `Visible` and `Enabled` in group `Appearance`. All nine are marked visible. `Name` and `Super` are typed `String`, `Visible` and `Enabled` `Boolean`, and the rest `Integer`; `Width` has the initial value `100`, `Height` `32`, and `Visible` and `Enabled` `True`. The entries are normally stored in the order just given, with no initial value on `Left` and `Top`. A second order also occurs: `Width`, `Height`, `Enabled`, `Visible`, `Name`, `Index`, `Super`, `Left`, `Top`, with the initial value `0` on `Left` and `Top`. A current IDE is observed to keep that order when it resaves the file. The entries are defaults, not user-authored toolbar fields, so a writer producing a single-file toolbar from the companion supplies them.

A legacy `pTbr` block stores the same nine entries in the usual order, followed by an `InitialParent` entry that has no visibility or group record; a `pDTb` block has no `InitialParent` entry. In files saved by 2022r2 and later, every `pTbr` entry carries a `type`, with `InitialParent` typed `String`, and none carries `CPif`. Files saved by 2012r2.1 and earlier are observed to differ: every entry carries a `CPif` (XML `InheritedFrom`) record naming `Toolbar`, and `Super` and `InitialParent` carry no `type`. A current IDE resaving such a file types both as `String` and drops every `CPif`. The release at which this changed, after 2012r2.1 and no later than 2022r2, is not established for toolbar blocks; for `VwPr` groups in general the change falls after 2013r1 and no later than 2013r3.1 (see [xojo-binary-project.md](xojo-binary-project.md#semantic-mappings)).

A toolbar item states `Enabled` only when the item is disabled; an enabled item states nothing.
