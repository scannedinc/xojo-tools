# `.xojo_image`

Despite its extension, `.xojo_image` is tagged text, not image pixels. It describes one logical image and its representations, whose actual PNG/JPEG/etc. files remain external. The same container is used for ordinary images, app-icon slot sets, and launch-image sets.

## Structure

```text
#tag MultiImage
Image Bell
	#tag ImageRepresentation
		SaveInfo = <opaque Base64>
		FullPath = /developer/path/bell-2x.png
		PartialPath = ..\Images\bell-2x.png
		#tag ImageSpecification
			Comment = 1x
			Device = 0
			HSize = 16.00
			Orientation = Any
			Platform = 0
			PPI = 72
			VSize = 16.00
		#tag EndImageSpecification
	#tag EndImageRepresentation
End Image
#tag EndMultiImage
```

There may be many `ImageRepresentation` regions. Their order is part of the IDE's slot table and should be retained.

Indentation is written with tabs at fixed depths. `#tag MultiImage`, `Image <name>`, `End Image` and `#tag EndMultiImage` start at the left margin. The `ImageRepresentation` and `EndImageRepresentation` tags are indented one tab, the path fields and the `ImageSpecification` and `EndImageSpecification` tags two tabs, and the specification fields three tabs. A representation that has path fields writes them in the order `SaveInfo`, `FullPath`, `PartialPath`, before its `ImageSpecification`. A reader matches tag kinds rather than counting tabs; see [shared-text-grammar.md](shared-text-grammar.md#tag-regions).

## Paths and bookmark data

- `PartialPath` is normally the portable project-relative path and uses backslashes as its separator. It is relative to the directory holding the project file that references the image, not to the image declaration itself, so a converter writing the project to a different directory must resolve the stored path against the original location and re-express it against the new one. Writing the string unchanged aims it at nothing whenever the two directories differ, which is what happens when a binary project — a single file — becomes a project directory one level deeper.
- `FullPath` is an absolute path from the creating machine. It is useful to the IDE but is not portable, and it cannot be used to re-aim `PartialPath`: it names an ancestor directory rather than the one `PartialPath` is relative to.
- `SaveInfo` is Base64-encoded save information that locates the file on the host that saved the project, and corresponds to the binary form's `svin` record (see [xojo-binary-project.md](xojo-binary-project.md#file-references)). Do not edit or synthesize it: its payload's platform format is opaque. The decoded bytes are observed to begin with a 12-byte wrapper: the signature `00 F1 D1 73`, a four-byte kind, and a four-byte length of the payload that follows. A short trailer after the payload is not counted in that length. Kind `02 00 07 00` has a little-endian length and introduces a macOS bookmark, which begins `book`. Kind `01 02 01 00` has a big-endian length and introduces either a classic Mac OS alias record, which earlier releases wrote on macOS, or the file's absolute path as text, which a save made on Linux or Windows writes. The kind does not tell those two apart; the payload does, since an alias record is observed to begin with four zero bytes and a path is plain text. One structural property is worth stating because it makes a naive reading look plausible: the path inside a bookmark is an array of offsets into the blob, one entry per path component, and identical component strings are stored once and referenced by every entry that uses them. A path that repeats a folder name therefore holds that name once, and reading the stored strings in sequence yields a path that appears to have had a component dropped.

An empty app-icon or launch-image slot omits the path/bookmark fields but keeps its `ImageSpecification`. This is not the same as deleting the representation. Parsers should also accept representations without all three path fields.

## Scale variants and specifications

The image container terminates with `End Image`, not a bare `End`. `ImageSpecification` holds the fields `Comment`, `Device`, `HSize`, `Orientation`, `Platform`, `PPI` and `VSize`, written in that order. `Device`, `Platform` and `PPI` are decimal integers. `HSize` and `VSize` are written with two decimal places, such as `16.00`, `83.50` or `-1.00`. They carry the specification's double-precision width and height, stored in the binary form as `itwD` (`WidthDouble`) and `itHd` (`HeightDouble`), which can be fractional. The integer width and height, `itWd` (`Width`) and `itHt` (`Height`), have no text field. A reader should also accept an integer spelling such as `16`, which the IDE reads and rewrites with two decimal places. `Orientation` is written as a name for the binary `orie` value: `Any` for `0`, `Portrait` for `1` and `Landscape` for `2`. Within `Comment`, a line break is written as the two characters `\n` and a comma as `\x2C`; how other characters are escaped is not established. An empty `Comment` keeps the space after the equals sign, as `Comment = `.

A size need not be a whole number: the iPad Pro application icon slot is 83.5 points, written `HSize = 83.50`. RbBF holds the size twice, as an integer (`itWd`, `itHt`) that truncates it and as a double (`itwD`, `itHd`) that holds it exactly. XML holds the same pair as `Width` / `Height` and `WidthDouble` / `HeightDouble`, but writes the double rounded to a whole number, so 83.5 is `Width` `83` beside `WidthDouble` `84`. A reader of XML that finds the double one above the integer restores the half point.

In an ordinary three-scale image, `PPI` values `72`, `144`, and `216` correspond to 1x, 2x, and 3x resources while `HSize`/`VSize` retain the logical design size. One 16-point example therefore uses source files with 2x/4x/6x naming while keeping sizes at 16 and assigning those three PPI values.

Do not infer pixel dimensions solely from filenames. Slot comments and the device/platform/orientation enums are IDE metadata. Not every numeric enum value has a future-proof assigned meaning.

## Ordinary images, app icons, and launch images

The companion syntax alone does not declare its project role. The manifest item kind does:

- `MultiImage` — an ordinary image asset;
- `AppIcons` — the target's app-icon slot table;
- `Icon` — a standalone icon asset, whose companion carries a predefined slot table of the same form as an app icon's: one `ImageRepresentation` per icon size, each with its `ImageSpecification` and no path fields until an image is assigned. Its table has 19 slots where an iOS app icon's has 32. In XML it is an `Icon` block and in RbBF a block tagged `Picn`, with the same contents as an app icon's `ApplicationIcon` / `Aicn` block;
- `LaunchImages` — a launch-image slot table.

`Image <name>` supplies the logical name. Preserve empty predefined slots in app-icon, icon and launch-image files: Xojo uses their order and specifications to associate them with platform requirements.

A `MultiImage` item is observed to raise the `MinIDEVersion` of a desktop project whose application class is a subclass of `Application` from `20070100` to `20150400`, unless something else in the project already requires a later IDE. It leaves `MinIDEVersion` unchanged in a desktop project whose application class is a subclass of `DesktopApplication`, and in an iOS, Mobile (Android) or Web2 project. See [`.xojo_project`](xojo-project.md#header).

Compiled desktop icons may also appear in `.xojo_resources`; those binary resources are distinct from this external-image descriptor.
