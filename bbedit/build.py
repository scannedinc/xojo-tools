#!/usr/bin/env python3
"""Generate the BBEdit codeless language modules for Xojo.

Xojo.plist covers the files that carry Xojo source or the shared tagged-text
grammar. XojoProject.plist covers the Key=Value project manifest, whose
keys and item kinds are curated here from the format reference in the xojo
skill and from manifests the IDE has written.

The language keywords are curated here. The data types, global functions,
compiler constants, and class, module and interface names come from the
documentation index that the xojo skill builds, so the module follows the
documentation. Deprecated API is left out of the lists on purpose: a name
that stays uncolored is a hint that the documentation no longer lists it.

Run from anywhere. The index must exist first:

    python3 plugins/xojo/skills/xojo/scripts/docs.py sync
    python3 plugins/xojo/skills/xojo/scripts/docs.py build
    python3 bbedit/build.py

The module format follows the codeless language module reference at
https://www.barebones.com/support/develop/clm.html and the BBEdit 11 and
later additions at
https://www.barebones.com/support/technotes/language-module-changes.html,
in the shape of the Make.plist that ships inside BBEdit.
"""

import csv
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "plugins/xojo/skills/xojo/references/documentation/classes.tsv"
OUTPUT = Path(__file__).resolve().parent / "Xojo.plist"
PROJECT_OUTPUT = Path(__file__).resolve().parent / "XojoProject.plist"

DISPLAY_NAME = "Xojo"
LANGUAGE_CODE = "Xojo"

# Every file of the Xojo Project text format that carries Xojo source or the
# shared tagged-text grammar, then the legacy REALbasic spellings of the same.
EXTENSIONS = [
    "xojo_code",
    "xojo_window",
    "xojo_menu",
    "xojo_toolbar",
    "xojo_report",
    "xojo_script",
    "xojo_image",
    "xojo_color",
    "xojo_filetypeset",
    "xojo_database_connection",
    "rbbas",
    "rbfrm",
    "rbmnu",
    "rbtbar",
]

# Xojo language keywords, including the ones that only occur in serialized
# declarations (Delegate, Handles) and in designer blocks (the Begin words).
KEYWORDS = """
    AddHandler AddressOf Alias And Array As Assigns Attributes Begin
    BeginDesktopSegmentedButton BeginSegmented Break ByRef ByVal Call Case
    Catch Class Const Continue CType Declare Delegate Dim Do DownTo Each Else
    ElseIf End Enum Event Exception Exit Extends False Finally For Function
    Get GetTypeInfo Global GoTo Handles If Implements In Inherits Interface
    Is IsA Lib Loop Me Mod Module New Next Nil Not Optional Or ParamArray
    Private Property Protected Public Raise RaiseEvent Redim Rem
    RemoveHandler Return Select Selector Self Set Shared Soft Static Step
    Structure Sub Super Then To True Try Until Using Var WeakAddressOf Wend
    While Xor
""".split()

# Compiler directives and the region tags of the project text format. The
# identifier character class includes "#" so these are matched whole.
PREPROCESSOR = ["#If", "#ElseIf", "#Else", "#EndIf", "#Pragma", "#tag"]

# The project manifest is a separate language: Key=Value lines with no code,
# comments or quoting. The legacy .rbvcp spelling shares the grammar.
PROJECT_DISPLAY_NAME = "Xojo Project"
PROJECT_LANGUAGE_CODE = "XoPr"
PROJECT_EXTENSIONS = ["xojo_project", "rbvcp"]

