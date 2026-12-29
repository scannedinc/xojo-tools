# `.xojo_filetypeset`

A file type set is a tagged group of one or more `FileType` records. Both single-record and multi-record sets occur, so the filename is a group name rather than necessarily a single type.

```text
#tag FileTypeSet
   #tag FileType
      CodeName=TextFile
      Extension=.txt;text
      Flags=&h0
      MacCreator=
      MacType=TEXT
      Name=Text File
      UTI=public.plain-text
      UTIConformsTo=public.text
      Description=Plain text document
      MimeType=text/plain
      Imported=false
      HandlerRank=&h9
      UTIPhysicalType=public.data
   #tag EndFileType
#tag EndFileTypeSet
```

The values are unquoted text after the first `=`. Empty values are meaningful. Observed fields are:

- identity: `CodeName`, `Name`, and `Description`;
- filename/content metadata: `Extension`, `MimeType`, `MacCreator`, and `MacType`;
- Uniform Type Identifier metadata: `UTI`, `UTIConformsTo`, `UTIPhysicalType`, `Imported`, and `HandlerRank`;
- `Flags`, an opaque bitmask;
- optional `DocIcon`.

`Extension` can contain a semicolon-separated list and examples vary on whether each suffix starts with a dot. Preserve the leading-dot convention of the source item. `UTIConformsTo` can also contain a delimiter list; a leading comma is valid format data and must not be normalized away.

Tagged text and the binary `cnfT` record can hold different values. On export the IDE appends `,<UTIPhysicalType>` to the conformance list unless the list already contains that type, so an empty `cnfT` becomes a text value with a leading comma. On import it stores the text value without removing the appended type, but spaces every separator: importing `,public.data` stores `, public.data`. No observed `cnfT` record uses a comma that is not followed by a space. A file type definition whose physical type was absent from `cnfT` therefore does not survive an IDE export and reimport byte-for-byte, while a definition that already includes it can remain unchanged. A conversion reproduces each direction rather than trying to invert the other.

A project can contain multiple file type groups. Each `FileTypeSet` row in the manifest names a separate `.xojo_filetypeset` companion, and each companion becomes an independent XML `FileTypes` block or RbBF `pFTy` block. A current IDE-written project with groups named `ImagesFileTypes`, `MovieFileTypes`, and `DocumentTypes` stores three blocks containing five, two, and three `FileType`/`fTyp` definitions respectively. Group names are not required to be `FileTypes`.

The project-wide XML `Project` block and RbBF `Proj` block also permit `FileType`/`fTyp` records, but this is a separate legacy duplication rather than the representation of file type groups. Across the paired IDE files, those project-wide records occur only for a group named exactly `FileTypes`; differently named groups remain fully represented by their own `FileTypes`/`pFTy` blocks and are not copied into `Project`/`Proj`. The three-group project described above consequently has ten definitions in its three group blocks and none in its project block.

`MacCreator` and `MacType` are legacy four-byte codes. Tagged text states either spelling of a code whose fourth byte is a space — `MacType=ZIP ` with the literal trailing space and `MacType=ZIP` without it both occur in authentic files, and re-saving preserves whichever spelling a file holds. XML and RbBF retain the four-byte field width, so a value shorter than four bytes is padded on the right with spaces when converted to either single-file format; empty values remain empty. A converter writing tagged text must reproduce the stated spelling rather than normalize toward either form.

Tagged text also states a subset of the keys per file type: an older set omits the Uniform Type Identifier keys (`UTI`, `UTIConformsTo`, `UTIPhysicalType`, `Imported`, `HandlerRank`) and may omit `Description` and `MimeType`. A reader must not require the full key set, and a converter that preserves rather than migrates must not add keys a file type did not state.

Observed `Flags` are `&h0`, `&h1`, `&h2`, `&h5`, and `&h9`; observed `HandlerRank` values are `&h5`, `&h9`, and `&h11`. Not every bit or rank is assigned. Both `Imported=True` and `Imported=False` occur (with casing varying in older files).

`DocIcon` references a resource sidecar, not an image item ID:

```text
DocIcon=ProjectName.xojo_resources;&h0
```

The suffix is the hexadecimal byte offset of the selected top-level `ICNS` record within that file. See [xojo-resources.md](xojo-resources.md).

A file type's document icon is in one of three states, and tagged text keeps them apart:

- A file type with no icon states no `DocIcon` line.
- A file type whose icon holds no elements states a `DocIcon` that selects its own empty 12-byte `ICNS` record; no other `DocIcon` or `AppIcon` value selects that record.
- A file type with icon data states a `DocIcon` that selects a record with one chunk for each of its elements that has data, in element order and with the element's code. A chunk whose payload is not a PNG carries the element's bytes unchanged; an IDE save is observed to re-encode PNG payloads, so a PNG chunk's bytes can differ from its element's.

In RbBF the three states are an `fTyp` with no `Icon` group, an `Icon` group with no `elem` children, and an `Icon` group with at least one `elem` that has data. A current IDE save of an RbBF project preserves the state, whether it writes RbBF or tagged text.

A text-to-binary writer inverts this mapping. It writes no `Icon` group when `DocIcon` is absent, as the IDE does, and an empty `Icon` group for a `DocIcon` that selects an empty record. A record with chunks becomes a populated group; [xojo-resources.md](xojo-resources.md#rbbf-icon-groups) describes the empty compatibility masks that accompany any PNG chunks. How the IDE imports a `DocIcon` that selects an empty record is not established. Because a resources file carries no zero-length element, a file type whose `Icon` group has only `elem` children without data would also state a `DocIcon` that selects an empty record, and tagged text could not tell it apart from a file type whose icon holds no elements. No observed file type has such a group.

When the special project-wide copy exists, it repeats the definitions of the `FileTypes`/`pFTy` block named `FileTypes` in the same order, with the same field values and the same document icon state. A reader treats the group as authoritative. Observed copies written in the oldest `fTyp` layout, whose definitions have none of the records from `cnfT` through `FTpt`, differ in one respect: they omit the `Name` record that the group's definitions carry. A current IDE save supplies that `Name` from the group, so in a project it has written, each copied definition matches its group definition record for record. Other groups have no project-wide copy.

A current IDE save also completes each definition written in an older `fTyp` layout, in every file type group and in the project-wide copy alike. It adds each missing record at its place in the `fTyp` record order given in [xojo-binary-project.md](xojo-binary-project.md#ordering) and leaves the records already present unchanged; the observed values it supplies are an empty `cnfT`, `dscR` and `mimT`, `imPo` `1`, `FTRk` `9` and `FTpt` `public.data`. A conversion that preserves rather than migrates retains the layout it reads.
