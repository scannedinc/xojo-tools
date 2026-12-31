# Xojo binary project (`.xojo_binary_project`)

This document describes the `RbBF` container used by the single-file Xojo Binary Project format and its relationship to the XML and text formats.

All integers are big-endian.

## File header

The observed header is 28 bytes:

| Offset | Size | Meaning |
| ---: | ---: | --- |
| 0 | 4 | ASCII `RbBF` |
| 4 | 4 | format version; observed value `2` |
| 8 | 4 | reserved; observed as zero |
| 12 | 4 | reserved; observed as zero |
| 16 | 4 | header size; observed value `28` |
| 20 | 4 | reserved; observed as zero |
| 24 | 4 | minimum IDE version as `YYYYRRVV` |

Blocks begin at the offset recorded by the header-size field. The file ends immediately after the four bytes `EOF!`.

The minimum-IDE-version field holds the same number as the XML root `MinIDEVersion` attribute and the `.xojo_project` manifest's `MinIDEVersion` line when the IDE writes the same project in more than one format. Observed: when the IDE saves a project that an earlier release last saved, the value it writes can be higher or lower than the stored one, whichever format it saves to, so an older file and its resave can differ; a project that the same release last saved keeps its value when that release saves it in another format. A conversion between formats copies the value unchanged. See [`.xojo_project`](xojo-project.md#header) for the values the IDE writes.

## Blocks

Each block begins with a 32-byte header:

| Offset | Size | Meaning |
| ---: | ---: | --- |
| 0 | 4 | ASCII `Blok` |
| 4 | 4 | block-type four-character code |
| 8 | 4 | opaque project item ID |
| 12 | 4 | reserved |
| 16 | 4 | total block size, including header and padding |
| 20 | 12 | three reserved integers |

Records follow the header. A block ends with `PadnPadn`, a four-byte padding length, and that many ASCII `*` bytes. The padding must end exactly at the boundary declared by the block header, and a reader accepts any declared size that the padding reaches. Observed: a block's declared size is the smallest multiple of 1024 that holds its 32-byte header, its records, `PadnPadn` and the four-byte padding length; where `PadnPadn` and the padding length finish exactly on a 1024-byte boundary, the padding length is zero and no further 1024 bytes are added.

Project-item IDs are opaque. The manifest text format can retain 64-bit ID spellings, while the compared binary and XML blocks expose the low 32-bit pattern. Cross references frequently render that pattern as a signed decimal.

## Records

A record begins with a four-character semantic tag and a four-character value type. The following value types are established:

| Type | Payload |
| --- | --- |
| `Int ` | signed 32-bit integer |
| `Dbl ` | IEEE-754 binary64 |
| `Strn` | unsigned byte length, raw bytes, then spaces to four-byte alignment |
| `Rect` | four signed 32-bit integers |
| `Grup` | nested record group described below |

