# `.xojo_project`

A project manifest is line-oriented UTF-8 text containing the project header, ordered Navigator items, and project and target settings. Known gaps and unresolved fields are collected under [Blind spots](#blind-spots).

---

## File structure and parse rules

A `.xojo_project` file is **line-oriented UTF-8 text**, with no sections, no nesting, and no comments. Every line is `Key=Value`.

**Line separation is LF, CRLF, or CR.** LF is by far the most common, but all three occur in manifests the IDE itself writes. The convention is a property of an individual file, not of a project type or a format generation: a file uses one of the three throughout rather than mixing them, and a save does not treat every file alike. A save over an existing project rewrites only the manifest and the changed files, so an unchanged file keeps its convention; a save under a new name rewrites every file. A class, window or module companion that is rewritten keeps the convention it was read with: an application class in CRLF stays CRLF beside LF files, and one in LF stays LF beside CRLF files. The manifest, a menu bar and a build automation file do not keep theirs. Whenever one of them is written, in place or under a new name, it takes the convention of a class, window or module the manifest lists, whatever the file used before. A menu bar or build automation file takes that of the nearest such item listed before it, and the manifest takes that of the last such item listed at all. A manifest in LF beside a CRLF window therefore becomes CRLF on the next save, and in a project that lists an LF class, then the build automation, then a CRLF module, the build automation is written in LF and the manifest in CRLF. A menu bar or build automation file never supplies the convention. What one of them takes when no class, window or module is listed before it is not established. A reader must therefore split on any of the three — universal newline handling — and must not assume LF. A writer is free to emit LF.

**A final line terminator is normal but not guaranteed.** Manifests occur whose last line ends at end-of-file with no terminator, so a reader must treat the final line as a line. This is the same rule the companion formats follow — see [`.xojo_script`](xojo-script.md).

Three line categories, in order: header, item references, settings.

- **Key order is stable.** Xojo writes keys in a fixed order. Preserve that order when editing a manifest.
- **Duplicate keys are legal** for item references (`iOSLayout` appears twice in the iOS project). A parser must accumulate, not overwrite.
- **Values are never quoted or escaped**, including JSON blobs and values containing spaces. A value runs to end-of-line.
- **Empty value ≠ absent.** `InfoVersion=` is a present key with an empty string.
- **An omitted key means "the default"** — but which keys omit, and at which value, is inconsistent. See [Defaults and omission](#defaults-and-omission).

### Header

```
Type=Desktop
RBProjectVersion=2026.021
MinIDEVersion=20210300
OrigIDEVersion=20260201
```

| Key | Meaning |
|-----|---------|
| `Type` | `Desktop`, `Console`, `Web`, `Web2`, `iOS`, `Mobile` (Android). Binary `prTp` and XML `ProjectType` store the same choice as a number, pairing Desktop `0`, Console `1`, web `3`, iOS `4`, Mobile `5`; the number `2` has no known meaning. Number `3` covers both `Web` and `Web2`, which a separate record tells apart — see [Web generations](#web-generations) |
| `RBProjectVersion` | IDE that last saved it, in the same spelling as the Project block's `ProjectSavedInVers`. The spelling is the four-digit year, a dot, the two-digit release number and, only when the bug-fix number is not zero, that number as a further digit: `2026.031` is 2026r3.1, `2025.03` is 2025r3 and `2015.024` is 2015r2.4. "RB" is vestigial *REALbasic*, and a `.rbvcp` manifest carries a Real Studio version here |
| `MinIDEVersion` | Oldest IDE that can open it, `YYYYRRVV` |
| `OrigIDEVersion` | IDE that created it (`20260201` = 2026r2.1). May be absent, or present as `00000000` when the creating version is not recorded. A file written under a new name records the writing IDE here, because that write creates the project; a file written back over itself does not, so a project that never carried the field keeps `00000000` however often it is saved |

`MinIDEVersion` follows from the project type and, for some types, from what the project contains. The values below are observed; where more than one row applies, the value observed is the largest of them.

| Project | `MinIDEVersion` |
|---|---|
| Console | `20070100` |
| Desktop whose application class is a subclass of `Application` | `20070100` |
| Desktop whose application class is a subclass of `Application`, containing a multi-resolution image (`MultiImage` item) | `20150400` |
| Desktop whose application class is a subclass of `Application`, containing a `DesktopWindow` item | `20210300` |
| Desktop whose application class is a subclass of `DesktopApplication` | `20210300` |
| Web | `20110400` |
| iOS | `20140300` |
| iOS containing a color group (`ColorAsset` item) | `20190300` |
| Mobile (Android) | `20190200` |
| Web2 | `20200200` |

The application class's superclass is the main factor for a desktop project, but not a strict one. A project whose application class is a subclass of `Application` can carry `20210300` without containing a `DesktopWindow` item; what raises the value in that case is not established. A project whose application class is a subclass of `DesktopApplication` and that was last written by 2021r3 can carry `20070100`. A Console project can carry `20190200`; what raises the value there is not established. A picture item (`Picture`) does not raise the value. A multi-resolution image leaves a `DesktopApplication`, iOS, Mobile or Web2 project at its type's value, and a color group leaves a `DesktopApplication`, Mobile or Web2 project at its type's value. Files written by older IDEs carry other `YYYYRRVV` values. A reader must accept any value and must not derive the project type or the desktop generation from this field.

The IDE does not simply carry a stored `MinIDEVersion` forward when it writes a project. A stored value below the one the table gives for the project's type and contents is raised to it, so a `DesktopApplication` project stored with `20070100` is written with `20210300`. A stored value that neither the type nor the contents produce can be replaced by the type's value. A stored value above the one the table gives is observed to survive a save, as in the `Application`-based projects at `20210300` described above. A `Web` project that the IDE upgrades to `Web2` when opening it is written with `20200200`. A manifest written by an early IDE can lack the `MinIDEVersion` line, and the IDE writes the table's value when it saves such a project. A writer creating a new project takes the value from the table.

`OrigIDEVersion` spells a release as `YYYYRRVV` with the bug-fix number in `VV`: `20200201` is 2020r2.1 and `20260201` is 2026r2.1. Releases of 2019 are observed to place the bug-fix number in the tens digit instead, so `20190210` is 2019r2.1, `20190310` is 2019r3.1 and `20190320` is 2019r3.2. A reader converting the value to a release name must allow for both placements. The binary `IDEv` record and the XML `IDEVersion` element carry the same field.

### Startup items

Between the last item row and the first setting, a manifest names the items the application opens with. Each value is the item's Navigator name, not its ID, so renaming the item means updating the line.

| Key | Project type | Names | Binary and XML |
| --- | --- | --- | --- |
| `DefaultWindow` | Desktop, Web, Web2 | the default window (`DesktopWindow` or legacy `Window`), or the default web page (`WebView`) | `DefaultViewID` / `DVew` |
| `AppMenuBar` | Desktop | the application's `MenuBar` item | the `MenuBar` property value of the application class |
| `DefaultLayout` | iOS, layout generation | the iPhone `iOSLayout` | `DefaultViewID` / `DVew` |
| `DefaultTabletLayout` | iOS, layout generation | the iPad `iOSLayout` | `DefaultTabletViewID` / `TVew` |
| `DefaultScreen` | iOS, screen generation | the iPhone `iOSLayout` or `iOSScreen` | `DefaultViewID` / `DVew` |
| `DefaultTabletScreen` | iOS, screen generation | the iPad `iOSLayout` or `iOSScreen` | `DefaultTabletViewID` / `TVew` |
| `DefaultMobileView` | Mobile (Android) | the phone `MobileScreen` | `DefaultViewID` / `DVew` |
| `DefaultMobileTabletScreen` | Mobile (Android) | the tablet `MobileScreen` | `DefaultTabletViewID` / `TVew` |

The text form spells out six keys for what the binary and XML forms hold as two item IDs: one default view and one tablet view. Which key a writer uses follows the project type and, for iOS, the generation of its layouts; see [xojo-code-ui.md](xojo-code-ui.md). The phone and tablet lines may name the same item.

- **Order is fixed:** the phone or window line, then the tablet line, then `AppMenuBar`.
- **A line is omitted, never written empty,** when the project has no such item. A Desktop project may state `AppMenuBar` alone, `DefaultWindow` alone, or neither, and an iOS project may state `DefaultLayout` with no tablet line.
- **A Console project states none of them.**

### Web generations

Project type `3` covers two generations of web project, so the number alone does not name the `Type` token. The generation is carried by a separate record in the project block: binary `Web2`, XML `WebVersion`. It is written with the value `1` in a `Web2` project and left out entirely in a `Web` project, so absence is the signal for the earlier generation. A reader that maps type `3` to `Web2` without consulting that record silently converts a `Web` project into a `Web2` one.

The header version fields move with the generation, because the two generations belong to different eras of the IDE, but neither states it. `MinIDEVersion` records the oldest IDE that can open the file and `RBProjectVersion` names the IDE that last saved it. The `WebVersion` record is the field that names the generation, and it is the one to read.

The two generations also differ in which build settings reach the manifest. A `Web` project states `WebLaunchString` and `WebDisconnectMessage`; a `Web2` project states neither and adds `WebHostingDomain`. The launch-string and disconnect-message records themselves are present in both generations' binary and XML forms; only the manifest key set differs.

### Project item rows

```text
<Kind>=<Name>;<RelativePath>;&h<ID>;&h<ParentID>;<Boolean>
```

Example:

```text
Folder=UI;UI;&h0000000031BB07FF;&h0000000000000000;false
DesktopWindow=Main;UI/Main.xojo_window;&h0000000015DA9FFF;&h0000000031BB07FF;false
```

| Field | Notes |
|-------|-------|
| `Kind` | IDE role, not the companion-file extension |
| `Name` | Name shown in the Navigator |
| `RelativePath` | Companion or external file, relative to the project file |
| `ID` | Opaque 64-bit hexadecimal item identity |
| `ParentID` | Zero for a top-level item; otherwise another item's ID |
| Boolean | `true` when the companion is an encrypted class, `false` otherwise |

A `Picture` row has two further fields after the boolean, so it always has seven:

```text
Picture=<Name>;<RelativePath>;&h<ID>;&h<ParentID>;false;<Transparent>;&h<MaskID>
```

```text
Picture=LogoMask;../Images/LogoMask.png;&h000000004E21B7FF;&h0000000000000000;false;0;&h0000000000000000
Picture=Logo;../Images/Logo.png;&h000000003A5C27FF;&h0000000000000000;false;0;&h000000004E21B7FF
```

`Transparent` is `0` or `1` and corresponds to the `pPic` record `tran` (XML `ItemTransparent`). `MaskID` is the item ID of another `Picture` item whose image serves as this picture's mask, or zero when the picture has no mask. It is written in the same spelling as the row's own `ID`; see [IDs and cross-references](#ids-and-cross-references). A mask ID need not resolve to an item in the same manifest, and a reader keeps an unresolved one rather than clearing it. Rows of every other kind have the five fields above, in both `.xojo_project` and `.rbvcp` manifests. A reader must not reject or truncate a seven-field `Picture` row, and a writer must emit both fields on every `Picture` row.

In RbBF the mask is the `pPic` record `mask`, an `Int ` holding the low 32 bits of the mask picture's item ID. It is omitted when the picture has no mask, and its absence corresponds to a zero `MaskID`. A `pPic` block also stores the item name a second time in a `text` record (XML `ItemText`), which the manifest does not state; a writer sets it to the item name. Two cases are not established. A mask ID with bit 31 set has not been observed; a writer applies the same sign extension as for an item ID. A `Transparent` value of `1` is observed only in tagged text, so its binary form is not established.

`Name` and `RelativePath` are UTF-8. A non-ASCII name is spelled with the same bytes in the path field, in settings that name the item such as `AppMenuBar`, in the companion's own declaration and in the binary `Name` record, and Xojo-written projects are observed to use the precomposed form. The companion's directory entry need not match those bytes. On macOS, the entry can hold the decomposed form of a name that the manifest states precomposed, such as `u` followed by U+0308 where the path field has `ü` (U+00FC). A reader must compare path components with directory entries under Unicode canonical equivalence, normalizing both to one form. It must not report a companion as missing because the bytes differ.

Do not split unrelated setting values merely because they contain semicolons. For example, `AppIcon=Project.xojo_resources;&h0` is a two-field setting, not an item row.

### External items in binary form

An item made external with **Make External** is exported beside the project rather than inlined. The IDE offers two forms — `.xojo_binary_code` and `.xojo_xml_code` — and never `.xojo_code`. Dragging a `.xojo_code` file into the Navigator instead *copies* it into the project folder and references the copy, so a `.xojo_code` companion is always an ordinary internal item.

The binary form is its own `RbBF` container rather than tagged text: a 20-byte header of magic, format version `1`, two reserved integers, and the header size, followed by one or more `Blok` records and closing with `EOF!`. This is the earlier container revision; the 28-byte version `2` header used by Xojo Binary Project adds two further fields. See [xojo-binary-project.md](xojo-binary-project.md).

Three properties of this companion are easily assumed and are not guaranteed.

**It may hold more than one block.** A single `.xojo_binary_code` file can carry several `pObj` blocks — one exporting a class hierarchy holds five, including a subclass of `TCPSocket`. A reader must not assume a single block. The XML form differs here: `.xojo_xml_code` carries exactly one.

**It is not necessarily encrypted.** The extension does not imply encryption. A companion holding plaintext records is ordinary and common, with the `Strn` payloads yielding readable source. Encryption is signalled by the block flags word in the block header, where bits 0 and 1 both indicate an enciphered block. A reader should decode the container and treat it as unreadable only when those flags are set.

**The row's boolean does not mark encryption.** The boolean field of an item row is not an encryption flag; a row referencing such a companion carries `false` like any other.

A `.xojo_binary_code` file may also contain **several concatenated documents**, each with its own `RbBF` signature and closing `EOF!` marker. In such a file the header-size field of the first document holds the header length as usual, while the documents that follow hold an absolute offset from the start of the file — that document's own start plus the header length. A reader that walks documents by signature rather than by header arithmetic will handle both forms. The concatenated documents may serialize the same blocks repeatedly — the same block identifiers and record contents, differing only in each document's own group-identifier sequence — so a reader must not assume each document contributes distinct items.

### External item rows

A project refers to an external item through an ordinary item row. The row's `Kind` is the kind the contained item would have as an inline item, and its path names the external file itself, extension included:

```text
Module=Utilities;../Shared/Utilities.xojo_binary_code;&h000000002AB60FFF;&h0000000000000000;false
Interface=RequestHandler;../Shared/RequestHandler.xojo_xml_code;&h000000004AFDCE5E;&h0000000000000000;false
```

Saving a project as Xojo Project does not turn an external item into a `.xojo_code` companion, so a text project can reference a binary or XML external file. The file is referenced where it stands, which can be beside the project, in a folder below it, or elsewhere, and the IDE is observed to leave a binary external file unchanged. Projects carried forward from earlier IDEs also name external files with the extension `.rbo`, for the version-1 `RbBF` container described above, or `.xml`, for the single-block XML form used by `.xojo_xml_code`; the IDE keeps whichever extension a project states, in the manifest row and in the binary `pExt` block's `ppth`. A reader must identify an external code file's container from its content rather than from its extension. The path is relative to the manifest like any other external path; see [External assets](#external-assets).

The row's identity belongs to the referencing project. In a binary project the reference is a `pExt` block: its ID and `Cont` are the row's `ID` and `ParentID`, and its `Name` is the row's `Name`. The block inside the external file carries its own ID and container. They describe the project the item was exported from and are not the item's identity in a project that references the file. Several projects can reference one external file under different IDs, and two external files can hold blocks with the same ID.

The row `Kind` follows the contained block as it would for an inline item. `pVew` is written as `Window`. `pObj` is written as `Module` when `bCls` is `0`, as `Class` when `bCls` is `1`, and as `Interface` when `bNtr` is also `1`. In an XML external file, `IsClass` and `IsInterface` play the same roles. Which `Kind` a row carries when the external file holds more than one block is not established. A `pExt` block is observed in some files to end with a `VwBh` group identical to the contained block's, which repeats the item's Inspector behavior. The `pExt` block's file-reference records are described in [xojo-binary-project.md](xojo-binary-project.md#file-references).

### Item kinds

| Kind | Companion or payload |
| --- | --- |
| `Class`, `Interface`, `Module`, `Worker`, `WebStyle` | `.xojo_code` |
| `BuildSteps` | build-automation `.xojo_code` |
| `DesktopWindow`, legacy `Window` | `.xojo_window` |
| `DesktopToolbar`, legacy `Toolbar` | `.xojo_toolbar` |
| `MenuBar` | `.xojo_menu` |
| `WebSession`, `WebView`, `WebContainer`, `WebToolbar` | `.xojo_code` |
| `MobileScreen`, `MobileContainer` | `.xojo_code` |
| `iOSScreen`, legacy `iOSView`, `iOSContainerControl`, `iOSLayout`, `iOSLaunchScreen` | `.xojo_code` |
| `FileTypeSet` | `.xojo_filetypeset` |
| `ColorAsset` | `.xojo_color` |
| `MultiImage`, `Icon`, `AppIcons`, `LaunchImages` | `.xojo_image` |
| `Report` | `.xojo_report` |
| `SQLiteLocalConnection` | `.xojo_database_connection` |
| `Picture`, `Sound`, `Movie`, `RawData`, `AppleScript`, `Plist` | referenced external file; a `Picture` row has seven fields |
| `NotificationCenter` | class-like `.xojo_code` |
| `Library` | source-library folder; child source items hold its API |
| `Folder` | Navigator/disk directory, no companion file |

Kinds are IDE semantics, not extensions. For example, an app icon and an ordinary image both use `.xojo_image`, but their item kinds differ. An external item names its external file instead of the companion listed here; see [External item rows](#external-item-rows). A `WebView` row covers both a web page and a web dialog; the companion's `Begin` class tells them apart.

### Navigator parents, folders, and module namespaces

`ParentID` is significant. A child of a `Folder` appears beneath that project folder and normally has a correspondingly nested disk path:

```text
Folder=Extras;Extras;&h000000004B9BC7FF;&h0000000000000000;false
Folder=iOSDesignExtensions;Extras/iOSDesignExtensions;&h000000000D697FFF;&h000000004B9BC7FF;false
Module=UIKit;Extras/iOSDesignExtensions/UIKit.xojo_code;&h0000000048070FFF;&h000000000D697FFF;false
```

A `Folder` name may itself contain `/`. The character is part of the item's name, not a separator between two items, but it does become a directory separator in the path field and on disk, so one such folder yields more than one level of nesting:

```text
Folder=UI;UI;&h000000007358DD00;&h0000000000000000;false
Folder=Desktop/Tablet;UI/Desktop/Tablet;&h0000000035044FFF;&h000000007358DD00;false
```

Here a single project folder named `Desktop/Tablet` sits inside `UI` and its children are written under `UI/Desktop/Tablet/`. A reader must not infer the item hierarchy from the depth of the path field; `ParentID` is the authority. A writer must expand the name rather than escaping or substituting the `/`.

The other characters observed in names pass into the path field as written, with no escaping, substitution or removal: spaces, `.` (including a trailing `.`, which a folder's directory keeps), apostrophes, `&`, `-`, parentheses and non-ASCII letters. A name longer than 31 characters is not shortened. The treatment of characters that file systems reserve, such as `:` and `\`, and of a leading or trailing space, is not established. For comparing a non-ASCII name with its directory entry, see [Project item rows](#project-item-rows).

A class, interface, or module whose parent is a `Module` is in that module's namespace. A nested class can also use a module as its parent:

```text
Module=UIKit;Extras/iOSDesignExtensions/UIKit.xojo_code;&h0000000048070FFF;...;false
Class=UIColor;Extras/iOSDesignExtensions/UIKit/UIColor.xojo_code;&h000000000E1A86FB;&h0000000048070FFF;false
```

Directory nesting alone is therefore not authoritative. Resolve the parent ID to distinguish a plain project folder from a module namespace. Nested modules use the same parent-ID mechanism.

### IDs and cross-references

Item IDs are allocated when a project is created; they are not derived from names. Recent IDs often have their low 11 bits set and fit below `2^31`, but older files violate both patterns and may set the high 32 bits. Treat every ID as an opaque 64-bit identity: never validate, truncate, or generate one from the recent pattern.

The upper half of an IDE-written ID is the sign extension of bit 31 of the lower half — `FFFFFFFF` where that bit is set, `00000000` where it is clear — so it carries no information of its own, which is why the binary and XML forms can store the low 32 bits alone and still name the same item. A hand-edited manifest can hold an upper half that is neither value, or the wrong one of the two. A reader must not assume the relationship holds, and a writer must not recompute an upper half it was given.

An ID outside that pattern is not stable, because the sixteen digits are carried as a signed 64-bit value in a binary64. Any magnitude below `2^53` survives exactly, which covers every ID the format itself allocates: a positive 32-bit value and a sign-extended negative one are both small enough. A larger magnitude is rounded to the nearest representable double, ties to even, so an ID such as `&hDEADBEEF5CF31FFF` becomes `&hDEADBEEF5CF32000` — a different item identity, arrived at silently.

The rounding is a property of how the value is carried rather than of the manifest grammar, and it applies before the low 32 bits are taken, so the binary and XML forms of a rounded item hold the rounded low half. Cross-references follow: a child's `ParentID` is rewritten to the parent's rounded ID, and the project stays internally consistent while naming items it was not given.

| Written | Signed magnitude | Read back as |
| --- | --- | --- |
| `&h001FFFFFFFFF0001` | below `2^53` | `&h001FFFFFFFFF0001` |
| `&h0020000000000002` | `2^53 + 2`, representable | `&h0020000000000002` |
| `&h0020000000000001` | `2^53 + 1` | `&h0020000000000000` |
| `&hFFE00000FFFF0001` | below `2^53`, negative | `&hFFE00000FFFF0001` |
| `&hFFDFFFFF00000003` | past `2^53`, negative | `&hFFDFFFFF00000004` |
| `&hDEADBEEFCAFE0005` | far past `2^53` | `&hDEADBEEFCAFE0000` |

Treat `2^53` as the point beyond which an item ID stops round-tripping through this format at all.

IDs must be unique within one manifest, and every nonzero parent ID must resolve to another item row. Xojo may replace duplicate IDs and reset unresolved parents to the root when saving. A validator should report both conditions as errors.

The low 32-bit identity pattern can appear elsewhere as a signed decimal:

- a window's `MenuBar` property;
- a toolbar button's `Icon` property;
- an iOS layout `Target`;
- other designer references.

For example, hexadecimal image ID `&h000000000C2ABFFF` appears as positive decimal `204128255` in a toolbar button. A legacy manifest ID such as `&hFFFFFFFFB7E87A7B` appears in a window as `-1209501061`: the same low 32 bits interpreted as a two's-complement signed integer. To resolve a designer reference, compare its raw 32-bit pattern with the manifest ID's low 32 bits. Do not convert the entire 64-bit spelling to decimal, and do not truncate or rewrite the manifest ID itself.

### External assets

Pictures, sounds, movies, scripts, plist files, and raw data are not copied into the text manifest. The item row points to the source file, often with `../` components:

```text
Sound=Pop;../Sounds/Pop.wav;&h...;&h...;false
RawData=invoice;../invoice.html;&h...;&h...;false
AppleScript=Add;../Add.scpt;&h...;&h...;false
```

The Navigator name becomes the project symbol, and an external item's name is observed to hold only ASCII letters, digits and underscores and to begin with a letter. An item added from a file is named after the file without its extension, with the characters a symbol cannot contain removed. Spaces, `-` and `&` are observed to be removed, so `gasoline-tank.jpg` becomes `gasolinetank` and `French Alps.jpg` becomes `FrenchAlps`. How other punctuation, non-ASCII letters and a leading digit are handled is not established. The item can be renamed afterward, so its name need not resemble the file's, and two items can reference the same file. A reader takes the file from the path field, never from the name.

Preserve the parent ID. A Navigator parent does not require the referenced file to reside in a matching disk directory. The row of any external item states where the file actually is, independent of the item's parents. External items include sounds, movies, AppleScripts, pictures, plists and raw data, as well as external classes, interfaces, modules and windows. Such an item can remain next to the manifest, or in a directory of its own, while its parent ID places it in a nested Navigator folder. A file may happen to sit where the parent chain would put a companion, but its path is not derived from the chain.

The path is relative to the manifest, not to the file it names, so it is a function of where the manifest itself sits. Writing a manifest at a different depth from the one it was read at must resolve the stored path against the original location and re-express it against the new one; carrying the string across unchanged aims it somewhere else. The same holds for the paths inside a copy-file build step, which are relative to the project that states them. Two manifests in different directories therefore state different paths for one file, and both are correct.

### Libraries and dependencies

A source library is a folder-like project item whose child classes and modules use its ID as their parent:

```text
Library=Library1;Library1;&h000000003B5427FF;&h0000000000000000;false
Class=Fruit;Library1/Fruit.xojo_code;&h000000004C4907FF;&h000000003B5427FF;false
```

Building it produces a `.xojo_library` archive; see [xojo-library.md](xojo-library.md). A consuming project does not require a corresponding manifest item to inherit the archive's public classes or call its public module methods. Do not add a guessed `Library=` row to a consuming project.

`ProjectDependencies` accepts an unquoted Maven-style dependency:

```text
ProjectDependencies=androidx.print:print:1.1.0
```

The delimiter and escaping for multiple coordinates remain unknown. No separate framework or plugin manifest item is currently known.

---

## `BuildFlags`

A hex bitmask written `&hNNNN`. It mixes **two unrelated concerns** — which targets to build, and one Shared build option. This is the most misleading thing in the format.

Do not confuse it with source-item `CompatibilityFlags` expressions, which control whether a class or member is included for particular project types, 32/64-bit targets, and API generation. Those expressions are documented in [shared-text-grammar.md](shared-text-grammar.md).

| Bit | Hex | Control | Where |
|----:|-----|---------|-------|
| 0 | `&h0001` | unidentified, Opaque; see below | Desktop |
| 4 | `&h0010` | **Windows** target checkbox | Desktop, Console, Web |
| 7 | `&h0080` | **Linux** target checkbox | Desktop, Console, Web |
| 8 | `&h0100` | **Include Function Names** — *not a target* | all |
| 11 | `&h0800` | unidentified; see below | Desktop |
| 12 | `&h1000` | **macOS** target checkbox | Desktop, Console, Web |
| 13 | `&h2000` | unidentified, Opaque; see below | Desktop, Console, Web, iOS |
| 14 | `&h4000` | **This Computer** target checkbox | Desktop, Console |
| 15 | `&h8000` | **Xojo Cloud** target checkbox | Web |

Bit `&h1000` also decides whether the binary and XML forms carry `BCXF` / `BuildCarbonExecutableFormat`, a record with no manifest key. In a file written by a current IDE the record is present, with value `1`, exactly when the bit is set. A file saved by an older IDE can have the bit without the record, and the IDE adds the record when it saves the project.

### Target combinations

| Targets checked | Desktop | Console | Web |
|-----------------|---------|---------|-----|
| *(nothing)* | `&h0900` | `&h0100` | `&h0100` |
| run target only *(as shipped)* | `&h4900` | `&h4100` | `&h8100` |
| + macOS | `&h5900` | `&h5100` | `&h9100` |
| + Windows | `&h4910` | `&h4110` | `&h8110` |
| + Linux | `&h4980` | `&h4180` | `&h8180` |
| all four | `&h5990` | `&h5190` | `&h9190` |

"Run target" = This Computer (Desktop, Console) or Xojo Cloud (Web). `&h4000` and `&h8000` never coexist: a Web project's target list has Xojo Cloud and no This Computer, and vice versa.

### `&h0100` is "Include Function Names"

Bit 8 controls **Include Function Names** and is on by default in every project type. It is not a project-type marker; clearing it disables the option.

### `&h0800` normally follows the project type

This bit is normally set in Desktop projects and clear in Console, Web, iOS and Android projects, and no control moves it. A project saved by an older IDE can deviate: a Desktop project may lack the bit and a Console project may carry it. When the IDE opens a binary project it sets the bit in a Desktop project and clears it in every other project type, so a binary written by a current IDE always follows the project type. When it opens a text project it keeps the stated value, so a text project written by a current IDE can still deviate. Its meaning and corresponding UI control, if any, are unknown.

### `&h0001` and `&h2000` are unassigned

Neither bit has a known meaning or control; both are Opaque. `&h0001` occurs in Desktop projects, and an IDE save keeps it. `&h2000` occurs in Desktop, Console, Web and iOS projects. When the IDE opens a binary project it clears `&h2000`; when it opens a text project it keeps it.

### The run-target bit in iOS and Android

Both ship `&h4100`, so `&h4000` is set — but neither shows any target checkboxes; Build Settings contains only *Shared* and one platform row with no checkbox.

`Build Automation.xojo_code` also carries Linux, Mac OS X, and Windows step lists in iOS, Android, and Web projects. Whether the manifest stores a hidden target superset is unknown.

### Practical rule

Modify **only** bits 4, 7, 12, 14, 15 (targets) and bit 8 (function names). Preserve everything else rather than recomputing. A converter that reproduces what the IDE writes after opening a binary project applies the two load rules above: `&h0800` set exactly in a Desktop project, and `&h2000` clear. A converter reading a text project preserves the stated integer.

```
&h5990  (Desktop, all four targets, function names on)
  = &h0010 Windows | &h0080 Linux | &h0100 FunctionNames
  | &h0800 (Desktop, unidentified) | &h1000 macOS | &h4000 ThisComputer
```

---

## Architecture

`MacBuildArchitecture`, `WindowsBuildArchitecture`, and `LinuxBuildArchitecture` use one shared enum in Desktop, Console, and Web projects.

| Value | Architecture | macOS | Windows | Linux |
|------:|--------------|:-----:|:-------:|:-----:|
| `0` | x86 32-bit | — | ✔ | ✔ |
| `1` | x86 64-bit | ✔ | ✔ | ✔ |
| `2` | ARM 32-bit | — | — | ✔ |
| `3` | ARM 64-bit | ✔ | ✔ | ✔ |
| `4` | Universal (x86-64 + ARM64) | ✔ | — | — |

"—" means the popup doesn't offer it for that platform.

### Zero is written by omission

Setting a platform to **x86 32-bit** deletes its `*BuildArchitecture` key rather than writing `=0`.

**A missing `*BuildArchitecture` means x86 32-bit, not "unspecified".** A tool that treats absence as "leave alone" silently disagrees with the IDE.

### Popup order is not numeric order

Linux lists `ARM 32-bit, x86 32-bit, x86 64-bit, ARM 64-bit` — i.e. `2, 0, 1, 3`. Identical in all three types. Never infer the enum from menu position.

### iOS and Android

Both carry `MacBuildArchitecture=1` by default and no Linux/Windows architecture keys, with no architecture control anywhere in their UI. An iOS project is also observed with `MacBuildArchitecture=3`, which an IDE save keeps. An iOS manifest written by an older IDE can lack the key, and the IDE writes `1` when it saves such a project.

---

## The Shared pane

Common to all five project types.

| Inspector label | Key | Encoding |
|-----------------|-----|----------|
| Major Version | `MajorVersion` | integer |
| Minor Version | `MinorVersion` | integer |
| Bug Version | **`SubVersion`** | integer |
| Stage Code | `Release` | `0`=Development `1`=Alpha (uncertain) `2`=Beta `3`=Final |
| Non Release Version | `NonRelease` | integer |
| Auto Increment Version | `AutoIncrementVersionInformation` | `True`/`False` |
| Version | **`ShortVersion`** | string |
| Copyright | **`LongVersion`** | string |
| Description | **`InfoVersion`** | string |
| Use Builds Folder | `UseBuildsFolder` | `True`/`False` |
| Include Function Names | `BuildFlags` bit `&h0100` | — |
| Language | `BuildLanguage` | `&h0`=Default, `&h1`=English; `&h4` also occurs; see [Language and encoding keys](#language-and-encoding-keys) |
| Optimization Level | `OptimizationLevel` | `0`=Default `6`=Moderate `4`=Aggressive |
| Command Line Arguments | `DebuggerCommandLine` | string |
| Supports Hi-DPI | `HiDPI` | omitted when off |
| Supports Dark Mode | `DarkMode` | omitted when off |

Hi-DPI and Dark Mode appear on Desktop and Web; Android has Dark Mode on its target pane instead. Web adds Port, SSL Port, Application Identifier, Debug Port and Launch Browser to this pane, as described under Web below.

The codes for `Release=1` and `BuildLanguage` values beyond Default and English remain uncertain; see [Blind spots](#blind-spots).

### Three labels that do not match their keys

The labels map to keys as follows:

- Inspector **Version** → `ShortVersion`
- Inspector **Copyright** → `LongVersion`
- Inspector **Description** → `InfoVersion`

Guessing from key names gets all three wrong. `SubVersion` is likewise the **Bug Version** field.

### `OptimizationLevel` is not ordinal

`Default=0`, `Moderate=6`, and `Aggressive=4`. Sorting or clamping this value is meaningless; treat it as an opaque code.

### Language and encoding keys

`BuildLanguage`, `DebugLanguage` and `DefaultEncoding` are written once in every manifest. They hold the binary project records `CLan`, `DLan` and `DEnc` (XML `CurrentLanguage`, `DefaultLanguage` and `DefaultEncoding`), each written as `&h` followed by the stored integer in hexadecimal without leading zeros. `DebugLanguage` has no control on the pane, but it is not fixed at `&h0`: it carries whatever `DLan` holds, and it can differ from `BuildLanguage` in either direction. Both language keys are observed with the values `&h0`, `&h1` and `&h4`. `&h0` (Default) and `&h1` (English) agree with the constant-instance language codes in [xojo-code-language.md](xojo-code-language.md#constants-and-localization); whether other values follow that numbering is not established. `DefaultEncoding` holds a text-encoding code: `&h8000100` is UTF-8, and `&h0` is the only other observed value; its meaning is Opaque. An IDE save keeps all three values.

---

## Defaults and omission

Some booleans vanish from the file at their default; others are always written. There is **no general rule** — a parser must know each key.

| Omitted when off | Always written |
|------------------|----------------|
| `HiDPI` | `UseGDIPlus=False` |
| `DarkMode` | `IncludePDB=False` |
| `LinuxNormalizeControlSizes` | `WebLaunchBrowser=False` |
| `*BuildArchitecture` (at `0`) | `CopyRedistNextToWindowsEXE=False` |
| newly-added iOS `Capabilities` entries | `MacUICompatibilityMode=False` |
| | `AgenticMode=False` |

The polarity differs too: `DarkMode` and `HiDPI` write `True` and omit `False`, while `*BuildArchitecture` omits its *first* enum value.

A manifest saved by an older IDE lacks the settings keys introduced after it. When the IDE saves the project it adds those keys. Most take the value a newly created project holds, but `UseWebView2` is written `False`. `HiDPI`, `DarkMode`, `LinuxNormalizeControlSizes` and the Linux and Windows architecture keys are not added, so a project that lacked one of them keeps that setting off or at x86 32-bit. A missing `MacBuildArchitecture` is written as `1`, whether the key postdates the manifest or was omitted at x86 32-bit, which the macOS popup does not offer. The binary project records change the same way.

---

## Agentic Mode

```text
AgenticMode=False
```

`AgenticMode` records whether the IDE enters Agentic Mode when it opens the project. It has no Build Settings control; the mode is set from **File > Agentic Mode** and from the **for AI (Agentic Mode)** checkbox in the Project Chooser. The key is written when the project is saved, not when the mode changes, so it can differ from the mode currently in effect.

- The values are `True` and `False`.
- A manifest written by Xojo 2026r3 or later states the key at either value, in every project type. A manifest written by an earlier version has no such key, and its absence means `False`.
- It is the last line of the manifest, after every other setting.
- The setting exists in the text manifest only. No RbBF record and no XML element carries it, so a project saved in either single-file form loses it. A writer producing a manifest from one of those forms states `AgenticMode=False`.

The files the mode keeps beside the manifest are described in [agentic-mode.md](agentic-mode.md).

---

## Per-target panes

### macOS / Windows / Linux (Desktop, Console, Web)

| Inspector label | Key | Encoding |
|-----------------|-----|----------|
| Mac App Name | `MacCarbonMachName` | "Carbon" is vestigial |
| Windows App Name | `WindowsName` | output filename |
| Linux App Name | `LinuxX86Name` | output filename, regardless of architecture |
| Bundle Identifier | `OSXBundleID` | string |
| Product Name | `WinProductName` | string |
| Internal Name | `WinInternalName` | string |
| File Description | `WinFileDescription` | string |
| Company Name | `WinCompanyName` | ships `Example` |
| Minimum Version → mac OS | `MacOSMinimumVersion` | blank = IDE default (`11.0` placeholder) |
| UI Compatibility Mode | `MacUICompatibilityMode` | `True`/`False`, Desktop only; binary `MUIC` and XML `MacUICompatibilityMode` exist only when `True`. The iOS equivalent is `iOSUICompatibilityMode` with binary `iUIC`. |
| Normalize Control Sizes | `LinuxNormalizeControlSizes` | omitted when off, Desktop only |
| MDI | `MDI` | **integer `0`/`1`**, not a boolean |
| MDI Caption | `MDICaption` | string |
| Include Runtime DLL's | `CopyRedistNextToWindowsEXE` | `True`/`False` |
| Include PDB | `IncludePDB` | `True`/`False` |
| HTMLViewer uses WebView2 | `UseWebView2` | `True`/`False` |
| Privileges | `WindowsRunAs` | `0`=User `1`=Highest Available `2`=Administrator |
| Use WinUI (Experimental) | `WinUIFramework` | `True`/`False`; binary `WUI3` and XML `WinUIFramework` `1`/`0` |
| Native Control Sizes | `NativeWinUISizes` | `False`, binary `NWUI` and XML `NativeWinUISizes` `0`; the value for on is presumed `True` (`1`) |

`UseGDIPlus` is written but has no known IDE control; its meaning remains unclear.

### iOS target pane

| Inspector label | Key | Encoding |
|-----------------|-----|----------|
| iOS App Name | `iOSName` | string |
| Bundle Identifier | `OSXBundleID` | string |
| UI Compatibility Mode | `iOSUICompatibilityMode` | `True`/`False`; binary `iUIC` and XML `iOSUICompatibilityMode` exist only when `True` |
| Minimum Version → iOS | `iOSMinimumVersion` | blank = default (`15.0` placeholder) |
| Build For | `BuildForAppStore` | `False`=Development `True`=App Store |
| Capabilities (gear tab) | `Capabilities` | JSON; see below |

### Android target pane

| Inspector label | Key | Encoding |
|-----------------|-----|----------|
| Android App Name | `MobileName` | string |
| Bundle Identifier | `OSXBundleID` | string |
| Supports Dark Mode | `DarkMode` | omitted when off |
| Build For Play Store | `BuildForPlayStore` | `True`/`False` |
| Minimum SDK Version | `MinSdkVersion` | integer, ships `29`; see below |
| Target SDK Version | `TargetSdkVersion` | integer, ships `37`; see below |
| Project Dependencies | `ProjectDependencies` | string |
| Manifest Permissions | `ManifestPermissions` | string |
| Manifest Globals | `ManifestGlobals` | string |
| Manifest Metadata | `ManifestMetadata` | string |

The SDK defaults belong to the IDE release: Xojo 2026r2.1 ships `28` and `36`, and Xojo 2026r3 and later ship `29` and `37`. The two values are also lower bounds. When Xojo 2026r4 saves a project that states a lower number, it writes `29` or `37` instead, and it keeps a higher one. Each key is raised on its own.

`MobileThemeColorName=green` and the three `MobileTheme*Color` keys have no control in Build Settings.

### Web

| Inspector label | Key |
|-----------------|-----|
| Debug Port (Shared pane) | `WebDebugPort` |
| Launch Browser (Shared pane) | `WebLaunchBrowser` |
| Application Identifier (Shared pane) | `OSXBundleID` |

---

## Embedded JSON: `Capabilities`

iOS stores capabilities as one unquoted JSON value:

- The default object carries **14 always-present entries**, in this order, each `{"Enabled":false,"<SubKey>":{}}`: `AppGroups` (`Groups`), `ApplePay` (`Merchants`), `AssociatedDomains` (`Domains`), `BackgroundModes` (`Modes`), `iCloud` (`Containers`), `KeyChainSharing` (`Groups`), `Maps` (`MapDirections`), `Passbook` (`Passes`), `URLSchemes` (`urls`), `ShortcutItems` (`shortcuts`), `LocationStrings` (`locationstrings`), `PhotosAccess` (`photosdata`), `CameraAccess` (`cameradata`), `UserAuthenticationAccess` (`userauthorizationtext`).
- Enabling one of those 14 flips `Enabled` **in place**, keeping its sub-object.
- Enabling a capability *outside* the 14 **prepends** a bare `{"Enabled":true}` entry at the front — no sub-object.
- Disabling **removes** a prepended entry entirely.
- An object written by an older IDE can lack the last entries of that list. When the IDE saves the project it keeps the stored text byte for byte and inserts each missing entry, disabled and with an empty sub-object, before the closing brace in the order above. The binary `iOsC` record changes the same way.

**UI labels do not always match JSON keys.** Known mappings include:

- **Push Notifications** → `RemoteNotifications`
- **Wallet** → `Passbook`

`PlistEntries` is an unquoted JSON object whose `root` string contains the complete macOS property-list XML. The JSON quoting is a tagged-text wrapper only: XML and RbBF store the decoded property-list bytes directly. Preserve line breaks, tabs, declaration, doctype, and key order inside the `root` string.

`macOSEntitlements` inside a `SignProjectStep` is an unquoted JSON object stored directly as XML `macOSEntitlements` / RbBF `McTl`. Observed keys include `App Sandbox`, `Hardened Runtime`, `Notarize`, `UserEntitlements`, `App SandboxEntitlements`, and `Hardened RuntimeEntitlements`. Preserve the complete JSON value because the field can survive an IDE binary resave even when another save of the same text project omits it. The structure and semantics of `PrivacyManifest={}` remain incomplete.

---

## Companion files

### Formats

| Extension | Contents |
|-----------|----------|
| `.xojo_code` | `#tag Class` … `#tag EndClass`, nesting `#tag Constant`, `#tag Event`, `#tag Session`. Localized constants use `#Tag Instance, Platform = …` |
| `.xojo_window` | `#tag DesktopWindow` + `Begin DesktopWindow … End` property block, then `#tag WindowCode` |
| `.xojo_menu` | Menu tree, same `Begin`/`End` style |
| `.xojo_resources` | **Binary** ICNS container; 12 bytes when empty (`ICNS\0\0\0\x08\0\0\0\0`) |
| `.xojo_image` | Tagged **text** descriptor for external image representations, app-icon slots, and launch-image slots |
| `.xojo_uistate` | **Binary**, dot-prefixed. IDE window state; changes on every open. **Gitignore it** |

For the cross-file ID representation used by window, toolbar, and layout properties, see [IDs and cross-references](#ids-and-cross-references).

### `Build Automation.xojo_code`

Build *steps* live here, not in `.xojo_project`:

```
#tag BuildAutomation
			Begin BuildStepList Mac OS X
				Begin BuildProjectStep Build
				End
				Begin SignProjectStep Sign
				  DeveloperID=
				  macOSEntitlements={"App Sandbox":"False","Hardened Runtime":"False","Notarize":"False","UserEntitlements":""}
				End
			End
#tag EndBuildAutomation
```

**Every project type carries `Linux`, `Mac OS X` and `Windows` step lists** — including iOS, Android and Web — with the type-specific target appended (`iOS`, `Android`, `Xojo Cloud`). The `SignProjectStep` body varies: Desktop and Console carry `DeveloperID` + `macOSEntitlements`, Web and Android only `DeveloperID`, iOS neither.

---

## Per-type key matrix

101 distinct keys. Counts: Desktop 60, Web 63, iOS 58, Console 49, Android 45.

Console's keys, in a console project as the IDE creates it, are a strict **subset** of Desktop's. Present in Desktop, absent in Console:

```
AppCategory          DarkMode        LinuxNormalizeControlSizes   MenuBar
AppMenuBar           DefaultWindow   MacUICompatibilityMode       PlistEntries
AppSpecificPassword  DesktopWindow   HiDPI
```

A console project can nevertheless carry both `HiDPI=True` and `DarkMode=True`, with `hidp` and `dkmd` in the same record slots as in a Desktop project, and the IDE is observed to keep them when it saves the project. No control that sets them in a console project is known.

**Android is the outlier** — the only type that drops the desktop-target block entirely (`WindowsName`, `MacCarbonMachName`, `LinuxX86Name`, `MacCreator`, `MDI`, `UseGDIPlus`, `WindowsVersions`, `WindowsRunAs`, `MacOSMinimumVersion`, `IsWebProject`, and the four `Win*` metadata fields). iOS keeps all of them despite having no desktop targets in its UI.

### Keys and project records

A settings key normally corresponds to one record of the binary `Proj` block and is present exactly when that record is. Known exceptions:

- `BCXF` (`BuildCarbonExecutableFormat`) has no key; its presence follows the macOS target bit of `BuildFlags`, as described under [BuildFlags](#buildflags).
- In an iOS project the binary and XML forms carry `sPWD` / `AppSpecificPassword`, but the manifest states no `AppSpecificPassword` key.
- In an Android project the binary and XML forms carry `MacV` and `prWA` (XML `MacMinimumVersion` and `WebApp`), which the manifest does not state, and the manifest states `MacBuildArchitecture=1` although the binary has no `macA` record.
- A current IDE writes `DVew` in every project and `TVew` in every iOS and Android project, but the manifest states the matching default-view key, such as `DefaultWindow`, only when the record names an item in the project, and the key's value is that item's name. A record holding `0`, or an ID that names no item, produces no key. This is established for Desktop projects and observed for the other types.
- `AppMenuBar` has no `Proj` record. It is observed to state the name of the menu bar that the application object's `MenuBar` property names, and to be absent when that property is `0` or names no item.
- `Type` is derived from `prTp` and `Web2` (see [Header](#header) and [Web generations](#web-generations)), and `MinIDEVersion` comes from the binary file header rather than from a record.
- `WbLS` and `WbDS` in a `Web2` project are described under [Web generations](#web-generations), the project-wide `fTyp` copies in [xojo-filetypeset.md](xojo-filetypeset.md), and `MUIC` and `iUIC` in the per-target pane tables.

---

## Editing rules

- **Preserve unknown bits and unknown keys.** iOS files legitimately hold `WindowsName`, `MDI` and `LinuxX86Name`.
- **Absence is meaningful** for some keys and meaningless for others; see [Defaults and omission](#defaults-and-omission).
- **Preserve item IDs.** They participate in Navigator and designer cross-references.
- **`.xojo_uistate` should be gitignored**, as should the transient Agentic Mode files listed in [agentic-mode.md](agentic-mode.md#source-control).

---

## Default build settings

| Type | `BuildFlags` | `MacBuildArchitecture` | `WindowsBuildArchitecture` | `LinuxBuildArchitecture` |
|------|--------------|------------------------|----------------------------|--------------------------|
| Desktop | `&h4900` | `4` | `1` | `1` |
| Console | `&h4100` | `4` | `1` | `1` |
| Web | `&h8100` | `4` | `1` | `1` |
| iOS | `&h4100` | `1` | omitted | omitted |
| Android | `&h4100` | `1` | omitted | omitted |

---

## Blind spots

### Unmapped or inaccessible controls

| Control | Known key | Gap |
|---------|-----------|-----|
| Native Control Sizes | `NativeWinUISizes` | value for on unobserved |
| Port / SSL Port (Web) | `WebLivePort`, `WebSecurePort` | value encoding unknown |
| Debug Device (Android) | unknown | key and encoding unknown |
| Entitlements (iOS) | RbBF `Iose`; XML element and text key `IOSEntitlements` presumed | XML and text representation unobserved |
| Key Store Properties (Android) | `KeyStoreFile` presumed | mapping and representation unknown |

The `Iose` record holds bookmark data locating the entitlements file; it is observed between `Usin` and `EnVv` in the project block. An `Iose` record whose bookmark does not resolve is observed to be dropped when the IDE saves the project, and a manifest written by that save states no entitlements key.

The following mappings or value structures are incomplete:

- iOS **Team** (`iOSProvisioningProfile` presumed), **Property List**, **App Store Connect**, and **Privacy** (`PrivacyManifest`);
- macOS **Category** (`AppCategory`) and **App Store Connect** (`AppSpecificPassword`);
- `WebProtocol`, `WebHTMLHeader`, `WebHostingIdentifier`, `WebHostingAppName`, and `WebHostingDomain`;
- `WindowsVersions`, `MacCreator`, `Region`, `AppIcon`, and `IsWebProject`, and the meaning of `DefaultEncoding=&h0`;
- `BuildLanguage` and `DebugLanguage` values beyond Default and English, such as `&h4`, and the exact status of `Release=1` as Alpha;
- unassigned option meanings inside the preserved `macOSEntitlements` JSON dictionaries;
- multiple `ProjectDependencies` coordinates and their delimiter or escaping.

### Keys without a known IDE control

`UseGDIPlus` · `DebugLanguage` · `GenerateGlobalUsingClauses` · `EnvironmentVariables` (iOS) · `MobileThemeColorName` and the three `MobileTheme*Color` keys (Android)

`GenerateGlobalUsingClauses` occurs in iOS projects. A current IDE writes it as `False` (binary `Usin` `0`, XML `GlobalUsingClauses` `0`) whatever value the project held, and adds no `Using` clause. The purpose of the setting is Opaque.

### Open questions

- **`BuildFlags &h0800`** follows the project type when a binary project is opened, but its meaning is unknown. `&h0001` and `&h2000` are likewise unassigned.
- **The item-ID generator** is unknown. Recent IDs often fit `(value << 11) | 0x7FF`, but older IDs do not.
- **The iOS/Android target model** is unclear. Both store the This Computer bit and desktop build-step lists despite not exposing desktop targets.
