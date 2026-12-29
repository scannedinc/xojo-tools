# Build automation in `.xojo_code`

A project normally has a `BuildSteps` manifest item named `Build Automation`, whose companion is `Build Automation.xojo_code`. The name is not fixed, and the manifest row and companion file follow it: an item named `Build Step` is stated as `BuildSteps=Build Step;Build Step.xojo_code;…`. Like any item's companion, the file sits at the path the row states, which need not be beside the manifest.

A build-step list belongs to that item and is written inside its region. A project may instead hold a list whose container is the project root, and such a list is a project item in its own right: it is left out of the `#tag BuildAutomation` region, it gets an empty code file named after it, and the manifest states no row for it. An empty `.xojo_code` file with no manifest row is therefore well formed and should not be treated as a truncated item.

## Structure

```text
#tag BuildAutomation
			Begin BuildStepList Linux
				Begin BuildProjectStep Build
				End
			End
			Begin BuildStepList Mac OS X
				Begin BuildProjectStep Build
				End
				Begin SignProjectStep Sign
				  DeveloperID=
				  macOSEntitlements={...}
				End
			End
			Begin BuildStepList Windows
				...
			End
#tag EndBuildAutomation
```

Indentation is tabs, and it starts deeper than the nesting suggests: a `BuildStepList` line has three tabs, a step line four, and a step property or script body line five. A `SignProjectStep` is the exception inside its block: its properties have four tabs followed by two spaces, and no spaces around `=`. Every example in this file is shown at its true depth.

List names are `Linux`, `Mac OS X`, `Windows`, `Android`, `iOS`, and `Xojo Cloud`. The IDE writes the three desktop lists for every project, even when its actual target is mobile or Web, and appends the list for the project's own target: `Xojo Cloud` for Web, `Android` for Android, `iOS` for iOS. A file holding fewer lists is still accepted on load; one holding only the `iOS` list is well formed. List and step order is execution order: steps above `BuildProjectStep` run before the compile and steps below it run after, and a copy step that must be signed precedes `SignProjectStep`.

A step's name follows its type on the `Begin` line and is unique within the project. It is the name the Navigator shows. The IDE names a new Copy Files step `CopyFiles1`, `CopyFiles2`, and so on.

## Build and sign steps

`BuildProjectStep` has no observed body. `SignProjectStep` may contain:

```text
				  DeveloperID=
				  macOSEntitlements={"App Sandbox":"False","Hardened Runtime":"False","Notarize":"False","UserEntitlements":""}
```

The entitlement value is compact JSON on one unquoted line. Depending on project type, the sign step may omit the JSON or both fields. Preserve additional JSON keys.

## Copy Files steps

```text
				Begin CopyFilesBuildStep CopyDatabase
					AppliesTo = 0
					Architecture = 0
					Target = 0
					Destination = 1
					Subdirectory =
					FolderItem = Li4vLi4vRGF0YWJhc2UvRmlsZS5zcWxpdGU=
				End
```

`FolderItem` is standard Base64 of the source path bytes; examples decode to relative paths such as `../../Databases/File.sqlite`. Spaces can remain percent-encoded as `%20` inside that decoded path. It is not a project item ID. The key may repeat to copy several inputs, and repeated values retain list order. Older projects can instead store the path in a NUL-separated component form; see below.

The numeric fields have these established meanings:

| Field | Value | IDE meaning |
| --- | ---: | --- |
| `AppliesTo` | 0 | Both |
| `AppliesTo` | 1 | Debug |
| `AppliesTo` | 2 | Release |
| `AppliesTo` | 3 | None |
| `Architecture` | 0 | Any |
| `Architecture` | 1 | Intel |
| `Architecture` | 2 | ARM |
| `Destination` | 0 | App Parent Folder |
| `Destination` | 1 | Resources Folder |
| `Destination` | 2 | Framework Folder |
| `Destination` | 3 | Bundle Parent Folder |
| `Destination` | 4 | Contents Folder |

A `Destination` resolves to a different location on each platform:

| Value | Windows and Linux | macOS |
| ---: | --- | --- |
| 0 | beside the executable | `Contents/MacOS` |
| 1 | the `Resources` folder beside the application | `Contents/Resources` |
| 2 | the `Libs` folder | `Contents/Frameworks` |
| 3 | the folder containing the executable | the folder containing the `.app` bundle |
| 4 | the folder containing the executable | the bundle's `Contents` |

The same menus and values are used on the Linux, Mac OS X, and Windows lists. `Target` has no current Inspector control; the IDE writes `0` for a new step but preserves other integer values loaded from a project. Preserve it rather than clamping it. The IDE also preserves out-of-range values for the three menus, displaying no selected menu item, so a format reader must not silently normalize them.

`Subdirectory` is raw UTF-8 after `Subdirectory = `, including spaces and non-ASCII characters, with no quoting or escaping. An empty value leaves the space following `=` at the end of the line.

Each copied input has one `FolderItem` line, in list order. The Base64 payload is a percent-encoded, UTF-8 relative POSIX path. The path is relative to the project file as if that file were a directory, so a sibling file is represented as `../File.txt`. A path naming a folder rather than a file ends in a separator, and the separator is part of what the path means.

