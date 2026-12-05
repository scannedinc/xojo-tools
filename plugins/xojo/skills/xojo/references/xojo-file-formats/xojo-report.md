# `.xojo_report`

Report companions are tagged text layouts. A report file contains a root report, ordered bands, report controls inside those bands, and a `ReportCode` region.

## Layout shape

```text
#tag Report
Begin Report InvoiceReport
   Compatibility = ""
   Units = 0
   Width = 8.5
   Begin  PageHeader
      Type = 1
      Height = 0.5
      Begin ReportLabel TitleLabel
         Height = 0.25
         Left = 0.25
         Text = "Invoice"
         Top = 0.1000000000000000055511
         Width = 2.0
      End
   End
   Begin  Body
      Type = 3
      Height = 0.25
   End
   Begin  PageFooter
      Type = 5
      Height = 0.4000000000000000222045
   End
End
#tag EndReport
#tag ReportCode
   ...source members if present...
#tag EndReportCode
```

Band start lines intentionally have two spaces after `Begin`: the class position is empty and the final token is the band name. Do not parse them as ordinary `Begin <class> <instance>` rows.

## Bands

A band states `Type` first and the rest of its properties in name order. `Type` is not part of that order. The root block has no such exception: its `Compatibility` line is an ordinary property that leads only because no other root property name sorts before it.

Observed names include `PageHeader`, `Body`, `PageFooter`, `GroupHeader1`, `GroupHeader2`, `GroupFooter1`, and `GroupFooter2`. Band `Type` values correlate as follows:

| Type | Observed band role |
| --- | --- |
| `1` | Page header |
| `2` | Group header |
| `3` | Body/detail |
| `5` | Page footer |
| `6` | Group footer |

Values `0` and `4` and some band-ordering and grouping rules remain unassigned. Preserve the IDE's order, names, type values, and long decimal layout values.

## Report controls

Observed control classes are `ReportLabel`, `ReportField`, `ReportPicture`, `ReportRectangleShape`, and `ReportLineShape`. Each is a nested `Begin` block with geometry plus class-specific formatting/data properties. Report fields carry fields such as `DataField`, `OutputFormat`, `SummaryFunc`, `SummaryType`, and `Text`; labels carry literal `Text`. Shapes and pictures have their own border, fill, or image settings.

The control property set is extensible across Xojo versions. Copy an IDE-produced control of the same class and preserve unfamiliar fields rather than reducing it to the properties shown above.

## Geometry values

In tagged text, a band's `Height` and a report control's `Left`, `Top`, `Width`, `Height`, `X1`, `X2`, `Y1` and `Y2` are observed to be stated rounded to hundredths. The stated value is the stored IEEE-754 binary64 value correctly rounded to hundredths, with an exact tie going to the even digit, so a stored `0.125` is stated as `0.12` and a stored `1.875` as `1.88`. The rounding works on the stored binary value rather than on its decimal spelling: binary64 holds `0.415` as slightly less than 0.415, so a stored `0.415` is stated as `0.41`. The rounded value is converted to the nearest binary64 value, which is written rounded to 22 digits after the decimal point, with trailing zeros removed and at least one digit kept after the point: `0.41` is written `0.4099999999999999755751`, `2.11` is written `2.109999999999999875655`, and `6` is written `6.0`. Whether the rule holds for a report whose `Units` is not `0` is not established.

A binary project may hold a geometry value with more than two decimals, as a `Dbl ` or, in files written by older releases, as a lexical `Strn` such as `0.415`. A reader must accept a stored geometry value of any precision, and a lossless binary rewrite preserves the value and its primitive as stored rather than rounding it.

## Inspector entries

A report has Inspector entries in the binary and XML forms, although the report companion has no [`ViewBehavior`](shared-text-grammar.md#inspector-behavior-viewbehavior) region. Two forms are observed, both in files written by the same Xojo releases, and Xojo keeps whichever form a project stores when it saves the project. One begins with a hidden entry `mFooterTop` in group `Behavior`, of type `Integer` with the initial value `0`, followed by `Name`, `Index`, `Super`, `Left` and `Top`, none of which carries a type. The other begins with a hidden entry `FooterTop` in group `Behavior`, of type `Integer` with no initial value, followed by the same five entries in name order, `Index`, `Left`, `Name`, `Super` and `Top`, each carrying a type: `String` for `Name` and `Super`, and `Integer` for the other three.

In both forms the five base entries are visible; `Name`, `Index` and `Super` are in group `ID`, and `Left` and `Top` in group `Position`. `Index` has the initial value `2147483648`, the [unsigned spelling](shared-text-grammar.md#scalar-values) of the control-set sentinel `-2147483648`; `Left` and `Top` have the initial value `0`; `Name` and `Super` have none. A writer producing a binary or XML project from a report companion must supply one of these forms. Which form Xojo writes for a report that has no stored entries is not established.

## Report code

The trailing `ReportCode` region is the source container for report methods, properties, events, constants, and related class members. Executable report code uses the member grammar in [xojo-code-language.md](xojo-code-language.md).