# The header keys and the settings keys of the manifest.
PROJECT_KEYS = """
    Type RBProjectVersion MinIDEVersion OrigIDEVersion
    AgenticMode AppCategory AppIcon AppMenuBar AppSpecificPassword
    AutoIncrementVersionInformation BuildFlags BuildForAppStore
    BuildForPlayStore BuildLanguage Capabilities CopyRedistNextToWindowsEXE
    DarkMode DebuggerCommandLine DebugLanguage DefaultEncoding DefaultLayout
    DefaultMobileTabletScreen DefaultMobileView DefaultScreen
    DefaultTabletLayout DefaultTabletScreen DefaultWindow EnvironmentVariables
    GenerateGlobalUsingClauses HiDPI IncludePDB InfoVersion iOSMinimumVersion
    iOSName iOSProvisioningProfile iOSUICompatibilityMode IsWebProject
    KeyStoreFile LinuxBuildArchitecture LinuxNormalizeControlSizes
    LinuxX86Name LongVersion MacBuildArchitecture MacCarbonMachName MacCreator
    MacOSMinimumVersion MacUICompatibilityMode MajorVersion ManifestGlobals
    ManifestMetadata ManifestPermissions MDI MDICaption MinorVersion
    MinSdkVersion MobileName MobileThemeAccentColor MobileThemeColorName
    MobileThemePrimaryColor MobileThemeStatusBarColor NativeWinUISizes
    NonRelease OptimizationLevel OSXBundleID PlistEntries PrivacyManifest
    ProjectDependencies Region Release ShortVersion SubVersion
    TargetSdkVersion UseBuildsFolder UseGDIPlus UseLLVM UseWebView2
    WebDebugPort WebDisconnectMessage WebHostingAppName WebHostingDomain
    WebHostingIdentifier WebHTMLHeader WebLaunchBrowser WebLaunchString
    WebLivePort WebProtocol WebSecurePort WinCompanyName
    WindowsBuildArchitecture WindowsName WindowsRunAs WindowsVersions
    WinFileDescription WinInternalName WinProductName WinUIFramework
""".split()

# The kinds of a project item row, including the legacy spellings, plus the
# boolean values, so that True and False stand out among the values.
PROJECT_KINDS = """
    AppIcons AppleScript BuildSteps Class ColorAsset DesktopToolbar
    DesktopWindow FileTypeSet Folder Icon Interface iOSContainerControl
    iOSLaunchScreen iOSLayout iOSScreen iOSView LaunchImages Library MenuBar
    MobileContainer MobileScreen Module Movie MultiImage MySQLConnection
    NotificationCenter ODBCConnection Picture Plist PostgreSQLConnection
    RawData Report Sound SQLiteLocalConnection Toolbar WebContainer
    WebSession WebStyle WebToolbar WebView Window Worker
    True False
""".split()

# Names the index lists as global methods but which are not callable names.
NOT_FUNCTIONS = {"Line Continuation", "Screen Method", "Window Method"}


def read_index():
    if not INDEX.exists():
        sys.exit(
            f"missing {INDEX.relative_to(ROOT)}: build the documentation "
            "first (see the docstring of this script)"
        )
    with INDEX.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE))


def simple_name(name):
    """A name the identifier character class can match as one token."""
    return name.replace("_", "").isalnum() and name[0].isalpha()


CLASS_KINDS = ("Class", "Module", "Interface", "Class Interface", "Enumeration")


def collect(rows):
    """Split the index into the lists the module colors, minus deprecations."""
    types, functions, constants, classes = set(), set(), set(), set()
    for row in rows:
        name, kind, flags = row["name"], row["kind"], row["flags"]
        if "deprecated" in flags:
            continue
        if kind in CLASS_KINDS:
            # "System.DeviceData" and "XojoCloud Namespace" color as their first word.
            name = name.replace(".", " ").split()[0]
        if not simple_name(name):
            continue
        if kind == "DataType":
            types.add(name)
        elif kind == "Method" and name not in NOT_FUNCTIONS:
            functions.add(name)
        elif kind == "Constant":
            constants.add(name)
        elif kind in CLASS_KINDS:
            classes.add(name)
    return types, functions, constants, classes


def dedupe(*lists):
    """Keep each name in the first list that has it, comparing without case."""
    seen, result = set(), []
    for names in lists:
        kept = []
        for name in sorted(names, key=str.lower):
            if name.lower() not in seen:
                seen.add(name.lower())
                kept.append(name)
        result.append(kept)
    return result


def keyword_group(run_kind, names):
    lines = [
        "\t\t<dict>",
        "\t\t\t<key>RunKind</key>",
        f"\t\t\t<string>{run_kind}</string>",
        "\t\t\t<key>Keywords</key>",
        "\t\t\t<array>",
    ]
    lines += [f"\t\t\t\t<string>{escape(name)}</string>" for name in names]
    lines += ["\t\t\t</array>", "\t\t</dict>"]
    return "\n".join(lines)