Saving the project to a new location, in either the text or the binary format, re-aims such a path exactly when the file or folder it names exists, whether or not it lies inside the directory holding the project: the path is re-expressed relative to the new project file. A path to a missing file or folder is written unchanged. The tested literal set includes ASCII letters, digits, `.`, `,`, `=`, `@`, `'`, `!`, `$`, `&`, `+`, `~`, `(`, `)`, and `/`. The tested percent-encoded set includes spaces, semicolons, square and curly brackets, `^`, `%`, `?`, `#`, double quotes, angle brackets, `|`, backticks, and non-ASCII UTF-8 bytes; hexadecimal digits are uppercase. On macOS, filenames can consequently reflect the filesystem's decomposed Unicode form. Decode Base64 first and percent-decoding second when resolving a path. Preserve the original encoded bytes when rewriting without relocating the file.

Projects saved by older IDEs can instead store a Copy Files input in the component form that [external script steps](#external-ide-script-steps) use. The path's components are separated by NUL bytes, and observed values begin with one or more `..` components, such as `b"..\x00..\x00Database\x00Logs.sqlite"`. Whether this form percent-encodes a character in a Copy Files input, as the slash form does, is not established. The components are relative to the same base as the slash form, so `b"..\x00Launchd.plist"` names the same file as `../Launchd.plist`. The form occurs both in a tagged-text `FolderItem` and in the `alis` record of an RbBF `BScf` block. A current IDE is observed to read it and write the slash-separated, percent-encoded path in its place, and to keep an empty `FolderItem` empty. A reader accepts both forms, and a converter that preserves its input keeps the stored form.

## IDE script steps

An IDE script step puts its filters on the `Begin` line and its XojoScript body directly inside the block:

```text
				Begin IDEScriptBuildStep SetVersion , AppliesTo = 0, Architecture = 0, Target = 0
					PropertyValue("App.ShortVersion") = "1.2.3"
				End
```

The spacing before the metadata comma is part of observed IDE output. The body is source text and may contain blank lines, comments, continuations, and calls such as `DoShellCommand`. Step order relative to `BuildProjectStep` determines whether it runs before or after the build.

In XML this is an `IDEScriptStep` block. Its `StepAppliesTo`, `ScriptText`, `CopyFileStepArch`, and `Target` children correspond respectively to RbBF records `StpA`, `SCtx`, `Arch`, and `Targ` in a `BSsc` block. `ScriptText`/`SCtx` holds the UTF-8 body. Each observed body separates its lines with CR or with LF, one of the two throughout; CRLF is not observed. A re-save keeps the stored separator, and which separator an IDE stores for a body it takes from tagged text is not established. A body may end with one or more separators, and none is added automatically. A reader splits a stored body at CR, LF or CRLF. XML normally uses a `Hex` child because the value contains line breaks.

Tagged text writes each separated piece of the body on a line of its own, one tab deeper than the step's `Begin` line, joined by the file's own line separation. An empty piece, whether an interior blank line or the piece after a trailing separator, becomes a line holding only that indentation, so a body that ends with a separator ends with an indentation-only line.

## External IDE script steps

An external script step references a standalone `.xojo_script` file rather than embedding source:

```text
				Begin ExternalIDEScriptStep ExternalScript1
					AppliesTo = 0
					Architecture = 0
					Target = 0
					FolderItem = Li4AVW50aXRsZWQueG9qb19zY3JpcHQ=
				End
```

`AppliesTo`, `Architecture`, and `Target` use the same fields and preservation rules as Copy Files steps. `FolderItem` is standard Base64 of Xojo's alias bytes. Those bytes are the path's components separated by NUL bytes and not percent-encoded, relative to the project file as if that file were a directory, as for Copy Files. A script beside the project is `..`, a NUL byte, and the filename, such as `b"..\x00Untitled.xojo_script"`, and a script in a folder beside the project adds the folder's name as a further component. A current IDE writes Copy Files inputs as percent-encoded slash paths instead; see [Copy Files steps](#copy-files-steps). Preserve the stored bytes so the embedded NUL is not converted to `/` or discarded.

In XML this is an `ExternalScriptStep` block with `StepAppliesTo`, `CopyFileStepArch`, `Target`, and `FileAlias` children. Because the observed alias contains NUL, XML represents `FileAlias` with a `Hex` child. RbBF uses block tag `IExs` and records `StpA`, `Arch`, `Targ`, and `alis` after the common `Name`, `Cont`, and `pasw` header.

The referenced `.xojo_script` is plain XojoScript source and remains an external file. It is not a manifest project item and is not embedded in binary or XML project data. Its format is documented in [xojo-script.md](xojo-script.md).

## The signing step and the project type

A `SignProjectStep` states `DeveloperID` even when it holds nothing — except in an iOS project, where the step is written with no properties at all. The division is by project type and holds for every signing step.

`macOSEntitlements` follows the same kind of division. A signing step in the `Mac OS X` step list of a desktop or console project states it; the step lists of Web, Mobile and iOS projects state no entitlements line at all. The value is present whether or not the project carries entitlements of its own: where none have been set it is the all-off default shown below, and where some have been set it records them. Such a value can carry keys beyond the default's four, including a nested object such as `"App SandboxEntitlements":{"com.apple.security.network.client":"True",…}`.

```text
				  macOSEntitlements={"App Sandbox":"False","Hardened Runtime":"False","Notarize":"False","UserEntitlements":""}
```

The line is therefore not recoverable from a binary or XML project by presence alone: for a signing step whose entitlements are all off, those formats carry either the all-off default or nothing at all, and the same IDE version is observed to write both. A reader treats an absent value in a desktop or console project's signing step as the all-off default, and a writer producing tagged text supplies the default rather than omitting the line.
