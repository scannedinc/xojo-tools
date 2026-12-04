# `.xojo_resources`

This is a binary compiled-icon sidecar. It is not a generic asset archive and must not be decoded as Xojo tagged text. Files can contain one or many concatenated top-level records, including a separate record for each selectable document icon.

All integers described below are unsigned big-endian 32-bit values unless a consumer imposes a narrower limit.

## Top-level record

```text
offset  size  meaning
0       4     ASCII "ICNS"
4       4     marker, observed value 8
8       4     payload byte length N
12      N     zero or more icon chunks
```

An empty record is exactly these 12 bytes:

```text
49 43 4E 53  00 00 00 08  00 00 00 00
I  C  N  S        8              0
```

A zero-byte `.xojo_resources` placeholder also occurs in older projects and is readable as an empty resource set. Xojo 2026.2.1 rewrites such a placeholder as the 12-byte empty record above, so validators can accept the old form with a migration warning.

If bytes remain after the declared payload, parse another top-level `ICNS` record at the next offset. This occurs in file-type icon resources; it must not be mistaken for trailing corruption. The next record begins at the current record offset plus `12 + N`.

## Icon chunks

The payload is a sequence of chunks:

```text
offset  size  meaning
0       4     four-byte chunk code
4       4     chunk data length M
8       M     chunk data
```

Unlike the standard macOS `icns` chunk convention, the observed chunk length excludes the 8-byte chunk header. The outer uppercase `ICNS` wrapper also has a separate marker and payload-length field. A parser should therefore implement this observed Xojo framing rather than pass the whole file directly to a standard ICNS parser.

One older variant writes the 12-byte `ICNS`, marker, and zero-length prefix and then places a single chunk stream directly after it through EOF. The chunk records retain the same `4-byte code + 4-byte data length + data` framing. A reader can distinguish this from a modern empty record because bytes remain and the next four bytes are a chunk code rather than another `ICNS` record. Xojo 2026.2.1 accepted a project containing this representation but rewrote its resource sidecar as a 12-byte empty record. Treat it as structurally readable legacy data and warn that a current-IDE save will migrate or discard it.

Observed chunk codes are `ICN#`, `h8mk`, `ic07`, `ic08`, `ic09`, `ic10`, `ic1m`, `ich#`, `ich8`, `icl8`, `ics#`, `ics8`, `ih32`, `il32`, `is32`, `it32`, `jp2m`, `l8mk`, `s8mk`, `t8mk`, and `x8mk`. Some payloads begin with a PNG signature; others are legacy planar image data or masks. Chunk codes and payloads should remain opaque unless the corresponding Apple icon format is implemented deliberately.

An element with no data is never written. A project may store one — a mask whose image was never supplied — and a resources file carries no zero-length element.

## RbBF icon groups

An RbBF Project or FileType `Icon` group stores each resource chunk as an `elem` group containing an integer `type` and byte-string `data`. The integer is the big-endian four-character chunk code interpreted as an unsigned 32-bit value. Chunk order remains significant.

When a modern PNG chunk is copied from a sidecar into an RbBF icon group, observed Xojo output normally preserves the PNG bytes and immediately follows them with an empty compatibility-mask element. The pairings are:

| PNG chunk | Empty mask chunk |
| --- | --- |
| `ic10` | `ic1m` |
| `ic09` | `jp2m` |
| `ic08` | `x8mk` |
| `ic07` | `t8mk` |
| `it32` | `t8mk` |

The mask is added only when the selected sidecar segment does not already contain that mask code. `ic07` and `it32` are alternate 128-pixel representations and therefore share `t8mk`; do not add the same mask twice if both appear.

Another valid RbBF representation expands the PNG into four bytes per pixel and stores a populated compatibility mask. This can make an otherwise equivalent binary project many megabytes larger. The ordinary form for a PNG-bearing sidecar is the compressed PNG plus an empty mask; what makes the IDE choose the expanded representation instead is not established. A converter should preserve either representation when binary is the input. When text is the input, the sidecar's PNG payload plus an empty mask is the safe default.

## References and editing guidance

Manifest settings such as `AppIcon=Project.xojo_resources;&h0` and file type `DocIcon` values refer to this sidecar plus a hexadecimal selector. The selector is the byte offset of the chosen top-level `ICNS` record. For example, a record with payload length `0x257F0` occupies `12 + 0x257F0 = 0x257FC` bytes, and the next document icon is referenced with `;&h257FC`. Empty 12-byte records likewise advance selectors from `;&h0` to `;&hC` to `;&h18`.

Validate a selector by seeking to that offset and requiring the `ICNS` magic. Do not treat it as an ordinal or project item ID.

Every `AppIcon` and `DocIcon` value in a project states the same bare file name, without a folder path, and the resources file it names lies beside the manifest. Whether a `DocIcon` in a file type set stored in a subfolder is resolved against that subfolder or against the manifest's folder is not established. The name need not match the manifest's own, so a reader takes it from an `AppIcon` or `DocIcon` value rather than deriving it. The observed name is ordinarily the manifest's file name with `.xojo_project` removed and, if a `.` remains, shortened to the text before that `.`: `Example 2.0.xojo_project` refers to `Example 2.xojo_resources`, and its UI-state sidecar is `.Example 2.xojo_uistate`. Where the name is shortened when more than one `.` remains is not established. In observed resources files, every record that a `DocIcon` value selects precedes the record that `AppIcon` selects. How each state of a file type's document icon maps to a `DocIcon` value and to an RbBF `Icon` group is described in [xojo-filetypeset.md](xojo-filetypeset.md).

If a binary editor must preserve a file, validate every boundary:

1. top-level magic is `ICNS`;
2. the observed marker is `8`;
3. the outer payload ends exactly at the next record or EOF;
4. every chunk header and data area fits inside that payload.

For the legacy zero-length-wrapper variant, apply the same chunk boundary checks through EOF instead of the zero-byte outer payload boundary.

Nonzero trailing data must begin with another top-level `ICNS` record; it is not an implicit second chunk stream. Data without that wrapper is malformed and may be discarded when Xojo rewrites the resource file.

Do not confuse this format with `.xojo_image`, which is a text descriptor for external image representations.