def string_array(names):
    return "\n".join(f"\t\t<string>{escape(name)}</string>" for name in names)


# The patterns are PCRE in extended syntax: "#" must be escaped and whitespace
# is ignored. They go into the plist as CDATA, trimmed by BBEdit.

COMMENT_PATTERN = r"""
(?xi:
    ^[ \t]*\#tag[ \t]+Note\b(?s:.*?)^[ \t]*\#tag[ \t]+EndNote\b |   (?# note)
    '.*$            |   (?# apostrophe comment, also the IDE script '#include)
    //.*$           |   (?# slash comment)
    ^[ \t]*Rem\b.*$     (?# Rem comment, only as a whole statement)
)
"""

# Xojo source doubles a quote inside a string. Tag metadata opens a string with
# \" and escapes with backslashes. An unterminated string ends with its line.
# The base64 of an image's SaveInfo counts as a string: it may hold "//".
STRING_PATTERN = r"""
(?x:
    \\"(?:\\.|[^"\\\r\n]++)*+(?:"|$)                  |
    "(?:""|[^"\r\n]++)*(?:"|$)                        |
    ^[ \t]*SaveInfo[ \t]*=[ \t]*[A-Za-z0-9+/=]+[ \t]*$
)
"""

# The BBEdit default number pattern, plus the Xojo hex, binary, octal, color
# and Unicode literals.
NUMBER_PATTERN = r"""
(?xi:
    (?<![\w.])
    (?:
        &h[0-9a-f]+                     |   (?# hexadecimal)
        &b[01]+                         |   (?# binary)
        &o[0-7]+                        |   (?# octal)
        &c[0-9a-f]{6}(?:[0-9a-f]{2})?   |   (?# color, with optional alpha)
        &u[0-9a-f]+                     |   (?# Unicode code point)
        (?:\d+(?:\.\d+)?|\.\d+)(?:e[-+]?\d+)?   (?# decimal, with optional exponent)
    )
    \b
)
"""

# An attribute list. A quoted value may hold a closing parenthesis.
ATTRIBUTES = r'''Attributes[ \t]*\((?:"(?:""|[^"\r\n])*"|[^)"\r\n])*\)'''

# A backreference to an unset group never matches, so the optional tail runs
# to "End Sub", "End Function" or "#tag EndNote" only for the entry it closes.
FUNCTION_PATTERN = r"""
(?xi:
    (?P<function>
        ^[ \t]*
        (?:
            (?# Declare, one line)
            (?:(?:Public|Protected|Private|Global|Shared|Soft)[ \t]+)*
            Declare[ \t]+(?:Sub|Function)
        |
            (?# Delegate declaration, one line)
            (?:(?:Public|Protected|Private|Global|Shared)[ \t]+)*
            Delegate[ \t]+(?:Sub|Function)
        |
            (?# Event definition, one line)
            (?:(?:Public|Protected|Private|@ATTRIBUTES@)[ \t]+)*
            Event
        |
            (?# Class, Module or Interface declaration, one line)
            (?:(?:Public|Protected|Private|@ATTRIBUTES@)[ \t]+)*
            (?:Class|Module|Interface)
        |
            (?# Handlers of a placed control, one line)
            \#tag[ \t]+Events
        |
            (?# Named regions of the project text format, one line)
            \#tag[ \t]+(?:Constant|Enum|Structure),[ \t]*Name[ \t]*=
        |
            (?# Named note, through its EndNote, so that its text is not scanned)
            \#tag(?=[ \t]+(?P<note>Note),)(?:[ \t]+Note,[ \t]*Name[ \t]*=)?
        |
            (?# Connection set, named by its Name line)
            Begin[ \t]+ConnectionSet[ \t]*[\r\n]+
            (?:[ \t]*\w+[ \t]*=[^\r\n]*[\r\n]+)*?
            [ \t]*Name[ \t]*=
        |
            (?# Designer object, one line)
            Begin(?:Segmented|DesktopSegmentedButton)?[ \t]+\S+
        |
            (?# Method, menu handler or event handler, through its End)
            (?:(?:Public|Protected|Private|Global|Shared|@ATTRIBUTES@)[ \t]+)*
            (?P<body>Sub|Function)
        )
        [ \t]+(?(note)|"?)
        (?# The name of a note is free text, any other name an identifier)
        (?P<function_name>(?(note)[^,\r\n]*[^,\s]|[A-Za-z_][A-Za-z0-9_]*))
        .*
        (?:
            (?s:.*?)
            ^[ \t]*(?:End[ \t]+(?P=body)|\#tag[ \t]+End(?P=note))\b
        )?
    )
)
""".replace("@ATTRIBUTES@", ATTRIBUTES)