A `Grup` payload begins with an unsigned length and opaque group ID. The length starts at the group-ID field and ends immediately before the closing record. Nested records follow, then `EndGInt ` and the same group ID. Group IDs do not carry known semantics; how Xojo numbers them is described under [Opaque and target-omitted structures](#opaque-and-target-omitted-structures).

Strings are byte sequences rather than inherently UTF-8 values. Text payloads are normally UTF-8, but the format does not enforce it: a string's `Enco` code is not checked against its bytes. Observed: bytes that are not valid UTF-8, in a string whose `Enco` code says UTF-8, survive loading and saving unchanged, in the binary format and in the text format. When expressed as XML, values that cannot be represented safely as ordinary XML character data, including tab- and line-break-bearing strings, use Xojo's `<Hex bytes="...">...</Hex>` representation.

## Ordering

Record and block order is part of the serialized model. A writer must preserve the input order of blocks, records, and repeated groups unless it is reconstructing fields omitted by the input format and has an established target order. Alphabetically sorting records or appending reconstructed header records after members can produce a binary project that the IDE reports as containing unsupported items.

The `Proj` block is first in established IDE-written projects. When present, the `pUIs` UI-state block is last. Blocks between them retain project-item order. `Cont` references do not imply a universal parent-before-child rule: build-step lists and a small number of nested project items validly refer to a container that appears later. A converter must therefore retain explicit source order rather than globally topologically sorting blocks.

Build-step blocks are not individual manifest rows in Xojo Project format. Their companion records list and step order but does not record where the generated binary blocks were positioned relative to the `BSts` Build Automation container or unrelated project items. Established binaries place the step sequence both immediately before and immediately after `BSts`; a valid IDE resave can also preserve a canonical text import in which `BSts` remains at its manifest position and all generated step blocks occur near the end. Preserve explicit binary/XML order when it exists, but do not infer that one of these text reconstructions is the unique earlier binary order.

Build-step block tags are `BSbu` for Build Project, `BScf` for Copy Files, `BSsc` for an embedded IDE script, `IExs` for an external IDE script, and `BSsn` for Sign Project. `Bsls` is a platform step list and `BSts` is the Build Automation container. Copy Files records follow `Name`, `Cont`, `pasw`, `StpA`, `Arch`, `Targ`, `DstR`, `Dest`, then one `alis` per input. External script records follow `Name`, `Cont`, `pasw`, `StpA`, `Arch`, `Targ`, `alis`. Repeated `alis` records are ordered and must not be collapsed. Embedded IDE script records follow `Name`, `Cont`, `pasw`, `StpA`, `SCtx`, `Arch`, `Targ`. Sign Project records follow `Name`, `Cont`, `DeID`, then an optional `McTl` holding the entitlements JSON; `McTl` occurs only in desktop and console projects. Each Copy Files `alis` holds the input's path in the form that the tagged-text `FolderItem` carries in Base64, without an alias wrapper; see [xojo-code-build-automation.md](xojo-code-build-automation.md#copy-files-steps). Older releases write shorter forms, and a reader must accept them: Copy Files and embedded IDE script steps can lack `Arch` and `Targ`, and a Sign Project step can carry `Name`, `Cont` and `pasw` instead of the records above. The release that added `Arch` to Copy Files steps lies after 2019r1.1 and no later than 2020r2.1, the one that added `Targ` to them after 2021r1.1 and no later than 2022r1.1, and the one that added both to embedded IDE script steps after 2019r1.1 and no later than 2022r2. Observed: a current save supplies each missing `Arch` and `Targ` record in its position with the value `0`, and rewrites an older Sign Project step to the newer form.

`BSts`, `Bsls` and `BSbu` blocks hold exactly `Name`, `Cont` and `pasw`, in that order, with `pasw` empty. `BSts` carries the name of the project's `BuildSteps` item, and its `Cont` is 0 or the folder that holds it. A `Bsls` is named for its platform (see [xojo-code-build-automation.md](xojo-code-build-automation.md#structure)); its `Cont` is the `BSts` ID, or 0 for a list the project holds directly. Each list holds exactly one `BSbu`, named `Build`, whose `Cont` is that list's ID. The lists follow the order `Linux`, `Mac OS X`, `Windows`, then the iOS, Web (`Xojo Cloud`) or Android list. An IDE save is observed to keep these blocks with their IDs, records and relative positions.

Observed: a step block follows its list but need not be adjacent to it, to `BSts` or to the other steps of the list. A current IDE save gives the `Mac OS X` step list a Sign Project step when it has none, and gives no other list one, so an iOS project whose only Sign Project step belongs to its iOS list gains a second one. The supplied `BSsn` block follows every other item block, immediately before `pUIs`, and the relative order of the existing blocks does not change.

Class-like blocks use structural stages. Optional records are omitted without closing the gap between the surrounding stages:

```text
Name, Cont, pasw, bCls, Supr, Intr, flag, bNtr, bApO, Comp
early language members
PDef records
VwBh
Cnst, Strx, Enum, and USng records
platform- or designer-specific records
Rpsc records
CBhv records
Ctrl, Dseg, segB, and segC records
Bind records
WBrk records
toolbar item records
```

`Supr` and `Intr` are optional. `bApO` is present with value `1` on the application object and absent from every other `pObj` block. It follows the superclass rather than the item name: the application object can be renamed, and every marked block inherits from `Application`, `ConsoleApplication`, `DesktopApplication`, `IOSApplication`, `MobileApplication`, `ServiceApplication`, or `WebApplication`. Early language members include event implementations, methods, delegates, external methods, menu handlers, hooks, notes, and properties. Their relative order must be retained. `PDef` precedes `VwBh`; `CBhv` precedes every placed control. A Worker block's settings are ordinary `PDef` records and occupy that stage, so they follow the block's events, methods, and properties and precede its constants. Tagged text states them in the opposite place: the `#tag Worker` region is written before the language members, so a conversion moves them rather than preserving their textual position. Different placed-control group types can be interleaved and retain their source order.

Several nested groups have fixed record order. The orders below are established; a version range attached to a row or to a record is observed:

| Group | Record order |
| --- | --- |
| `PDef` (2018.011 and later) | `name`, `type`, `PrGp`, `visi`, optional `Enco`, `PVal` |
| `PDef` (2013.031 through 2017.03) | `name`, `type`, `visi`, optional `Enco`, `PVal` |
| `PDef` (2011.03 through 2013.01) | `name`, optional `Enco`, `PVal` |
| `VwPr` | `Name`, optional `Vsbl`, optional `PrGp`, optional `PVal`, optional `type`, optional `vbET`, optional `CPif`, optional `Enum` |
| `Meth` and `Dmth` | `name`, `Comp`, optional `Atrb`, `Vsbl`, optional `kCod`, `PtID`, `sorc`, `Enco`, `Alas`, `flag`, `shrd`, `parm`, `rslt` |
| `XMth` | method order followed by `Lib `, `Soft`, `objC` |
| `Prop` | `name`, `Comp`, optional `Atrb`, `Vsbl`, optional `kCod`, `PtID`, `sorc`, `Enco`, `decl`, `flag`, `shrd`, optional `CPrs`, optional `CPrg` |
| `Cnst` | `name`, `Comp`, `Vsbl`, optional `kCod`, `PtID`, `Enco`, `type`, `defn`, `flag`, then zero or more `CIns` groups |
| `CIns` | `pltf`, `lang`, `defn` |
| `Hook` | `name`, `Enco`, `flag`, `SySF`, `parm`, `rslt`, optional `Atrb`, optional `kCod` |
| `HIns` (2018.011 and later) | `name`, `Comp`, optional `Atrb`, `Vsbl`, optional `kCod`, `PtID`, `sorc` |
| `HIns` (2017.03 and earlier) | `name`, `Comp`, `Vsbl`, `sorc` |
| `Note` | `name`, `Comp`, `Vsbl`, `PtID`, `sorc`, `flag` |
| `MnuH` | `name`, `Comp`, `Vsbl`, `PtID`, `sorc` |
| `Strx` (2018.04 and later) | `Enco`, `name`, `flag`, `name`, `Comp`, optional `Atrb`, `Vsbl`, `PtID`, `sorc` |
| `Strx` (2012.021) | `Enco`, `name`, `flag`, optional second `name`, `Comp`, `Vsbl`, `sorc` |
| `sorc` | `Enco`, then one `srcl` per source line (`ntln` in a `Note`); in files from 2011 and 2012 releases an `srbp` can follow any `srcl` |
| `Enum` (2024.04 and later) | `Enco`, `flag`, optional `type`, `binE`, `name`, `Comp`, optional `Atrb`, `Vsbl`, `PtID`, `sorc` |
| `Enum` (2012.021 through 2023.02) | `Enco`, `name`, `flag`, optional `type`, `binE` (2022.011 and later), optional second `name`, `Comp`, `Vsbl`, `PtID` (2018.03 and later), `sorc` |
| ordinary `Ctrl` | `ccls`, `name`, `PDef` records, `HLCn` records, `CBix`, `iLck`, `PtID` |
| report `Ctrl` | `Rpsc`, `ccls`, `PDef` records, `CBix`, `iLck` |
| `HLCn` | `Cni1`, `Ci1a`, `Cni2`, `Ci2a`, `CnLk`, `CnMP`, `CnPr`, `CnRo`, `CnPv`, `HCnm`, `HCla` |
| `Bind` | `BnSr`, `BnDs`, `type`, `desc`, optional `BbSd` |
| `WBrk` | `WBrW`, optional `WBrH`, or `WBrW`, `WBrC`, `PDef` records; see [Web layout breakpoints](#web-layout-breakpoints) |
| `MItm` | `spmu`, `name`, `text`, `indx`, `scut`, optional `MiSK`, `MiMk`, `MiAM`, `Mopt`, `MiAK`, and `Icon`, then `maEn`, `Enco`, `mVis` (2013.04 and later), `flag`, optional `Name`, `Supr`, and child `MItm` groups |
| `ImgS` | `comM`, `deVi`, `itHt`, `orie`, `plFM`, `resZ`, `itWd`, `itHd`, `itwD` |
| `fTyp` | `name`, `MacC`, `type`, `defn`, `flag`, `kUTI`, `Name` (see below), then `cnfT`, `dscR`, `mimT` and `imPo` (all four 2018.02 and later), then `FTRk` and `FTpt` (2021.021 and later), then an optional `Icon`, which can be an empty group |
| `conn` (SQLite) | `name`, `path`, `enky`, optional `Meta`, `tout`, `tyin`, `ldex`, `wahl`; other engines are given in [xojo-database-connection.md](xojo-database-connection.md#fields-by-engine) |
| `ti  ` | `Supr`, `name`, `text`, `tis ` and `tims` (2026.021 and later), `bhlp`, `styl`, `enbl`, `flag`, optional `Icon` |
| `brkG` and `bkGP` | `PtID`, `name`, `unTY`, `unID`, `lnNM` |

A version range in this table is the span of saving versions, spelled as the `Proj` block's `PSIV` record spells them (`2013.031` is 2013r3.1), across which a layout or record is observed. The release that changed a layout lies somewhere between the last version observed with the old form and the first observed with the new one. An external binary item has no `PSIV` of its own and can keep an older layout while the project that uses it is saved by a later version, so a reader determines a group's layout from the records present rather than from a version.

Observed: in files saved by 2021.02 and later, the `PDef` groups inside an ordinary `Ctrl`, `Dseg` or `segC` group are in property-name order, compared byte by byte after converting ASCII letters to upper case, so that case is ignored and an underscore sorts after every letter. A save by such a release writes each placed control's `PDef` groups in this order whatever order it read; files saved by 2021.011 and earlier store them in other orders. The `PDef` groups of a report control are not in name order: each report control class has one fixed sequence, which a save keeps. A reader must accept a placed control's `PDef` groups in any order. A writer producing current output orders the `PDef` groups of each non-report placed control by name; the ordering does not extend to the group's other records, whose order the table gives, or to a block's own `PDef` records.

Older writers omit records that the table lists without qualification, and a reader must accept each omission. Each change falls between the two saving versions named:

| Record | Latest version observed without it | Earliest version observed with it |
| --- | --- | --- |
| `PtID` in `Prop`, `Cnst` and ordinary `Ctrl` | 2017.03 | 2018.011 |
| `PtID` in `Meth` | 2017.03 | 2018.02 |
| `PtID` in `Dmth` | 2012.021 | 2018.02 |
| `iLck` in report `Ctrl` | 2012.021 | 2019.01 |
| `PtID` and `objC` in `XMth` | 2014.011 | 2022.02 |

More generally, no `Meth`, `Dmth`, `XMth`, `Prop`, `Cnst`, `HIns`, `Note`, `MnuH`, `Enum`, `Strx`, `segC` or ordinary `Ctrl` group saved through 2017.03 has a `PtID` record, and every such group saved from 2018.011 on has one; the table gives the narrowest bracket for each tag. For `Meth`, `Dmth`, `Prop`, `Cnst`, `HIns`, `Note`, `MnuH` and ordinary `Ctrl`, the older layout is the one above with `PtID` removed. An older `XMth` can end at `Soft` without `objC`, and an older report `Ctrl` can end at `CBix` without `iLck`. `Hook` and report `Ctrl` groups carry no `PtID` in any version. The release that introduced `PtID` and `objC` in `XMth` lies between 2014.011 and 2022.02 and is not established.

Files saved before `PtID` was introduced store the name of a `Cnst`, `Enum` or `Strx` group either once or twice. A repeated name follows `Enco` in a `Cnst` and immediately precedes `Comp` in an `Enum` or `Strx`, and it always equals the first. A file uses one form for all such groups, and which form a given saving version writes is not established, so a reader accepts either form in any older file. Saves that write `PtID` store a `Cnst` name once and a `Strx` name twice. The version at which the `Strx` layout changed lies between 2012.021 and 2018.04 and is not established.

The older `Enum` layout remained in use after `PtID` was introduced, and a group in that layout that carries `PtID` normally repeats the enumeration name as described above; a reader must also accept one that stores the name only once, before `flag`. `binE` is present in every group saved from 2022.011 on, in both layouts, and absent from every group saved earlier.

Observed: files written by 2011r4.1 through 2012r2.1 can also record a breakpoint inside the source itself: an `srbp` `Int ` record placed immediately after the `srcl` line it marks, holding that line's zero-based index among the group's `srcl` records. The index counts from zero, unlike the one-based `lnNM` of a `brkG` group. An `srbp` record is not a source line and must not be counted or emitted as one. Current writers record breakpoints only as `brkG` groups in the `pUIs` block and are observed not to convert `srbp` records, so those breakpoints are not carried forward.

A lossless rewrite does not add `PtID`, or any other record an older layout lacks, to an older group, and a conversion retains whichever layout the input expresses. A writer producing the current layout supplies the missing records: a `PtID` for each `Meth`, `Dmth`, `XMth`, `Prop`, `Cnst`, `HIns`, `Note`, `MnuH`, `Enum`, `Strx`, `segC` or ordinary `Ctrl` group that lacks one, chosen as described under [Opaque and target-omitted structures](#opaque-and-target-omitted-structures); `objC`, which is observed to be `1` when the external method's declaration names a `Selector` and `0` otherwise; and the `type`, `PrGp`, `visi`, `mVis` and `iLck` records the current layout requires.

A menu item's `Name` record, when present, repeats its `name`; XML states it as `ObjName`. The record is optional, and what leads Xojo to write it is not established. In the earliest `fTyp` layout, which ends after `kUTI` apart from `Name` and `Icon`, `Name` is present in a definition inside a `pFTy` block and can be absent from the project-wide copy inside `Proj`; later layouts carry it in both places. Observed: a current save completes older menu items and file types. It writes `spmu` `0` on every menu item, and `mVis` `1` between `Enco` and `flag` on every item that lacks it. It supplies the missing file-type records in table order, with `cnfT`, `dscR` and `mimT` empty, `imPo` `1`, `FTRk` `9` and `FTpt` `public.data`, and gives a `Proj` copy that lacks `Name` the `Name` of the `pFTy` file type with the same `name`. A menu item in an older file can have an empty `name`, either as an empty item with `spmu` `2` or as a separator whose `text` is `-`; a current save names each such item `UntitledMenu` followed by a number. Observed: the numbers continue from the highest one that an `UntitledMenu` name in the same menu already carries, and are given from the last unnamed item in file order to the first.

IDE-written XML retains binary block order and the order of binary-representable child records. Xojo Project companions can normalize repeated collections, such as alphabetizing language members or designer properties. A conversion from text cannot infer a previous binary ordering that the text serialization discarded; it must retain the order expressed by the text and reconstruct only the surrounding structural stages.

## File references

An item that refers to a file outside the project stores the reference in up to four records: `path`, the absolute path on the host that last saved the project; `ppth`, the path relative to the folder holding the project file, with backslash separators; and `alis` (file alias) and `svin` (save information), which hold opaque data identifying the file. Their position depends on the container:

| Container | Record order |
| --- | --- |
| `pExt`, `Plst`, `pTxt`, `pSnd`, `pMed`, `pScp` | `Name`, `Cont`, `pasw`, then `path`, `ppth`, optional `alis`, `svin`; further records can follow, such as a closing `VwBh` group in `pExt` |
| `pPic` | `Name`, `Cont`, `pasw`, then `path`, `ppth`, optional `alis`, `svin`, `text`, `tran`, optional `mask` |
| `ImgR` group in `Img ` and `Aicn` blocks | `svin`, `path`, `ppth`, then `ImgS`; a slot with no file holds `ImgS` alone |

A reader locates these records by tag rather than by position and accepts a block without `svin`; a binary rewrite keeps the order it read. A `pPic` block whose picture has a mask carries an `Int ` record `mask` holding the mask picture's block ID, the low 32 bits of its manifest ID; it is absent when the picture has no mask. No XML element for `mask` is established.

Observed: `path` holds the saving host's native absolute path. On macOS it is the classic colon-separated form (`Volume:Folder:File`) in releases through 2019r1.1 and a POSIX path from 2021r1; on Linux it is a POSIX path; on Windows it is a Windows path, such as a network path in Universal Naming Convention form (`\\server\share\folder\file`). Image-set `ImgR` entries hold POSIX paths on macOS and Linux. A reader must accept every form and treat `path` as a host-native string rather than a portable locator.

An item block's `alis` and `svin`, the `svin` of an `ImgR` entry, and a text or XML `SaveInfo` each begin with a 12-byte wrapper: the bytes `00 F1 D1 73`, a four-byte kind, and a four-byte payload length. The kind identifies the payload, as observed:

| Kind | Length | Payload |
| --- | --- | --- |
| `02 00 07 00` | little-endian | a macOS bookmark of that length, which begins `book` and repeats the length, followed by two zero bytes |
| `01 02 01 00` | big-endian | a classic Mac OS alias record followed by six zero bytes, from a macOS save; or the absolute path as text followed by a 20-byte trailer, from a Linux or Windows save |

Other kinds, such as `01 00 02 00`, also occur. The kind does not follow the tag: `alis` can hold a bookmark and `svin` an alias record or a path, and both can occur in one block. On macOS, releases through 2019r1.1 write kind `01` into `svin` and releases from 2020r2 write kind `02`; 2022r2 saves made on Linux or Windows write kind `01`. The payloads and trailers remain opaque; the wrapper only tells a reader which form a blob holds. The `alis` of a Copy Files step has no wrapper; see [xojo-code-build-automation.md](xojo-code-build-automation.md#copy-files-steps).

When the IDE saves a project it writes, for each file it resolves, a new `path` giving the file's absolute location on the saving host and a new `svin`, and writes `ppth` as the path from the folder of the saved project file to that file. Observed: all three are recomputed at every save, so a project file saved into another folder while its files stay in place gains a new `ppth` and keeps its `path` and `svin`, and a project copied to another folder together with its files keeps its `ppth` and gains a new `path` and `svin`. Releases from 2019r1.1 carry an existing `alis` forward byte for byte and do not create one, so an `alis` reflects an earlier save and its kind need not match the adjacent `svin`. When the stored `ppth` does not resolve, the IDE can still find the file under the folder holding the project by the final components of the stored path, at the least by its file name alone; it then records the new relative path, a new absolute `path` and a new `svin`, and drops `alis`. How far this search reaches, and whether `path` or the bookmark is tried first, is not established. A reader that cannot resolve `ppth` treats the stored value as stale rather than as the file's location, and may look for the file the same way. A writer preserves `alis` as stored rather than folding it into `svin`.

An iOS project can carry an `Iose` `Strn` record in the project block, after `Usin` and before `EnVv`, that references the entitlements file selected for the iOS build. It is absent when no entitlements file is selected, and an IDE save has been observed to drop a record whose bookmark no longer resolves to a file. Its payload is a kind `02` save-info blob as described above; the bookmark data is opaque. A lossless binary rewrite preserves the record unchanged; it cannot be rebuilt from a path.

## Project block

### Record order

The records of an IDE-written `Proj` block follow one precedence shared by every project type: of any two records, the same one comes first in every file that holds both. Each record therefore has a fixed slot, and a writer places a record in its slot. A slot is not necessarily after the slots of records introduced earlier: `IDEv` directly follows `PSIV`, and `IPDB`, `WUI3`, `NWUI` and `WebV` precede the older `WinV` and `runA`. A reader locates project records by tag rather than by position.

`PSIV` is the first record. When present, `IDEv` is an `Int ` record that immediately follows it and holds the release that created the project, the field the manifest states as `OrigIDEVersion` (see [`.xojo_project`](xojo-project.md#header)). Observed: a binary last written by an IDE older than 2019r2 has no `IDEv` record, one written by 2019r2 may lack it, and one written by 2019r3 or later carries it. A value of `0` records no creating release.

A current writer emits a fixed sequence for each project type. Every sequence begins:

```text
PSIV IDEv Ver1 Ver2 Ver3 Rels NnRl Regn SVer LVer IVer aivi DVew prTp DLan CLan DEnc Bflg UsBF prWA
```

The remainder depends on the project type. Bracketed records are conditional (see [Conditional records](#conditional-records)), and `fTyp…` stands for zero or more consecutive project-wide file-type copies.

Desktop, whether the application object is based on `Application` or `DesktopApplication`:

```text
Icon MacC BCMO BunI MDIc BWin BMDI WcmN WpNm WiNm WiFd GDIp [hidp] [dkmd] [MUIC] BL86 [BCXF] [fTyp…] DgCL [linA] macA [winA] oPtL [lncs] cRDW IPDB WUI3 NWUI WebV WinV runA MacV plis MASc sPWD
```

Console and service:

```text
Icon MacC BCMO BunI MDIc BWin BMDI WcmN WpNm WiNm WiFd GDIp [hidp] [dkmd] BL86 [BCXF] [fTyp…] DgCL [linA] macA [winA] oPtL cRDW IPDB WUI3 NWUI WebV WinV runA MacV
```

Web 2.0:

```text
Web2 Icon MacC BCMO BunI MDIc BWin BMDI WcmN WpNm WiNm WiFd GDIp [hidp] [dkmd] BL86 [BCXF] [fTyp…] DgCL Wprt WptS Wpcl Wdpt WbLB WbLS WHTM WbDS WbHI WbAn WbHd [linA] macA [winA] oPtL cRDW IPDB WUI3 NWUI WebV WinV runA MacV
```

iOS:

```text
TVew Icon MacC BCMO BunI MDIc BWin BMDI WcmN WpNm WiNm WiFd GDIp [iUIC] BL86 DgCL isBn ioPP Usin EnVv iOsC bFAS iopm macA oPtL WinV runA MacV plis sPWD IOSV
```

Android:

```text
TVew Icon BunI [dkmd] DgCL BMob MoTC MoTP MoTA MoTS AdMS AdTS MoMP MoPD MoMG MoMM MBPS MKSF oPtL MacV
```

A current writer emits no record outside its project type's sequence, except that an iOS project block can also carry `Iose` between `Usin` and `EnVv`; see [File references](#file-references). The service sequence, which matches Console's, and the slots of `MUIC` and `iUIC` are observed. No current sequence exists for Web 1.0 projects: a current writer is observed to write a Web 1.0 project it has opened as a Web 2.0 project. Project blocks written by earlier releases are observed to follow the same precedence. They lack the records introduced later, and releases from 2011r3 through 2014r1.1 also write the retired records described in [Retired records](#retired-records).

### Conditional records

Some project records are present only under a condition. Where the record stores a setting, its absence denotes the off or zero value, which is not necessarily the setting's value in a new project: a newly created Desktop project is observed to carry `hidp`, `dkmd`, `lncs`, `linA` and `winA`.

- `hidp`, `dkmd` and `lncs` are present, with value `1`, only when Hi-DPI support, Dark Mode support or Linux control-size normalization is on. The manifest omits `HiDPI`, `DarkMode` and `LinuxNormalizeControlSizes` in exactly the projects that lack the record.
- `linA` and `winA` are absent at architecture `0` (x86 32-bit) and otherwise hold the architecture code, matching the manifest's omission of `LinuxBuildArchitecture` and `WindowsBuildArchitecture` at `0` (see [Zero is written by omission](xojo-project.md#zero-is-written-by-omission)).
- `BCXF` (`BuildCarbonExecutableFormat`) is present, with value `1`, exactly when `BuildFlags` has the macOS target bit `&h1000`, and a writer emits it under that rule only. XML carries it as `BuildCarbonExecutableFormat` under the same rule. It has no manifest key, so a writer producing a binary or XML project from text derives it from `BuildFlags`. A file saved by an older IDE is observed to have the bit without the record in some cases; a reader accepts such a file, and the IDE adds the record when it saves the project.
- `MUIC` and `iUIC` are present only when the UI compatibility mode is on, although a manifest written by a current IDE states `MacUICompatibilityMode` in every Desktop project and `iOSUICompatibilityMode` in every iOS project (see [xojo-project.md](xojo-project.md#macos--windows--linux-desktop-console-web)).
- The project-wide `fTyp` copies are present only for a file type set named `FileTypes` (see [xojo-filetypeset.md](xojo-filetypeset.md)).

No writer emits one of these records with value `0`. When the IDE saves a project, `hidp`, `dkmd`, `lncs`, `linA`, `winA`, `MUIC` and `iUIC` are observed to stay present in exactly the projects that held them, with unchanged values, and to be written in their slots of the record order rather than at their positions in the input.

`macA` is not conditional in a current file: a current writer emits it, with a nonzero value, in every project type except Android. An Android binary has no `macA` record even though the Android manifest states `MacBuildArchitecture=1`. A project block written by an older IDE can lack `macA`; the IDE is observed to write `1` when it saves such a project.

### Retired records

Observed: project blocks written by releases from 2011r3 through 2014r1.1 carry all nine of the retired records below, in four fixed places. `ACnm`, `AChp` and `ACsv` (`Strn`) immediately follow `PSIV`. `BCar` (`Strn`) lies between `MacC` and `BCMO`. `BSiz` (`Int `), `BMSz` (`Int `), `BSzS` (`Strn`) and `BMSS` (`Strn`) lie in that order between `BunI` and `MDIc`. `Wbsr` (`Int `) lies between `Wdpt` and `WbLS`. `BSzS` and `BMSS` hold decimal kilobyte counts, and `BSiz` and `BMSz` hold the same quantities in bytes: each integer is its string's value multiplied by 1024, and an empty string pairs with `0`. `ACnm` and `AChp` are observed empty, `ACsv` empty or a `host:port` address, and `Wbsr` `0`. Files written by 2015r1 and later contain none of the nine. A lossless binary rewrite preserves them; a writer producing a current-generation project omits them.

The same writers put the web-settings records in desktop and console projects as well, as one run in this order: `Wprt`, `WptS`, `Wpcl`, `Wdpt`, `Wbsr`, `WbLS`, `WHTM`, `WbDS`, `WbHI`, `WbAn`. `WptS` is present from 2013r1, and `WbHI` and `WbAn` from 2014r1.1. Writers from 2015r1 on write `Wprt`, `WptS`, `Wpcl`, `Wdpt`, `WbLS`, `WHTM`, `WbDS`, `WbHI` and `WbAn` only in web projects, and never write `Wbsr`. A reader must not infer a web project from these records in a file written before 2015r1; `prTp` states the project type.

## Opaque and target-omitted structures

Some structures are framed well enough to preserve without having an assigned meaning:

- The three reserved header integers and four reserved block-header integers are zero in the observed files. They have no XML or text field. A binary rewrite preserves them; a newly constructed binary writes zero. Their purpose cannot be inferred without a file in which one changes.
- Group IDs are unique within a file. XML omits them, and in the text format only the UI-state companion file carries them. Observed: a file written in one save numbers its groups as one unbroken ascending run in file order from an arbitrary starting value, each group before the groups it contains, and the `pUIs` groups continue from the last group before them; the groups of a `.xojo_uistate` companion file are likewise consecutive. A project item can instead carry group IDs numbered in another file, so IDs can contain gaps and need not increase in file order. A Save As assigns fresh IDs, in the binary format and in the text format's companion file alike, so IDs are not stable from one save to the next; whether a plain Save renumbers them is not established. A reader must rely only on uniqueness. A binary rewrite preserves them; cross-format construction assigns new unique IDs, and numbering them consecutively in file order matches what the IDE writes. No semantic or cross-reference relationship has been established.
- In a member group or a placed-control group, `PtID` identifies that member or control; XML states it as `PartID`, and tagged text does not carry it. The `PtID` of a `brkG` breakpoint group in the UI-state block is a different field: it holds the block ID of the project item that contains the breakpoint. Observed: when Xojo opens a project and saves it, a member it keeps under its stored name keeps its stored `PtID`, and so does each control placed on a desktop window or container. A control placed on a web page, web dialog, web container, mobile screen or mobile container instead receives a new `PtID` each time the project is opened and keeps it while the project stays open. A member the IDE renames on loading, such as an event implementation given its current name, also receives a new `PtID`. A member or control group that lacks `PtID` receives one when Xojo saves it in the current layout, and saves made after separate openings supply different values. Two IDE saves of one project can therefore differ in these values alone, and a comparison of such saves must not treat that difference as a change to the project. Every member or control `PtID` in an IDE-written file is observed to be positive, to have its low eleven bits set (`value & 0x7FF` equals `0x7FF`) and to differ from every block ID; a breakpoint group's `PtID` need not follow this pattern. A file can contain two members or controls with the same `PtID`, including groups with different names in different items, and Xojo keeps such duplicates when it saves the project; the values it supplies have not been observed to repeat another. A reader must not require `PtID` values to be unique within a file or stable across saves. A binary rewrite preserves every stored `PtID`. A writer that must supply one, as when building a binary project from text, chooses a positive value of this form that no other member, control or block in the project uses.
- Block allocation size, `PadnPadn`, and `*` padding are binary-container allocation details. XML and text omit them. A binary rewrite preserves the allocation when possible; cross-format construction recalculates it; choosing the smallest size, as described under [Blocks](#blocks), reproduces the allocation the IDE writes.
- Project-item blocks contain a `pasw` string record. It is empty in the observed projects and absent from XML and text. Cross-format construction restores an empty record in its established block position. A nonempty value would need separate study and must not be assumed equivalent to empty. The current form of the Sign Project step is an exception and carries no `pasw`.
- An empty `pItm` block is transient editor state that current writers produce. It has no records and zero reserved header fields, no XML block and no text manifest row, and it immediately precedes the `pUIs` block, which is last. Its block ID is the `Edpt` of one `SwSt` editor tab, the last `SEdr` in the `SEds` list, whose records are `SEId`, `SELn`, `SEPt`, `Edpt`, `SEPt`; both `SEPt` values are empty and `SELn` holds one of the project's built-application names (`BCMO`, `BWin`, `BL86` or `isBn`), so the block anchors a tab showing that build target's settings. Observed: when a current IDE resaves such a project it omits the block and writes that tab with an empty `SELn` and no `Edpt`, or, where a project item has the product's name, points the tab at that item. Only the empty form may be omitted. A writer that omits it should also remove that tab's `Edpt` and empty its `SELn`, and a reader must tolerate an `Edpt` that names no block, which also occurs in IDE-written UI state. A nonempty `pItm` or any other unknown block must be preserved or treated as an unmapped structure.
- Numeric bit fields such as `Bflg`, `flag`, file-type flags, and platform/architecture selectors can be framed and carried through other formats even when every bit meaning is not assigned. Preserve the raw integer instead of rejecting or normalizing it.

These cases differ from an unknown RbBF primitive value type. A known `Int `, `Strn`, `Dbl `, `Rect`, or `Grup` value with an unknown semantic tag can still be bounded and preserved in binary. An unknown primitive type may have an unknown payload length, so parsing cannot safely resume after it.

## Semantic mappings

Block and record four-character codes correspond to semantic XML names. The complete established correspondence is listed in [xojo-binary-xml-mapping.md](xojo-binary-xml-mapping.md). Unknown codes must be preserved by a lossless editor or rejected; silently discarding them changes the project model.

Placed-control event behavior is indirect. A class-like block stores its `CBhv` groups before its `Ctrl`, `Dseg`, `segB`, or `segC` groups, and each control's integer `CBix` selects one zero-based `CBhv` entry. The selected behavior's `Supr` class must match the control's `ccls` class. Several controls can share one behavior, notably generic controls without implemented events and members of a control set; an event-bearing behavior can therefore also have more than one referring control. Pairing controls and behaviors by list position instead of following `CBix` can attach event handlers to unrelated classes and produces a binary project that the IDE reports as containing unsupported items.

One important non-bijective case is a binary `PDef` group. A property definition in the current layout has this order:

```text
name  Strn  property name
type  Strn  Inspector/value type
PrGp  Strn  Inspector group
visi  Int   visibility flag
Enco  Int   text-encoding code, when type is String
PVal  varies property value
```

XML collapses the group to:

```xml
<PropertyVal Name="property-name">value</PropertyVal>
```

Earlier saves use shorter layouts, given with their version ranges in the table under [Ordering](#ordering): a `PDef` saved from 2013.031 through 2017.03 has no `PrGp` record, and one saved through 2013.01 has none of `type`, `PrGp` and `visi`. The records are absent, not stored empty; an empty `PrGp` occurs only in the current layout. Every `PDef` in one file uses the same layout, whether it is class-level or belongs to a placed control or a report. A reader accepts all three layouts, and a lossless rewrite keeps the layout it read. Xojo reads the older layouts and writes the current one when it saves the project, adding the records the older group lacks.

The exact omitted values cannot always be recovered from XML or text, and in the current layout `name` plus `PVal` is not a complete property definition. A binary writer producing that layout must reconstruct `type`, `PrGp`, and `visi`, and must add `Enco` exactly when the type is `String`. Useful evidence includes the owning class's `VwBh`/`VwPr` schema, the control class, known framework-property schemas, the Inspector schema a plugin supplies for a class it provides, and the value's primitive type. The `VwBh` schema is evidence rather than an authority: a `PDef` and the owning class's `VwBh` entry for the same property can disagree, and `Index` is a known case, carrying `PrGp` `Obsolete` in its `PDef` where the `VwBh` entry states the group `ID`. `LiveResize` is another: a window saved in the earliest layout can declare it `Boolean` in group `Appearance` in its `VwBh` entry, while the definition Xojo completes for it declares `String` in group `Obsolete`, and a window saved by a current release carries no `LiveResize` entry in its `VwBh`. If the required shape cannot be reconstructed safely, the writer should refuse to emit a binary project rather than serialize the incomplete group. Similar requirements apply to language items, controls, constants, hooks, menus, and toolbars: their RbBF groups contain mandatory metadata that their XML or text spellings may omit.

In a `PDef` that states `type`, the `PVal` primitive follows the type, compared without regard to case. `Integer` and `Color` values are `Int `. In the current layout a `Double` value is a `Dbl `; the layout without `PrGp` has been observed storing a `Double` both as a `Dbl ` and as lexical `Strn` text, so a reader of that layout accepts either. Every other type is a `Strn` holding the value's text spelling: `Boolean`, `Single`, `String`, `Text`, `Picture`, `MenuBar`, `DesktopMenuBar`, `ColorGroup`, `FontUnits`, `Enum`, enumeration types stored under their own names, and custom types. A `Single` is therefore lexical and never a `Dbl `, and it can be empty. A `Boolean` is normally `True` or `False`; an empty `Boolean` also occurs and denotes `False`, and the spelling `0` has been observed. A current save is observed to write `False` in place of an empty value stored with the type `Boolean`, while a definition it completes as `Boolean` from the earliest layout can keep its empty value. A value that names a constant instead of stating a number, such as `#kPort` for an `Integer` property, has been observed stored as a `Strn`. A writer reconstructing a `PDef` chooses the primitive from the type on this basis.

`Enco` holds a text-encoding code in the numbering used by the platform's `CFStringEncoding` constants and by `TextEncoding.Code`: `134217984` (`&h08000100`) is UTF-8 and `1536` (`&h0600`) is US-ASCII. A third value, `131072` (`&h00020000`), occurs on string property values and is Opaque. The `Cnst`, `MItm`, `Meth`, `Dmth`, `Prop`, `Hook`, `Strx`, `XMth`, `sorc`, `CPrs` and `CPrg` groups and the enumeration-declaration `Enum` group always carry `134217984`, including when the text they describe is empty. The `Enum` group inside a `VwPr` entry, which holds only `defn`, carries no `Enco`.

A `PDef` that states `type` carries `Enco` exactly when that type is `String`, compared without regard to case, whether the value is empty or not. It is absent for every other type, including types whose `PVal` is a `Strn`, such as `Boolean`, `Single`, `Text`, `Picture`, `ColorGroup`, `FontUnits`, `MenuBar` and enumeration types, and including an `Integer` or `Double` whose value is stored as a `Strn`. This holds even when a compact XML or text value was first parsed as lexical text before schema completion. Every `PDef` value that carries `Enco` follows three rules:

- An empty value carries `1536`.
- A value containing any byte above `0x7F` carries `134217984`.
- Any other nonempty value normally carries `134217984`, but `1536` and `131072` also occur on pure-ASCII values, and a reader must accept them.

Pure-ASCII text is valid in both encodings, so neither code is wrong for it, and the code cannot be derived from the bytes alone. A writer creating a `String` definition emits `1536` for an empty value and `134217984` otherwise. Observed: the IDE keeps a stored code on load and save while the property's type remains `String` and its value is unchanged; a value it rewrites takes the code these rules give it, and when it retypes a property on load, it adds or drops `Enco` to match the new type. In the earliest layout, which records no type, `Enco` occurs only on `Strn` values but does not identify a string property; whether such a definition carries it is Opaque, so a binary rewrite preserves the stored presence and value. This field must not be populated mechanically merely because `PVal` has the `Strn` primitive type.

Placed-control definitions in the earliest `PDef` layout, which has no `type`, `PrGp` or `visi` record, have been observed in two storage forms, chosen per window (`pVew` block). In the typed form, `Index`, `TabIndex`, colors and a visual control's geometry and `TabPanelIndex` are `Int `; some other controls, such as timers, threads, sockets and toolbars, can store `TabPanelIndex` as a `Strn` with `Enco`. Booleans and many enumeration and size settings, such as `Scope`, `TextSize` and `TextUnit`, are `Strn` without `Enco`, while other enumerations, such as `TextAlign`, are `Int `; Boolean false is often an empty `Strn`; and `Enco` normally accompanies text values only. In the lexical form every `PVal` is a `Strn`: integers and colors are decimal text, Booleans are `True` or `False` with false sometimes empty, and every definition carries `Enco`, following the three rules above. The exceptions are `TabStop`, which can be an unencoded `Strn` `True`, and `TabIndex`, which can remain an unencoded `Int `. In both forms a value with a fractional part is `Strn` text, and this layout contains no `Dbl ` value. A window's own standard definitions have the same shape whichever form its controls take, one project can contain windows of both forms, and report (`pRpt`) controls are not governed by this rule. The form tracks the saved editor state in `pUIs`: a window whose layout editor was open when the project was saved uses the typed form, and a window without an open layout editor usually, but not always, uses the lexical form. An open layout editor is an `OTab` in the `WnSt` group whose `Cont` holds the window's block ID, stored as a signed 32-bit value, and which has no `AltE`. A reader of this layout must take each value's meaning from the property rather than from the stored primitive and must accept a lexical integer or color wherever an `Int ` would otherwise appear; a binary rewrite preserves each definition's primitive and `Enco` as found. Xojo writes the current layout when it saves the project, with each primitive following the declared type.

**Completing a definition that lacks its type.** Observed: a current writer completes an untyped definition from the Inspector schema of the class that owns the property, so the completed `type`, `PrGp` and `visi`, and whether `Enco` is present, depend only on that class and the property name. For a window or the application object, that is the framework superclass's current schema, not the `VwBh` stored with the item, whose `VwPr` for the same property can name another type or group or be absent. For a control whose class the project defines, the class's own `VwBh` entry for the property supplies `PrGp` and `visi`, `visi` being `1` where the entry has `Vsbl` `1` and `0` where it has none; the type is the entry's, except that a property the superclass defines takes the superclass's current type, and one the project class declares itself can keep its declared type where the entry states another. The writer saves the class's `VwBh` with the superclass's current types and drops from it any entry for a property the superclass no longer defines. When the superclass is provided by a plugin, the project stores no schema for it, so the class's `VwBh` is the only stored schema for the properties it contributes. A control whose class is provided by a plugin is completed from that class's schema when the plugin is available to the writing IDE, as a framework control is completed from the framework's. A property that the resolved schema does not define, including one whose `VwBh` entry was dropped, and every property of a control whose class cannot be resolved, is completed as `String` with an empty `PrGp`, `visi` `1` and an `Enco` record. An untyped `Scope` on a placed control in the earliest layout is completed in this form whatever its class, and so are the `TabPanelIndex` and `InitialParent` of a non-visual control, such as a timer, a thread or a socket. In every case `PVal` is rewritten in the primitive of the completed type, so a lexical number completed as `Integer` becomes an `Int `, a stored `Int ` completed as `String` becomes its lexical `Strn`, and an IDE-written file does not pair a `String` declaration with an `Int ` value. `visi` comes from the schema property by property and can be `0` on a `String` definition with an empty group. The completed metadata therefore depends on the classes the writing IDE can resolve: without the plugin that provides a control's class, every untyped definition of that control is completed as `String` with an empty group.

Observed: a definition that already states a type keeps it unless the schema declares the property with a different type other than `String`; then `type`, the `PVal` primitive and the presence of `Enco` follow the schema, as when an application's `MenuBar` declared `String` becomes `Integer`. A declared type is never replaced by `String`: a window's `LiveResize` declared `Boolean` stays `Boolean`, although an untyped `LiveResize` is completed as `String`. A typed definition without a `PrGp` record keeps its type and receives the group its class declares for the property, or an empty group where the class cannot be resolved or does not declare the property; a `Scope` stored this way receives an empty group unless its view is written from a live layout, as described below. The `PrGp` of a typed definition that has one can also be updated to the schema's group.

`VwPr` uses a different storage rule from `PDef`. Its `type` record describes the Inspector property, but its optional default `PVal` is a lexical `Strn` even when `type` is `Integer`, `Double`, or `Single`. Converting the default to an `Int ` or `Dbl ` primitive based on `type` does not match IDE-written binary output.

A `VwPr` group is always a direct child of `VwBh`, and it stores a field only when the field has a value. `Name` is always present. `Vsbl` is stored with the value `1` for a visible entry and is absent for a hidden one. `PrGp`, `PVal`, `type`, `vbET` and `CPif` are absent rather than stored as empty strings, so an absent `vbET` means that no editor type is stored for the entry and an empty Inspector group is an absent `PrGp`. `Enum` is a group of `defn` strings, one per list row in list order; it is absent rather than empty when the entry has no list, and it occurs only with `vbET`. A writer must not emit an empty string, a zero `Vsbl` or an empty `Enum` group. The default `PVal` precedes `type`, the reverse of the `PDef` order. Outside report items, `type` is present on every entry saved from 2013.031 on. A report item's standard entries (`Index`, `Left`, `Top`, `Name`, `Super`) carry it in one of the two report forms and omit it in the other; see [xojo-report.md](xojo-report.md#inspector-entries).

`CPif` is the binary form of the legacy `InheritedFrom` field: a `Strn` naming the ancestor class that declares the property, never the owning item itself. In releases through 2013.01, a `VwPr` for a property an ancestor declares normally ends with `CPif`, as the last scalar record, followed only by an optional `Enum` group. A group for a property the owning class declares itself carries no `CPif` and carries `type`; a local property sharing its name with an inherited one, such as `Name`, `Index`, `Left` or `Top`, has been observed keeping `CPif` naming the ancestor that declares the inherited property. Saves from 2013.031 on do not write `CPif`, the same interval in which `PDef` gains its `type` record. The complement rules given for the legacy text generation in [xojo-code-generations.md](xojo-code-generations.md#inspector-behavior-viewbehavior) apply unchanged. A reader must not require `CPif`. A lossless rewrite preserves it; a writer producing the current layout drops it and supplies `type` from the property declaration, except on the standard entries of a report item in the form that omits it.

**Views written from a live layout.** Observed: a project's UI state selects one editor, the `SEdr` group whose `SEId` equals the enclosing `SEds` group's `StST`. When the project is loaded, the view whose block ID that group's `Edpt` holds is opened into a live layout, whether the selected editor shows the layout or one of the view's code editors. In an iOS project, the screen that an iOS layout's `Content` property names is opened this way as well. `Edpt` is compared with block IDs as a raw 32-bit pattern, so a block ID with the high bit set matches an `Edpt` that a signed reading shows as negative; see [xojo-uistate.md](xojo-uistate.md#project-item-and-editor-references). A selected editor that has no `Edpt`, or whose `Edpt` names no block, opens no view this way, and a legacy `WnSt` UI state selects no editor. When the project is then written as binary, the placed controls of each view opened this way are rebuilt from their classes' current definitions. Each control carries the properties its class currently defines, with that class's type and visibility and, on a desktop window or container, that class's Inspector group; a control on a web page can keep the Inspector group stored with each definition. `Scope` is declared `Enum` in group `ID` whatever the file stated, and a control that stored no `Scope` gains one. A declared property that the file lacked is added with a value of its declared type, such as `0` for an `Integer` or, depending on the property, `True` or `False` for a `Boolean`, and whether that value is the class's default cannot be told from the file. Definitions the class no longer has, such as `DataField` on a text field, `BalloonHelp` or `MenuValue`, are dropped. `InitialParent`, and `TabPanelIndex` on a control without a position such as a timer or a thread, are instead carried as stored whether or not the class declares them: each is kept exactly when it was stored and is never added, with its stored type, visibility and Inspector group, and one stored without a group record takes the class's group, or an empty group when the class does not declare the property. A control whose class is provided by a plugin is rebuilt in the same way when the plugin is available to the writing IDE. A control whose class the writing IDE cannot resolve, such as one provided by a plugin that is not available, is reduced to a placeholder; see [xojo-window.md](xojo-window.md#controls-whose-class-cannot-be-resolved).

Observed: every other view is written from its stored records, with only the changes applied to every view. Renamed properties take their current names, as when `HelpTag` becomes `Tooltip`, and definitions that lack a type or an Inspector group are completed as described above. A property that a control's class declares and the control lacks can receive a new definition: a timer stored with the older `Mode` gains `Enabled` holding `True` whatever its mode, an added `TabIndex` holds the control's position in the view's tab order, a value the class leaves unset, such as an added `Type` on a thread, is stored empty, and a visual control completed from the earliest layout can gain a `Boolean` `Transparent` in an empty group. A stored definition can take the type its class now declares, with its `PrGp`, `Enco` and `PVal` primitive following, as when a label's `DataField` declared `String` becomes type `DataField`. A control without a position of its own, such as a timer or a thread, loses any stored `Left`, `Top`, `Width` and `Height`, and its other geometry and tab-order definitions as described in [xojo-window.md](xojo-window.md#object-tree-and-controls); a line loses its `Left`, `Top`, `Width` and `Height` likewise and keeps its endpoints `X1`, `Y1`, `X2` and `Y2`. Apart from these, the controls keep definitions that their class no longer has and the `Scope` shape an earlier writer stored, and a control that stored no `Scope` does not gain one. A control whose class is provided by a plugin receives these changes from that class's definitions when the plugin is available to the writing IDE. One IDE-written project can therefore hold views in both states, and a reader must accept both.

### Web layout breakpoints

A web page, dialog or container saved by Xojo 2026r4 or later stores its [layout breakpoints](xojo-code-ui.md#layout-breakpoints) as `WBrk` groups after its controls. Each breakpoint is a run of sibling groups with the same width: one for the breakpoint itself, then one for each control it changes.

```text
WBrkGrup
  WBrWInt   breakpoint width
  WBrHInt   height shown in the Layout Editor (optional)
EndGInt
WBrkGrup
  WBrWInt   breakpoint width
  WBrCStrn  control name, with an index for an element of a control set
  PDefGrup  one per overridden property
EndGInt
```

A `PDef` here is always of type `String`, whatever the property: `type` is `String`, `PrGp` is empty, `visi` is `1`, `Enco` is `134217984`, and `PVal` is a `Strn` holding the value exactly as tagged text spells it, such as `380`, `False`, `24.0` or `&cFF000000`. A reader must not take the type from the property's own Inspector schema. XML writes the same groups in the same order:

```xml
<WebBreakpoint>
 <WebBreakpointWidth>576</WebBreakpointWidth>
</WebBreakpoint>
<WebBreakpoint>
 <WebBreakpointWidth>576</WebBreakpointWidth>
 <WebBreakpointControl>Button1</WebBreakpointControl>
 <PropertyVal Name="Left">245</PropertyVal>
 <PropertyVal Name="Top">181</PropertyVal>
</WebBreakpoint>
```

`WebBreakpointHeight` is the XML element for `WBrH`. The groups run from the widest breakpoint to the narrowest, as the blocks of the text form do. A reader that finds several groups for one control at one width uses the last of them only; for groups that name no control, it uses the last `WBrH` stated.

### Concrete round-trip example

"Byte-exact" applies to parsing a binary project and writing that same binary model without translating it. It does not apply after passing through a less expressive format.

Provenance matters when interpreting a three-format comparison. A Xojo Project that was exported from an older binary is not equivalent evidence to a project authored natively as Xojo Project and then saved as binary. The export can omit binary-only allocation choices and can add text syntax, such as a menu handler's `Handles … .Action` clause, that was not present in the source records of the older binary. Reimporting that text follows the current IDE's text-import rules; it cannot reverse the earlier export and recover the older bytes.

For example, a `Top` property can be represented by a `PDef` group containing five records:

```text
name  Strn  "Top"
type  Strn  "Integer"
PrGp  Strn  "Position"
visi  Int   0
PVal  Int   0
```

The corresponding XML contains only:

```xml
<PropertyVal Name="Top">0</PropertyVal>
```

The property type, Inspector group, and visibility flag are absent. XML also does not unambiguously identify the original `PVal` record type. A reconstruction can recover the five-record binary shape from an established property schema, but it cannot claim that inferred metadata is byte-for-byte identical to the source fields that the IDE omitted. For example, a text control's `Scope = 0` supplies neither the binary type nor Inspector group. Observed: IDE-written binaries declare `Scope` in several shapes, and one release can write more than one of them in the same project, because the shape follows how the control was written rather than which release wrote it. In the layout that stores `PrGp`, every control of a view written from a live layout declares `Scope` as `Enum` in group `ID`, whichever of the framework, a plugin or the project provides its class. In any other view the stored declaration is carried through: `Enum` in group `ID` stays so, a stored `String` is written as `String` with an empty group, and a stored `Enum` without a group record is written as `Enum` with an empty group. A definition that states no type, including one read from Xojo Project text, is completed with an empty group as either `String` or `Enum`; the value does not decide which. Earlier layouts store `Scope` with no type, or with a type but no group record. A reader must accept each shape. Generic reconstruction from the lexical value alone can only guess `Integer` or `String`, and cannot tell which shape the source held.

Method-like groups have the same issue. For example, a complete `Meth` group in the current layout contains `name`, `Comp`, `Vsbl`, `PtID`, `sorc`, `Enco`, `Alas`, `flag`, `shrd`, `parm`, and `rslt`. A `Prop` group in the current layout contains `name`, `Comp`, `Vsbl`, `PtID`, `sorc`, `Enco`, `decl`, `flag`, and `shrd`. Emitting only source text loses structural records the IDE expects even though the method declaration remains readable to a custom parser.

There are also byte-level container details that XML does not represent: original group IDs, block allocation sizes, and padding. A binary -> XML -> binary conversion therefore cannot promise byte identity even when the representable project semantics are unchanged. Xojo Project format stores the `pUIs` record stream in the conventionally named hidden `.xojo_uistate` sidecar even though the manifest does not list that file; this data can be carried between binary and text formats. A direct conversion between binary and text can keep the UI state's group IDs, because the companion file states them, although a Save As assigns fresh ones; a conversion through XML cannot keep them.

Control behavior allocation is another non-bijective case. `CBix` indexes a table of `CBhv` groups. Multiple controls of the same class with no implemented events can share one empty class-compatible behavior group, but IDE-written projects can instead contain separate equivalent empty groups. The text format records no identity for an empty behavior and therefore cannot reveal which allocation the earlier binary used. Both allocations represent the same event behavior, and an IDE resave can preserve the shared form rather than expanding it to the earlier table.

Application-object defaults provide another concrete omission. A binary `App` block can contain `PDef` records such as `Index = -2147483648`, `Super = ""`, `Left = 0`, and `Top = 0`, while the Xojo Project `App.xojo_code` contains only the class declaration and `ViewBehavior` schema. Established binaries with the same application superclass and an `Index` ViewProperty exist both with and without those four `PDef` records. The text form has no marker that distinguishes the two histories, so a converter can use a documented canonical import policy but cannot reconstruct which earlier binary allocation was used.

Xojo Project records only the relative path of an item's file reference; the absolute path, save information and alias data have no field there. An image representation in `.xojo_image` does state the absolute path, the relative path and the save information, as `FullPath`, `PartialPath` and `SaveInfo` (see [xojo-image.md](xojo-image.md#paths-and-bookmark-data)). A converter can resolve a new absolute path at its current location, but it cannot recreate the previous machine's alias or bookmark data byte for byte. The IDE generates new save information when it resolves and resaves the reference. See [File references](#file-references).

This distinction is mostly about editor and serialization metadata, not Xojo source code. It is still important: claiming byte identity would imply that omitted values and IDE-version migrations had somehow been reversed exactly. Conversely, treating the fields as optional merely because XML omits them produces a structurally deficient binary project.

### Expected invariants by starting format

An XML -> binary -> XML conversion should preserve the binary-representable XML model, but not necessarily the original XML bytes. XML declaration quoting, indentation, empty-element spelling, and numeric spelling may be canonicalized. For example, a floating-point value written as `0.0` may return as `0`. Some default-only XML fields have no RbBF record; their absence can express the same default while making the XML trees lexically different. See [xojo-xml-project.md](xojo-xml-project.md#relationship-to-rbbf).

A text -> binary -> text conversion has the same normalization plus text-file formatting and manifest-ID normalization. A manifest states an item ID as sixteen hex digits while RbBF stores only the low 32 bits, so the upper half has to be reconstructed on the way back. It is the sign extension of bit 31 of the low half: `FFFFFFFF` where that bit is set and `00000000` where it is clear. An ID written `&hFFFFFFFFB934E1B5` therefore returns as `&hFFFFFFFFB934E1B5`, and nothing is lost.

The exception is an ID whose upper half is neither of those two values, or is the wrong one of them for its low half. Such an ID carries information the binary and XML formats cannot hold, and a conversion through either loses it — not merely respelled but replaced by a different identity, spelled exactly as a deliberate sign-extended ID is. A text-to-text conversion must carry the manifest's own spelling through rather than recompute it. Two IDs differing only above bit 31 are distinct items even though a 32-bit format collapses them onto one.

## Text-project safety and resources

The text format is multi-file. The `.xojo_project` manifest is authoritative for project items: a reader must not enumerate sibling files or consume an unreferenced `.xojo_code` file. The conventionally named hidden `.xojo_uistate` sidecar is the known exception because Xojo does not list UI state in the manifest. Folder and parent IDs determine generated item paths. A writer must reject duplicate target paths before writing.

`.xojo_resources` files can contain multiple concatenated `ICNS` segments. Each segment is `ICNS`, integer `8`, a payload length, and a sequence of four-character resource type, data length, and data. Manifest `AppIcon` and file-type `DocIcon` values select a segment by byte offset. Cross-format tools must preserve this offset model when reading and reconstruct it when writing. Modern PNG chunks embedded into an RbBF `Icon` group are followed by empty legacy mask elements; see [xojo-resources.md](xojo-resources.md#rbbf-icon-groups).

## Limitations

Cross-format results cannot be byte-identical where a target format omits metadata. Legacy or third-party blocks and record tags may extend the vocabulary documented here. Preserve an unknown value with its exact type, ordering, and bytes when possible; otherwise stop rather than guess. A deliberately lossy conversion may omit a safely parsed but unmapped block or record only when it reports the exact omission. Malformed framing, invalid lengths, truncation, and unknown primitive value types are not safely skippable.