# An unnamed note, as on a computed property, is skipped as a comment.
SKIP_PATTERN = r"""
(?xi:
    (?P>comment)    |
    (?P>string)     |
    (?P>number)
)
"""

# A project item row: Kind=Name;RelativePath;&hID;&hParentID;Boolean, then
# any further fields. The shape decides, so a new kind still navigates.
PROJECT_FUNCTION_PATTERN = r"""
(?xi:
    (?P<function>
        ^[A-Za-z0-9_]+=
        (?P<function_name>[^;\r\n]+)
        ;[^;\r\n]*
        ;&h[0-9a-f]+
        ;&h[0-9a-f]+
        ;(?:true|false)(?:;[^;\r\n]*)*[ \t]*$
    )
)
"""


def cdata(pattern):
    return f"<string><![CDATA[{pattern.strip()}\n]]></string>"


def render(keywords, types, functions, constants, classes):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<!-- Generated by bbedit/build.py in https://github.com/scannedinc/xojo-tools. Edit the script, not this file. -->
<dict>
	<key>BBEditDocumentType</key>
	<string>CodelessLanguageModule</string>
	<key>com.barebones.DocumentType</key>
	<string>CodelessLanguageModule</string>
	<key>BBLMLanguageDisplayName</key>
	<string>{DISPLAY_NAME}</string>
	<key>BBLMLanguageCode</key>
	<string>{LANGUAGE_CODE}</string>
	<key>BBLMFilenameExtensions</key>
	<array>
{string_array(EXTENSIONS)}
	</array>
	<key>BBLMPreferredFilenameExtension</key>
	<string>{EXTENSIONS[0]}</string>
	<key>BBLMColorsSyntax</key>
	<true/>
	<key>BBLMIsCaseSensitive</key>
	<false/>
	<key>BBLMScansFunctions</key>
	<true/>
	<key>BBLMSupportsTextCompletion</key>
	<true/>
	<key>BBLMCanSpellCheckCodeRuns</key>
	<false/>
	<key>BBLMReferenceSearchURLTemplate</key>
	<string>https://documentation.xojo.com/search.html?q=__SYMBOLNAME__</string>
	<key>BBLMCommentLineDefault</key>
	<string>// </string>
	<key>BBLMSpellableRunKinds</key>
	<array>
		<string>com.barebones.bblm.comment</string>
		<string>com.barebones.bblm.line-comment</string>
		<string>com.barebones.bblm.block-comment</string>
	</array>
	<key>BBLMNonSpellableRunKinds</key>
	<array>
		<string>com.barebones.bblm.code</string>
		<string>com.barebones.bblm.string</string>
		<string>com.barebones.bblm.number</string>
		<string>com.barebones.bblm.keyword</string>
		<string>com.barebones.bblm.predefined-symbol</string>
		<string>com.barebones.bblm.preprocessor</string>
	</array>
	<key>BBLMCompletableRunKinds</key>
	<array>
		<string>com.barebones.bblm.code</string>
		<string>com.barebones.bblm.keyword</string>
		<string>com.barebones.bblm.predefined-symbol</string>
	</array>
	<key>BBLMNonCompletableRunKinds</key>
	<array>
		<string>com.barebones.bblm.comment</string>
		<string>com.barebones.bblm.line-comment</string>
		<string>com.barebones.bblm.block-comment</string>
		<string>com.barebones.bblm.string</string>
		<string>com.barebones.bblm.number</string>
		<string>com.barebones.bblm.preprocessor</string>
	</array>
	<key>BBLMKeywords</key>
	<array>
{keyword_group("com.barebones.bblm.keyword", keywords + types)}
{keyword_group("com.barebones.bblm.preprocessor", PREPROCESSOR)}
{keyword_group("com.barebones.bblm.predefined-symbol", functions + constants + classes)}
	</array>
	<key>Language Features</key>
	<dict>
		<key>Identifier and Keyword Character Class</key>
		<string>A-Za-z0-9_#</string>
		<key>Comment Pattern</key>
		{cdata(COMMENT_PATTERN)}
		<key>String Pattern</key>
		{cdata(STRING_PATTERN)}
		<key>Number Pattern</key>
		{cdata(NUMBER_PATTERN)}
		<key>Function Pattern</key>
		{cdata(FUNCTION_PATTERN)}
		<key>Skip Pattern</key>
		{cdata(SKIP_PATTERN)}
	</dict>
</dict>
</plist>
"""


def render_project(keys, kinds):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<!-- Generated by bbedit/build.py in https://github.com/scannedinc/xojo-tools. Edit the script, not this file. -->
<dict>
	<key>BBEditDocumentType</key>
	<string>CodelessLanguageModule</string>
	<key>com.barebones.DocumentType</key>
	<string>CodelessLanguageModule</string>
	<key>BBLMLanguageDisplayName</key>
	<string>{PROJECT_DISPLAY_NAME}</string>
	<key>BBLMLanguageCode</key>
	<string>{PROJECT_LANGUAGE_CODE}</string>
	<key>BBLMFilenameExtensions</key>
	<array>
{string_array(PROJECT_EXTENSIONS)}
	</array>
	<key>BBLMPreferredFilenameExtension</key>
	<string>{PROJECT_EXTENSIONS[0]}</string>
	<key>BBLMColorsSyntax</key>
	<true/>
	<key>BBLMIsCaseSensitive</key>
	<false/>
	<key>BBLMScansFunctions</key>
	<true/>
	<key>BBLMSupportsTextCompletion</key>
	<true/>
	<key>BBLMCanSpellCheckCodeRuns</key>
	<false/>
	<key>BBLMNonSpellableRunKinds</key>
	<array>
		<string>com.barebones.bblm.code</string>
		<string>com.barebones.bblm.number</string>
		<string>com.barebones.bblm.keyword</string>
		<string>com.barebones.bblm.predefined-symbol</string>
	</array>
	<key>BBLMCompletableRunKinds</key>
	<array>
		<string>com.barebones.bblm.code</string>
		<string>com.barebones.bblm.keyword</string>
		<string>com.barebones.bblm.predefined-symbol</string>
	</array>
	<key>BBLMNonCompletableRunKinds</key>
	<array>
		<string>com.barebones.bblm.number</string>
	</array>
	<key>BBLMKeywords</key>
	<array>
{keyword_group("com.barebones.bblm.keyword", keys)}
{keyword_group("com.barebones.bblm.predefined-symbol", kinds)}
	</array>
	<key>Language Features</key>
	<dict>
		<key>Identifier and Keyword Character Class</key>
		<string>A-Za-z0-9_</string>
		<key>Number Pattern</key>
		{cdata(NUMBER_PATTERN)}
		<key>Function Pattern</key>
		{cdata(PROJECT_FUNCTION_PATTERN)}
	</dict>
</dict>
</plist>
"""


def main():
    # The totals are counted after the lists drop each other's duplicates.
    keywords, types, functions, constants, classes = dedupe(
        KEYWORDS, *collect(read_index())
    )
    OUTPUT.write_text(
        render(keywords, types, functions, constants, classes), encoding="utf-8"
    )
    print(
        f"wrote {OUTPUT.relative_to(ROOT)}: {len(keywords)} keywords, "
        f"{len(types)} types, {len(functions)} functions, "
        f"{len(constants)} constants, {len(classes)} classes"
    )
    keys, kinds = dedupe(PROJECT_KEYS, PROJECT_KINDS)
    PROJECT_OUTPUT.write_text(render_project(keys, kinds), encoding="utf-8")
    print(
        f"wrote {PROJECT_OUTPUT.relative_to(ROOT)}: {len(keys)} keys, "
        f"{len(kinds)} kinds"
    )


if __name__ == "__main__":
    main()
