#!/usr/bin/env python3
"""Regression tests for xojo_lint.py."""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import struct
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import xojo_lint

SCRIPTS = Path(__file__).resolve().parent

# A SQLite connection as the IDE writes one: the format version token after the
# region kind, the unindented top-level fields, and one tab inside each set.
DATABASE_CONNECTION = (
    "#tag DatabaseConnection 1\n"
    "AutoConnect = False\n"
    "Stage = 0\n"
    "ImplicitInstance = True\n"
    "Begin ConnectionSet\n"
    "\tEncryptionKey = \n"
    "\tFullPath = \n"
    "\tMetaData = \n"
    "\tName = Development\n"
    "\tLoadExtensions = False\n"
    "\tThreadYieldInterval = 0\n"
    "\tTimeout = 10\n"
    "\tWriteAheadLogging = False\n"
    "End\n"
    "Begin ConnectionSet\n"
    "\tName = Final\n"
    "End\n"
    "#tag EndDatabaseConnection\n"
)


class XojoLintTests(unittest.TestCase):
    def validate(
        self, path: Path, *, warn_unknown: bool = False
    ) -> list[xojo_lint.Diagnostic]:
        return xojo_lint.validate_file(
            path, warn_unknown=warn_unknown, check_paths=False
        )

    def test_valid_tagged_file_accepts_unknown_properties(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Future.xojo_code"
            path.write_text(
                "#tag Class\n"
                "Protected Class Future\n"
                "FutureProperty = NewValue\n"
                "\t#tag FutureMetadata, NewKey = NewValue\n"
                "#tag EndClass\n",
                encoding="utf-8",
            )
            self.assertEqual(self.validate(path), [])
            warnings = self.validate(path, warn_unknown=True)
            self.assertEqual([item.code for item in warnings], ["XJT101"])
            self.assertEqual(warnings[0].severity, "warning")

    def test_known_opaque_and_unknown_extensions_have_distinct_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            known = Path(folder) / "Legacy.xojo_xml_code"
            known.write_text("<?xml version='1.0'?><block/>", encoding="utf-8")
            unknown = Path(folder) / "Future.xojo_new_container"
            unknown.write_bytes(b"opaque")

            self.assertEqual(self.validate(known), [])
            self.assertEqual(self.validate(unknown), [])
            self.assertEqual(
                [item.code for item in self.validate(known, warn_unknown=True)],
                ["XJC102"],
            )
            self.assertEqual(
                [item.code for item in self.validate(unknown, warn_unknown=True)],
                ["XJC103"],
            )

    def test_mismatched_known_tag_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Broken.xojo_code"
            path.write_text(
                "#tag Class\n\t#tag Method\n\t#tag EndProperty\n#tag EndClass\n",
                encoding="utf-8",
            )
            codes = {item.code for item in self.validate(path)}
            self.assertIn("XJT002", codes)

    def test_future_project_version_is_a_notice_and_unknown_key_is_valid(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Future.xojo_project"
            path.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2099.123\n"
                "BrandNewProjectSetting={structured:value}\n",
                encoding="utf-8",
            )
            diagnostics = self.validate(path)
            self.assertEqual([item.code for item in diagnostics], ["XJP102"])
            # A new Xojo release must not fail --warnings-as-errors.
            self.assertEqual(diagnostics[0].severity, "notice")

    def test_web_layout_breakpoints_are_known_and_left_alone(self) -> None:
        text = (
            "#tag WebPage\n"
            "Begin WebPage WebPage1\n"
            "   Height          =   400\n"
            "   Begin WebButton Button1\n"
            "      Left            =   20\n"
            "   End\n"
            "   Begin WebButton Arr\n"
            "      Index           =   1\n"
            "   End\n"
            "End\n"
            "#tag EndWebPage\n"
            "\n"
            "#tag Breakpoints\n"
            "\tBegin Breakpoint 1024\n"
            "\t\tBegin Button1\n"
            "\t\t\tLeft            =   380\n"
            "\t\t\tLockLeft        =   False\n"
            "\t\tEnd\n"
            "\tEnd\n"
            "\tBegin Breakpoint 576\n"
            "\t\tHeight          =   700\n"
            "\t\tBegin Arr(1)\n"
            "\t\t\tLeft            =   10\n"
            "\t\tEnd\n"
            "\tEnd\n"
            "#tag EndBreakpoints\n"
            "\n"
            "#tag WindowCode\n"
            "#tag EndWindowCode\n"
            "\n"
            "#tag ViewBehavior\n"
            "#tag EndViewBehavior\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "WebPage1.xojo_code"
            path.write_text(text, encoding="utf-8")
            self.assertEqual(self.validate(path, warn_unknown=True), [])
            self.assertEqual(xojo_lint.main(["format", "--check", str(path)]), 0)

    def test_breakpoints_that_the_ide_would_drop_are_reported(self) -> None:
        def codes(*body: str, after: str = "", unknown: bool = False) -> list[str]:
            text = (
                "#tag WebPage\nBegin WebPage WebPage1\n"
                "   Begin WebRectangle Rect1\n"
                "      Index           =   -2147483648\n"
                "      Begin WebButton Inner\n      End\n"
                "   End\nEnd\n#tag EndWebPage\n\n#tag Breakpoints\n"
                + "".join(f"\t{line}\n" for line in body)
                + "#tag EndBreakpoints\n" + after
            )
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "WebPage1.xojo_code"
                path.write_text(text, encoding="utf-8")
                return [item.code for item in self.validate(path, warn_unknown=unknown)]

        width = "Begin Breakpoint 500"
        self.assertEqual(
            codes(width, "Begin rect1", "Left = 1", "End", "Begin Inner", "End", "End"), []
        )
        self.assertEqual(codes(width, "End"), [])
        # A class beside the name, a nested block, a line in no block.
        self.assertEqual(codes(width, "Begin WebButton Inner", "End", "End"), ["XJB005"])
        self.assertEqual(
            codes(width, "Begin Rect1", "Begin Inner", "End", "End", "End"), ["XJB005"]
        )
        self.assertEqual(codes("Left = 1"), ["XJB005"])
        self.assertEqual(codes(width), ["XJB005"])
        self.assertEqual(
            codes(width, "End", after="\n#tag Breakpoints\n#tag EndBreakpoints\n"),
            ["XJB005"],
        )
        self.assertEqual(codes(width, "Begin Ghost", "End", "End"), ["XJB102"])
        self.assertEqual(codes(width, "Begin WebPage1", "End", "End"), ["XJB102"])
        caption = (width, "Begin Inner", "Caption = x", "End", "End")
        self.assertEqual(codes(*caption), [])
        self.assertEqual(codes(*caption, unknown=True), ["XJB103"])

    def test_a_project_saved_by_2026r3_1_is_known(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Current.xojo_project"
            path.write_text(
                "Type=Web2\nRBProjectVersion=2026.031\nAgenticMode=True\n",
                encoding="utf-8",
            )
            self.assertEqual(self.validate(path), [])

    def test_a_web_toolbar_item_is_a_code_file(self) -> None:
        text = (
            "#tag Toolbar\n"
            "#tag EndToolbar\n"
            "#tag Event\n"
            "\tSub Opening()\n"
            "\t  MessageBox \"Hello\"\n"
            "\tEnd Sub\n"
            "#tag EndEvent\n"
            "\n"
            "\n"
            "#tag Property, Flags = &h21\n"
            "\tPrivate Untitled1 As Integer\n"
            "#tag EndProperty\n"
            "\n"
            "\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "WebToolbar1.xojo_code"
            path.write_text(text, encoding="utf-8")
            self.assertEqual(self.validate(path), [])
            raw = text.encode("utf-8")
            document = xojo_lint.TextDocument(text, False, raw)
            self.assertEqual(
                xojo_lint.format_document(path, document, xojo_lint.FormatOptions()), raw
            )

    def test_project_item_extra_fields_are_forward_compatible(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Extra.xojo_project"
            path.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.021\n"
                "Picture=Logo;logo.png;&h1;&h0;false;0;&h0;future\n",
                encoding="utf-8",
            )
            self.assertEqual(self.validate(path), [])

    def test_resources_checks_chunk_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            empty = Path(folder) / "Placeholder.xojo_resources"
            empty.write_bytes(b"")
            empty_diagnostics = self.validate(empty)
            self.assertEqual([item.code for item in empty_diagnostics], ["XJR102"])
            self.assertEqual(empty_diagnostics[0].severity, "warning")

            good = Path(folder) / "Good.xojo_resources"
            chunk = b"DATA" + struct.pack(">I", 0)
            good.write_bytes(b"ICNS" + struct.pack(">II", 8, len(chunk)) + chunk)
            self.assertEqual(self.validate(good), [])

            legacy = Path(folder) / "Legacy.xojo_resources"
            legacy.write_bytes(b"ICNS" + struct.pack(">II", 8, 0) + chunk)
            legacy_diagnostics = self.validate(legacy)
            self.assertEqual(
                [item.code for item in legacy_diagnostics], ["XJR103"]
            )
            self.assertEqual(legacy_diagnostics[0].severity, "warning")

            bad = Path(folder) / "Bad.xojo_resources"
            bad.write_bytes(good.read_bytes()[:-1])
            codes = {item.code for item in self.validate(bad)}
            self.assertIn("XJR004", codes)

            trailing = Path(folder) / "Trailing.xojo_resources"
            trailing.write_bytes(good.read_bytes() + b"BROKEN")
            trailing_codes = {item.code for item in self.validate(trailing)}
            self.assertIn("XJR002", trailing_codes)

    def test_project_duplicate_and_orphan_ids_are_errors(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "First.xojo_code").write_text("", encoding="utf-8")
            (root / "Second.xojo_code").write_text("", encoding="utf-8")
            path = root / "Broken.xojo_project"
            path.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.021\n"
                "Class=First;First.xojo_code;&h1;&h0;false\n"
                "Class=Second;Second.xojo_code;&h1;&h2;false\n",
                encoding="utf-8",
            )
            codes = {item.code for item in self.validate(path)}
            self.assertIn("XJP003", codes)
            self.assertIn("XJP007", codes)

    def test_project_symlink_resolves_companions_beside_real_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "Project"
            project.mkdir()
            (project / "App.xojo_code").write_text("", encoding="utf-8")
            manifest = project / "Example.xojo_project"
            manifest.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.021\n"
                "Class=App;App.xojo_code;&h1;&h0;false\n",
                encoding="utf-8",
            )
            link = root / "Example.xojo_project"
            try:
                link.symlink_to(Path("Project") / manifest.name)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"symbolic links unavailable: {exc}")

            discovered = list(
                xojo_lint.iter_files([root], include_unknown=False)
            )
            manifests = [
                path for path in discovered if path.suffix == ".xojo_project"
            ]
            self.assertEqual(manifests, [manifest.resolve()])
            self.assertEqual(self.validate(manifests[0]), [])

    def test_missing_submodule_companion_has_actionable_error(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = root / "Project"
            dependency = project / "Dependency"
            dependency.mkdir(parents=True)
            (root / ".gitmodules").write_text(
                '[submodule "Project/Dependency"]\n'
                "\tpath = Project/Dependency\n"
                "\turl = https://example.invalid/Dependency.git\n",
                encoding="utf-8",
            )
            manifest = project / "Example.xojo_project"
            manifest.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.021\n"
                "Class=Thing;Dependency/Thing.xojo_code;&h1;&h0;false\n",
                encoding="utf-8",
            )
            diagnostics = self.validate(manifest)
            self.assertEqual([item.code for item in diagnostics], ["XJP008"])
            self.assertIn("uninitialized git submodule", diagnostics[0].message)
            self.assertIn("git submodule update --init", diagnostics[0].message)

    def test_designer_parser_handles_compact_begin_without_reading_properties(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Legacy.xojo_window"
            path.write_text(
                "#tag Window\n"
                "Begin Window Legacy\n"
                "  BeginDesktopSegmentedButton Control Button1\n"
                "    BeginOnClassLessSubnet=   False\n"
                "  End\n"
                "End\n"
                "#tag EndWindow\n",
                encoding="utf-8",
            )
            self.assertEqual(self.validate(path), [])

    def test_database_connection_regions_and_sets_are_checked(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            good = root / "Inventory.xojo_database_connection"
            good.write_text(DATABASE_CONNECTION, encoding="utf-8")
            self.assertEqual(self.validate(good, warn_unknown=True), [])

            unclosed_region = root / "Region.xojo_database_connection"
            unclosed_region.write_text(
                DATABASE_CONNECTION.replace("#tag EndDatabaseConnection\n", ""),
                encoding="utf-8",
            )
            self.assertEqual(
                [item.code for item in self.validate(unclosed_region)], ["XJT004"]
            )

            unclosed_set = root / "Set.xojo_database_connection"
            unclosed_set.write_text(
                DATABASE_CONNECTION.replace("\tName = Final\nEnd\n", "\tName = Final\n"),
                encoding="utf-8",
            )
            self.assertEqual(
                [item.code for item in self.validate(unclosed_set)], ["XJB004"]
            )

            wrong_region = root / "Wrong.xojo_database_connection"
            wrong_region.write_text(
                DATABASE_CONNECTION.replace("DatabaseConnection", "Class"),
                encoding="utf-8",
            )
            diagnostics = self.validate(wrong_region)
            self.assertEqual([item.code for item in diagnostics], ["XJT102"])
            self.assertEqual(diagnostics[0].severity, "warning")

    def test_formatter_leaves_a_database_connection_byte_for_byte(self) -> None:
        raw = DATABASE_CONNECTION.encode("utf-8")
        document = xojo_lint.TextDocument(DATABASE_CONNECTION, False, raw)
        path = Path("Inventory.xojo_database_connection")
        formatted = xojo_lint.format_document(
            path, document, xojo_lint.FormatOptions()
        )
        # The `1` after the region kind is the format version, not metadata the
        # formatter may drop.
        self.assertIn(b"#tag DatabaseConnection 1\n", formatted)
        self.assertEqual(formatted, raw)

    def test_lowercase_ios_launch_screen_is_a_known_spelling(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "LaunchScreen.xojo_code"
            path.write_text(
                "#tag iOSLaunchScreen\n"
                "Begin iosView LaunchScreen\n"
                "   Begin iOSLabel Title\n"
                "   End\n"
                "End\n"
                "#tag EndiOSLaunchScreen\n",
                encoding="utf-8",
            )
            self.assertEqual(self.validate(path, warn_unknown=True), [])

    def test_unknown_project_type_warns_without_failing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            web2 = root / "Web2.xojo_project"
            web2.write_text(
                "Type=Web2\nRBProjectVersion=2026.021\n", encoding="utf-8"
            )
            self.assertEqual(self.validate(web2), [])

            unknown = root / "Future.xojo_project"
            unknown.write_text(
                "Type=Frobnicate\nRBProjectVersion=2026.021\n", encoding="utf-8"
            )
            diagnostics = self.validate(unknown)
            self.assertEqual([item.code for item in diagnostics], ["XJP104"])
            self.assertEqual(diagnostics[0].severity, "warning")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["check", str(unknown)]), 0)

    def test_uistate_accepts_an_integer_record(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "State.xojo_uistate"
            path.write_bytes(b"TestInt " + struct.pack(">I", 42))
            self.assertEqual(self.validate(path), [])

    def test_library_checks_metadata_and_embedded_api(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Example.xojo_library"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("Example/LibraryInfo.json", json.dumps({"name": "Example"}))
                archive.writestr(
                    "Example/API/Thing.xojo_code",
                    "#tag Class\nProtected Class Thing\n#tag EndClass\n",
                )
            self.assertEqual(self.validate(path), [])

    def test_formatter_repairs_serialized_indentation_and_is_idempotent(self) -> None:
        source = (
            "#TAG Class\r\n"
            "Protected Class Thing\r\n"
            "#TAG Method\r\n"
            "Sub Run()\r\n"
            "End Sub\r\n"
            "#TAG EndMethod\r\n"
            "#TAG EndClass\r\n"
        )
        document = xojo_lint.TextDocument(source, False, source.encode("utf-8"))
        options = xojo_lint.FormatOptions()
        path = Path("Thing.xojo_code")
        first = xojo_lint.format_document(path, document, options)
        expected = (
            "#tag Class\r\n"
            "Protected Class Thing\r\n"
            "\t#tag Method\r\n"
            "\t\tSub Run()\r\n"
            "\t\tEnd Sub\r\n"
            "\t#tag EndMethod\r\n"
            "\r\n"
            "\r\n"
            "#tag EndClass\r\n"
        ).encode("utf-8")
        self.assertEqual(first, expected)
        second_document = xojo_lint.TextDocument(
            expected.decode("utf-8"), False, expected
        )
        self.assertEqual(
            xojo_lint.format_document(path, second_document, options), expected
        )

    def test_missing_final_newline_is_a_notice_that_never_fails(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Trailing.xojo_code"
            path.write_bytes(b"#tag Class\nProtected Class Trailing\n#tag EndClass")

            diagnostics = self.validate(path)
            self.assertEqual([item.code for item in diagnostics], ["XJC201"])
            self.assertEqual(diagnostics[0].severity, "notice")

            reported = io.StringIO()
            with redirect_stdout(reported), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["check", str(path)]), 0)
            self.assertIn("XJC201", reported.getvalue())

            hidden = io.StringIO()
            with redirect_stdout(hidden), redirect_stderr(io.StringIO()):
                self.assertEqual(
                    xojo_lint.main(["check", "--no-notices", str(path)]), 0
                )
            self.assertEqual(hidden.getvalue(), "")

    def test_formatter_adds_a_missing_final_newline_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Trailing.xojo_code"
            source = b"#tag Class\r\nProtected Class Trailing\r\n#tag EndClass"
            path.write_bytes(source)

            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["format", "--check", str(path)]), 1)
                self.assertEqual(
                    xojo_lint.main(
                        ["format", "--final-newline", "preserve", "--check", str(path)]
                    ),
                    0,
                )
                self.assertEqual(xojo_lint.main(["format", str(path)]), 0)
            # The appended line break matches the file's own endings.
            self.assertTrue(path.read_bytes().endswith(b"#tag EndClass\r\n"))
            self.assertEqual(self.validate(path), [])

            empty = Path(folder) / "Placeholder.xojo_code"
            empty.write_bytes(b"")
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["format", "--check", str(empty)]), 0)
            self.assertEqual(empty.read_bytes(), b"")

    def test_scripts_keep_their_missing_final_newline_unless_forced(self) -> None:
        # Most IDE-written .xojo_script files carry no final line break, so the
        # default must not fight the IDE; an explicit flag still applies.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Build.xojo_script"
            source = b'print "***DONE***"'
            path.write_bytes(source)

            # The notice must not promise a repair the formatter will not make.
            self.assertEqual(self.validate(path), [])

            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["format", "--check", str(path)]), 0)
                self.assertEqual(xojo_lint.main(["format", str(path)]), 0)
            self.assertEqual(path.read_bytes(), source)

            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(
                    xojo_lint.main(
                        ["format", "--final-newline", "add", str(path)]
                    ),
                    0,
                )
            self.assertEqual(path.read_bytes(), source + b"\n")

    def test_manifest_values_keep_their_trailing_whitespace(self) -> None:
        # A manifest value runs to end of line, so the space a user typed into
        # the Inspector's Copyright field is data, not serialization slack.
        source = (
            "Type=Desktop\n"
            "RBProjectVersion=2026.021\n"
            "LongVersion=Example Inc. 2026 - \n"
            "DebuggerCommandLine=/tmp/Sample.xojo_binary_project \n"
        )
        self.assertEqual(xojo_lint.format_manifest(source), source)
        document = xojo_lint.TextDocument(source, False, source.encode("utf-8"))
        self.assertEqual(
            xojo_lint.format_document(
                Path("Example.xojo_project"), document, xojo_lint.FormatOptions()
            ),
            source.encode("utf-8"),
        )

    def test_formatter_splits_only_on_real_line_endings(self) -> None:
        # str.splitlines would split on the form feed and U+2028 inside the
        # note body and rewrite content; the formatter must not.
        source = (
            "#tag Class\n"
            "Protected Class Thing\n"
            "\t#tag Note, Name = Oddities\n"
            "\t\tpage one\x0cpage two and line break\n"
            "\t#tag EndNote\n"
            "#tag EndClass\n"
        )
        document = xojo_lint.TextDocument(source, False, source.encode("utf-8"))
        path = Path("Thing.xojo_code")
        formatted = xojo_lint.format_document(path, document, xojo_lint.FormatOptions())
        self.assertIn("page one\x0cpage two and line break".encode("utf-8"), formatted)
        forced = xojo_lint.format_document(
            path, document, xojo_lint.FormatOptions(line_ending="lf")
        )
        self.assertIn("page one\x0cpage two and line break".encode("utf-8"), forced)

    def test_final_newline_matches_cr_only_files(self) -> None:
        source = b"#tag Class\rProtected Class CrOnly\r#tag EndClass"
        document = xojo_lint.TextDocument(source.decode(), False, source)
        formatted = xojo_lint.format_document(
            Path("CrOnly.xojo_code"), document, xojo_lint.FormatOptions()
        )
        self.assertTrue(formatted.endswith(b"#tag EndClass\r"))

    def test_xml_project_is_a_recognized_opaque_format(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Old.xojo_xml_project"
            path.write_text("<?xml version='1.0'?><RBProject/>", encoding="utf-8")
            self.assertEqual(self.validate(path), [])
            diagnostics = self.validate(path, warn_unknown=True)
            self.assertEqual([item.code for item in diagnostics], ["XJC102"])

    def test_cli_exit_statuses_support_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Hook.xojo_code"
            path.write_text(
                "#tag Class\nProtected Class Hook\n#tag EndClass\n",
                encoding="utf-8",
            )
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["check", str(path)]), 0)
                self.assertEqual(
                    xojo_lint.main(["format", "--check", str(path)]), 0
                )

    def test_help_uses_the_shared_documentation_tool_style(self) -> None:
        root_output = io.StringIO()
        with redirect_stdout(root_output):
            self.assertEqual(xojo_lint.main([]), 0)
        root_help = root_output.getvalue()
        self.assertIn("  USAGE\n", root_help)
        self.assertIn("  COMMANDS\n", root_help)
        self.assertIn("  EXAMPLES\n", root_help)
        self.assertIn("for details on a command.", root_help)
        self.assertTrue(root_help.endswith("\n\n"))

        check_output = io.StringIO()
        with redirect_stdout(check_output):
            with self.assertRaises(SystemExit) as raised:
                xojo_lint.main(["check", "--help"])
        self.assertEqual(raised.exception.code, 0)
        check_help = check_output.getvalue()
        self.assertIn("  ARGUMENTS\n", check_help)
        self.assertIn("  FLAGS\n", check_help)
        self.assertIn("--all", check_help)
        self.assertNotIn("-Wall", check_help)

        error_output = io.StringIO()
        with redirect_stderr(error_output):
            with self.assertRaises(SystemExit) as raised:
                xojo_lint.main(["format", "--check", "--diff"])
        self.assertEqual(raised.exception.code, 64)
        rendered_error = error_output.getvalue()
        self.assertIn("  error:", rendered_error)
        self.assertIn("  USAGE\n", rendered_error)
        self.assertIn("format --help", rendered_error)

    @unittest.skipUnless(os.name == "posix", "POSIX file modes required")
    def test_formatter_write_preserves_permissions_without_leftovers(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Trailing.xojo_code"
            path.write_bytes(b"#tag Class\nProtected Class Trailing\n#tag EndClass")
            os.chmod(path, 0o600)
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["format", str(path)]), 0)
            self.assertTrue(path.read_bytes().endswith(b"#tag EndClass\n"))
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual(list(Path(folder).glob("*.part")), [])

    @unittest.skipUnless(os.name == "posix", "POSIX file modes required")
    def test_formatter_fails_closed_on_a_read_only_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Trailing.xojo_code"
            source = b"#tag Class\nProtected Class Trailing\n#tag EndClass"
            path.write_bytes(source)
            os.chmod(path, 0o444)
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["format", str(path)]), 1)
            self.assertIn("XJF002", output.getvalue())
            self.assertEqual(path.read_bytes(), source)
            self.assertEqual(list(Path(folder).glob("*.part")), [])

    @unittest.skipUnless(os.name == "posix", "symbolic links required")
    def test_formatter_writes_through_a_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            real = root / "Real.xojo_code"
            real.write_bytes(b"#tag Class\nProtected Class Real\n#tag EndClass")
            link = root / "Link.xojo_code"
            link.symlink_to(real.name)
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["format", str(link)]), 0)
            self.assertTrue(link.is_symlink())
            self.assertTrue(real.read_bytes().endswith(b"#tag EndClass\n"))

    def test_all_enables_every_optional_check_but_not_failure_policy(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Future.xojo_new_container").write_bytes(b"opaque")
            (root / "Example.xojo_project").write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.021\n"
                "Picture=Logo;missing.png;&h1;&h0;false;0;&h0\n",
                encoding="utf-8",
            )

            default_output = io.StringIO()
            with redirect_stdout(default_output), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["check", str(root)]), 0)
            self.assertEqual(default_output.getvalue(), "")

            all_output = io.StringIO()
            with redirect_stdout(all_output), redirect_stderr(io.StringIO()):
                self.assertEqual(
                    xojo_lint.main(["check", "--all", str(root)]),
                    0,
                )
            self.assertIn("XJC103", all_output.getvalue())
            self.assertIn("XJP103", all_output.getvalue())

            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(
                    xojo_lint.main(
                        ["check", "--all", "--warnings-as-errors", str(root)]
                    ),
                    1,
                )


def method(declaration: str) -> str:
    closer = "End " + ("Function" if "Function " in declaration else "Sub")
    return (
        "\t#tag Method, Flags = &h0\n"
        f"\t\t{declaration}\n"
        f"\t\t{closer}\n"
        "\t#tag EndMethod\n"
    )


def stored(name: str) -> str:
    return f"\t#tag Property, Flags = &h0\n\t\t{name} As Integer\n\t#tag EndProperty\n"


def computed(name: str) -> str:
    return (
        "\t#tag ComputedProperty, Flags = &h0\n"
        "\t\t#tag Getter\n"
        "\t\t\tGet\n"
        "\t\t\t  Return 1\n"
        "\t\t\tEnd Get\n"
        "\t\t#tag EndGetter\n"
        f"\t\t{name} As Integer\n"
        "\t#tag EndComputedProperty\n"
    )


def note(name: str) -> str:
    return f"\t#tag Note, Name = {name}\n\t\tzebra first\n\t\t\n\t\talpha\n\t#tag EndNote\n"


def constant(name: str) -> str:
    return (
        f"\t#tag Constant, Name = {name}, Type = Double, Dynamic = False, "
        'Default = \\"1", Scope = Public\n'
        "\t#tag EndConstant\n"
    )


VIEW_BEHAVIOR = "\t#tag ViewBehavior\n\t#tag EndViewBehavior\n"


def code_class(*sections: list[str]) -> str:
    """A class whose sections are separated the way the format separates them."""
    body = "\n\n".join("\n".join(section) for section in sections)
    # A class closes on two blank lines unless ViewBehavior is its last item.
    closing = "" if sections[-1][-1].startswith("\t#tag ViewBehavior") else "\n\n"
    return (
        f"#tag Class\nProtected Class Thing\n{body}{closing}End Class\n#tag EndClass\n"
    )


def declarations(text: str) -> list[str]:
    """The declaration lines of a file's methods, in file order."""
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip().startswith(("Sub ", "Function ", "Private Sub ", "Declare "))
    ]


class LayoutTests(unittest.TestCase):
    def layout(self, text: str) -> tuple[str, list[str]]:
        """Format the text, and check the properties every format must keep."""
        formatted, issues = xojo_lint.plan_layout(text)
        again, remaining = xojo_lint.plan_layout(formatted)
        self.assertEqual(again, formatted, "format is not idempotent")
        self.assertEqual(remaining, [], "check is not clean after format")
        self.assertEqual(
            sorted(line for line in formatted.splitlines() if line.strip()),
            sorted(line for line in text.splitlines() if line.strip()),
            "format changed a line's content",
        )
        return formatted, [issue.code for issue in issues]

    def assert_untouched(self, text: str) -> None:
        self.assertEqual(self.layout(text), (text, []))

    def test_names_sort_without_case_and_underscore_follows_letters(self) -> None:
        names = [
            "ExecuteJavascriptXC",
            "ExecuteJavascript_Result",
            "MakeObjectFromClassMethod",
            "m_blackColor",
            "zeta",
        ]
        wanted = code_class([method(f"Sub {name}()") for name in names])
        self.assert_untouched(wanted)
        found = code_class([method(f"Sub {name}()") for name in reversed(names)])
        formatted, codes = self.layout(found)
        self.assertEqual(formatted, wanted)
        self.assertEqual(set(codes), {"XJT103"})

    def test_a_misplaced_item_is_named_with_the_item_it_follows(self) -> None:
        found = code_class([method("Sub Beta()"), method("Sub Gamma()"), method("Sub Alpha()")])
        issues = xojo_lint.plan_layout(found)[1]
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].line, 13)
        self.assertEqual(
            issues[0].message,
            "Method Alpha is out of order; it belongs first in its section",
        )
        found = code_class([method("Sub Alpha()"), method("Sub Gamma()"), method("Sub Beta()")])
        self.assertEqual(
            xojo_lint.plan_layout(found)[1][0].message,
            "Method Beta is out of order; it belongs after Method Alpha",
        )

    def test_stored_and_computed_properties_are_one_section(self) -> None:
        wanted = code_class([stored("Alpha"), computed("Beta"), stored("Gamma")])
        self.assert_untouched(wanted)
        found = code_class([stored("Gamma"), stored("Alpha"), computed("Beta")])
        self.assertEqual(self.layout(found), (wanted, ["XJT103", "XJT103"]))

    def test_a_delegate_and_a_declare_sort_among_the_methods(self) -> None:
        delegate = (
            "\t#tag DelegateDeclaration, Flags = &h0\n"
            "\t\tDelegate Sub Beta()\n"
            "\t#tag EndDelegateDeclaration\n"
        )
        external = (
            "\t#tag ExternalMethod, Flags = &h0\n"
            '\t\tDeclare Sub Delta Lib "c" ()\n'
            "\t#tag EndExternalMethod\n"
        )
        wanted = code_class(
            [method("Sub Alpha()"), delegate, method("Sub Charlie()"), external]
        )
        self.assert_untouched(wanted)
        found = code_class(
            [external, method("Sub Charlie()"), delegate, method("Sub Alpha()")]
        )
        self.assertEqual(self.layout(found)[0], wanted)

    def test_overloads_sort_by_parameter_type_one_parameter_at_a_time(self) -> None:
        wanted = [
            # A passing modifier that opens the list joins the type; Optional
            # and ParamArray never do.
            "Sub Find(value As Boolean)",
            "Sub Find(ByRef value As Integer)",
            "Sub Find(ByRef value As Variant)",
            "Sub Find(value As Color)",
            "Sub Find(value As Double)",
            "Sub Find(extends value As Timer)",
            "Sub Find(value As Integer, other As String)",
            "Sub Find(Optional flag As Integer, Optional other As WebView)",
            # An array precedes a scalar of its type, and a list precedes a
            # longer one that starts the same.
            "Sub Find(values() As String)",
            "Sub Find(value as string)",
            "Private Sub Find(value As String, a As Integer, b As Integer)",
            "Sub Find(ParamArray values As Variant)",
        ]
        self.assert_untouched(code_class([method(line) for line in wanted]))
        found = code_class([method(line) for line in reversed(wanted)])
        formatted, codes = self.layout(found)
        self.assertEqual(declarations(formatted), wanted)
        self.assertEqual(set(codes), {"XJT103"})
        self.assertIn(
            "Method `Sub Find(value As Boolean)` is out of order; "
            "it belongs first in its section",
            [issue.message for issue in xojo_lint.plan_layout(found)[1]],
        )

    def test_tied_overloads_sort_by_return_type_as_text(self) -> None:
        for wanted in (
            ["Sub Convert()", "Function Convert() As Double", "Function Convert() As Int64"],
            # Without regard to case.
            ["Function Size() As alpha", "Function Size() As Zeta"],
            # A scalar return precedes an array return, unlike a parameter.
            ["Function Rows() As String", "Function Rows() As String()"],
            # An Assigns marker on a later parameter does not hold a pair back.
            [
                "Sub Value(key As String, Assigns value As Variant)",
                "Function Value(key As String, fallback As Variant) As Variant",
            ],
        ):
            with self.subTest(wanted=wanted):
                self.assert_untouched(code_class([method(line) for line in wanted]))
                found = code_class([method(line) for line in reversed(wanted)])
                self.assertEqual(declarations(self.layout(found)[0]), wanted)

    def test_overloads_compare_their_parameter_lists_as_one_string(self) -> None:
        declare = 'Declare Sub Look Lib "c" ({})'
        for wanted in (
            # A default is part of the key, its value included.
            ["Sub Run(value As Integer = 0)", "Sub Run(value As Integer)"],
            ["Sub Run(value As Integer = 1)", "Sub Run(value As Integer = 2)"],
            ['Sub Run(value As String = "")', "Sub Run(values() As String)"],
            [
                "Sub Run(first As Integer, second As Double = 1.0, third As Boolean = True)",
                "Sub Run(first As Integer, second As Double)",
            ],
            ['Sub Run(title As String = "a, b=c", flag As Boolean)', "Sub Run(title As Variant)"],
            # Assigns joins the type only as the first word of the list.
            ["Sub Run(Assigns value As Variant)", "Sub Run(value As Boolean)"],
            ["Sub Run(Assigns value As Variant)", "Sub Run(value As Color)"],
            ["Sub Run(key As String, value As Boolean)", "Sub Run(key As String, Assigns value As Variant)"],
            # A passing modifier after the first parameter is no part of the key.
            ["Sub Run(first As Integer, second As Color)", "Sub Run(first As Integer, ByRef second As Variant)"],
            ["Sub Run(first As Integer, ByRef second As Auto)", "Sub Run(first As Integer, second As Boolean)"],
            ["Sub Run(first As Integer, second As Color)", "Sub Run(first As Integer, ByVal second As Variant)"],
            # Only the first modifier word of the first parameter counts.
            [
                "Sub Run(Extends value As Int64, extra As Integer)",
                "Sub Run(Extends ByRef value As Int64, extra As String)",
            ],
            # An external method follows the same rule.
            [declare.format("handle As Ptr, value As CString"), declare.format("handle As Ptr, ByRef value As UInt32")],
        ):
            with self.subTest(wanted=wanted):
                items = [
                    method(line).replace("Method", "ExternalMethod").replace("\t\tEnd Sub\n", "")
                    if line.startswith("Declare")
                    else method(line)
                    for line in wanted
                ]
                self.assert_untouched(code_class(items))
                formatted, codes = self.layout(code_class(list(reversed(items))))
                self.assertEqual(formatted, code_class(items))
                self.assertEqual(codes, ["XJT103"])

    def test_overloads_that_truly_tie_stay_as_found(self) -> None:
        for group in (
            ["Sub Fill(data() As Pair)", "Sub Fill(ParamArray data() As Pair)"],
            ["Sub Fill(ParamArray data() As Pair)", "Sub Fill(data() As Pair)"],
            ["Function Size(a As Integer) As Integer", "Function Size(b As integer) As INTEGER"],
            # A parameter list that cannot be read holds its whole group.
            ["Sub Odd(value)", "Sub Odd(Assigns value As Variant)"],
        ):
            with self.subTest(group=group):
                self.assert_untouched(code_class([method(line) for line in group]))

    def test_a_tied_group_still_takes_its_place_by_name(self) -> None:
        group = ["Sub Fill(ParamArray data() As Pair)", "Sub Fill(data() As Pair)"]
        found = code_class([method(line) for line in group + ["Sub Alpha()"]])
        self.assertEqual(
            declarations(self.layout(found)[0]), ["Sub Alpha()"] + group
        )

    def test_notes_sort_by_name_and_keep_their_bodies(self) -> None:
        wanted = code_class([method("Sub Run()")], [note("About"), note("history"), note("License")])
        self.assert_untouched(wanted)
        found = code_class([method("Sub Run()")], [note("License"), note("history"), note("About")])
        self.assertEqual(self.layout(found), (wanted, ["XJT103", "XJT103"]))

    def test_an_escaped_comma_in_a_note_name_sorts_as_a_comma(self) -> None:
        names = ["Read me", r"Read\x2C me", "Read1", r"Setup\x2C Linux", r"Setup\x2C Mac"]
        wanted = code_class([note(name) for name in names])
        self.assert_untouched(wanted)
        found = code_class([note(name) for name in reversed(names)])
        self.assertEqual(self.layout(found)[0], wanted)

    def test_every_named_kind_sorts_within_its_own_section(self) -> None:
        def tagged(kind: str, name: str) -> str:
            return f"\t#tag {kind}, Name = {name}, Flags = &h0\n\t\tB\n\t\tA\n\t#tag End{kind}\n"

        def body(kind: str, declaration: str) -> str:
            closer = kind.split(",")[0]
            return f"\t#tag {kind}\n\t\t{declaration}\n\t#tag End{closer}\n"

        sections = [
            [body("Event", "Sub Closing()"), body("Event", "Sub Opening()")],
            [body("MenuHandler", "Function EditCopy() As Boolean Handles EditCopy.Action"),
             body("MenuHandler", "Function FileOpen() As Boolean Handles FileOpen.Action")],
            [body("Hook, Flags = &h0", "Event Changed()"),
             body("Hook, Flags = &h0", "Event Saved(ok As Boolean)")],
            [constant("kAlpha"), constant("kBeta")],
            [tagged("Structure", "Point"), tagged("Structure", "Rect")],
            [tagged("Enum", "Colors"), tagged("Enum", "Shapes")],
        ]
        wanted = code_class(*sections)
        self.assert_untouched(wanted)
        found = code_class(*[list(reversed(section)) for section in sections])
        formatted, codes = self.layout(found)
        self.assertEqual(formatted, wanted)
        self.assertEqual(codes, ["XJT103"] * len(sections))

    def test_sections_stand_in_the_formats_order(self) -> None:
        def tagged(kind: str, name: str) -> str:
            return f"\t#tag {kind}, Name = {name}, Flags = &h0\n\t\tA\n\t#tag End{kind}\n"

        def body(kind: str, declaration: str) -> str:
            closer = kind.split(",")[0]
            return f"\t#tag {kind}\n\t\t{declaration}\n\t#tag End{closer}\n"

        using = "\t#tag Using, Name = {}\n\t#tag EndUsing\n"
        sections = [
            [body("Event", "Sub Opening()")],
            [body("MenuHandler", "Function EditCopy() As Boolean Handles EditCopy.Action")],
            [method("Sub Run()")],
            [body("Hook, Flags = &h0", "Event Changed()")],
            [note("About")],
            [stored("Value")],
            [constant("kOne")],
            [tagged("Structure", "Point")],
            [tagged("Enum", "Colors")],
            [using.format("Alpha"), using.format("Zed")],
            [VIEW_BEHAVIOR],
        ]
        # One blank line, not two, stands between an enumeration and Using.
        wanted = code_class(*sections).replace("EndEnum\n\n\n", "EndEnum\n\n")
        self.assert_untouched(wanted)
        formatted, codes = self.layout(code_class(*reversed(sections)))
        self.assertEqual(formatted, wanted)
        self.assertEqual(codes.count("XJT105"), len(sections) - 1)

        found = code_class([stored("Value")], [method("Sub Run()")], [VIEW_BEHAVIOR])
        self.assertEqual(
            [issue.message for issue in xojo_lint.plan_layout(found)[1]],
            ["the method section is out of order; it belongs first in its code region"],
        )
        found = code_class([method("Sub Run()")], [constant("kOne")], [stored("Value")])
        self.assertEqual(
            [(issue.line, issue.message) for issue in xojo_lint.plan_layout(found)[1]],
            [(13, "the property section is out of order; it belongs after the method section")],
        )

    def test_using_follows_enumerations_on_one_blank_line(self) -> None:
        def tagged(kind: str, name: str) -> str:
            return f"\t#tag {kind}, Name = {name}, Flags = &h0\n\t\tA\n\t#tag End{kind}\n"

        using = "\t#tag Using, Name = Zed\n\t#tag EndUsing\n"
        structure = tagged("Structure", "Point")
        enum = tagged("Enum", "Colors")
        prefix = "#tag Class\nProtected Class Thing\n"
        wanted = prefix + structure + "\n\n" + enum + "\n" + using + "\n\nEnd Class\n#tag EndClass\n"
        self.assert_untouched(wanted)
        for order in ([using, structure, enum], [structure, using, enum]):
            with self.subTest(order=order):
                found = code_class(*[[item] for item in order])
                self.assertEqual(self.layout(found)[0], wanted)
        self.assertEqual(self.layout(wanted.replace(enum + "\n", enum + "\n\n"))[1], ["XJF101"])
        # Two blank lines after anything else.
        self.assert_untouched(code_class([structure], [using]))
        self.assert_untouched(code_class([constant("kOne")], [using]))

    def test_using_clauses_sort_by_name(self) -> None:
        using = "\t#tag Using, Name = {}\n\t#tag EndUsing\n"
        wanted = code_class([using.format(name) for name in ("Alpha", "middle", "Utilities")])
        self.assert_untouched(wanted)
        found = code_class([using.format(name) for name in ("middle", "Utilities", "Alpha")])
        formatted, codes = self.layout(found)
        self.assertEqual(formatted, wanted)
        self.assertEqual(codes, ["XJT103"])

    def test_a_new_section_at_the_end_moves_to_its_place(self) -> None:
        wanted = code_class([method("Sub Run()")], [stored("Value")], [VIEW_BEHAVIOR])
        appended = code_class([stored("Value")], [VIEW_BEHAVIOR]).replace(
            "End Class", method("Sub Run()") + "End Class"
        )
        self.assertEqual(self.layout(appended)[0], wanted)

    def test_blank_lines_are_one_within_a_section_and_two_between(self) -> None:
        wanted = code_class(
            [method("Sub Alpha()"), method("Sub Beta()")], [stored("Value")], [VIEW_BEHAVIOR]
        )
        found = wanted.replace(
            "EndMethod\n\n\t#tag Method", "EndMethod\n\t#tag Method"
        ).replace("EndMethod\n\n\n", "EndMethod\n\t\n\n\n").replace(
            "EndProperty\n\n\n", "EndProperty\n\n"
        )
        formatted, codes = self.layout(found)
        self.assertEqual(formatted, wanted)
        self.assertEqual(codes, ["XJF101"] * 3)
        messages = [issue.message for issue in xojo_lint.plan_layout(found)[1]]
        self.assertEqual(
            messages,
            [
                "expected 1 blank line before Method Beta (same section), found 0",
                "expected 2 blank lines before Property Value (new section), found 3",
                "expected 2 blank lines before ViewBehavior (new section), found 1",
            ],
        )

    def test_inserted_blank_lines_use_the_files_line_ending(self) -> None:
        for ending in ("\r\n", "\r"):
            wanted = code_class(
                [method("Sub Alpha()"), method("Sub Beta()")], [stored("Value")]
            ).replace("\n", ending)
            found = wanted.replace(ending + ending, ending)
            self.assertEqual(xojo_lint.plan_layout(found)[0], wanted)

    def test_an_item_apart_from_its_section_rejoins_it(self) -> None:
        wanted = code_class(
            [method("Sub Alpha()"), method("Sub Beta()"), method("Sub Gamma()")],
            [stored("Value")],
            [VIEW_BEHAVIOR],
        )
        found = code_class(
            [method("Sub Alpha()"), method("Sub Gamma()")],
            [stored("Value")],
            [VIEW_BEHAVIOR],
            [method("Sub Beta()")],
        )
        formatted, codes = self.layout(found)
        self.assertEqual(formatted, wanted)
        self.assertEqual(codes, ["XJT104"])
        self.assertEqual(
            xojo_lint.plan_layout(found)[1][0].message,
            "Method Beta stands apart from the other method items; "
            "it belongs after Method Alpha",
        )

    def test_a_code_region_closes_on_two_blank_lines_or_none(self) -> None:
        wanted = code_class([method("Sub Alpha()"), method("Sub Beta()")])
        self.assertTrue(wanted.endswith("#tag EndMethod\n\n\nEnd Class\n#tag EndClass\n"))
        # A method appended below the closing blank lines.
        appended = code_class([method("Sub Beta()")]).replace(
            "End Class", method("Sub Alpha()") + "End Class"
        )
        formatted, codes = self.layout(appended)
        self.assertEqual(formatted, wanted)
        self.assertEqual(sorted(codes), ["XJF101", "XJF101", "XJT103"])
        self.assertIn(
            "expected 2 blank lines after Method Alpha (end of the code region), found 0",
            [issue.message for issue in xojo_lint.plan_layout(appended)[1]],
        )
        with_view = code_class([method("Sub Alpha()")], [VIEW_BEHAVIOR])
        self.assert_untouched(with_view)
        padded = with_view.replace("End Class", "\n\nEnd Class")
        self.assertEqual(self.layout(padded), (with_view, ["XJF101"]))

    def test_a_window_code_region_keeps_its_closing_blank_lines(self) -> None:
        def window(items: str) -> str:
            return (
                "#tag DesktopWindow\nBegin DesktopWindow Window1\nEnd\n"
                "#tag EndDesktopWindow\n\n#tag WindowCode\n"
                + items
                + "#tag EndWindowCode\n\n"
            )

        wanted = window(method("Sub Alpha()") + "\n" + method("Sub Beta()") + "\n\n")
        self.assert_untouched(wanted)
        self.assert_untouched(window(""))
        appended = window(method("Sub Beta()") + "\n\n" + method("Sub Alpha()"))
        self.assertEqual(self.layout(appended)[0], wanted)

    def test_an_item_beside_related_code_returns_to_its_section(self) -> None:
        wanted = code_class(
            [method("Sub Alpha()"), method("Sub Beta()"), method("Sub Gamma()")],
            [stored("Count"), stored("Other"), stored("Value")],
        )
        # A property between two methods: the larger groups are the sections.
        between = code_class(
            [method("Sub Alpha()")],
            [stored("Count")],
            [method("Sub Beta()"), method("Sub Gamma()")],
            [stored("Other"), stored("Value")],
        )
        formatted, codes = self.layout(between)
        self.assertEqual(formatted, wanted)
        self.assertEqual(codes, ["XJT104", "XJT104"])
        self.assertEqual(
            sorted(issue.message for issue in xojo_lint.plan_layout(between)[1]),
            [
                "Method Alpha stands apart from the other method items; "
                "it belongs first in that section",
                "Property Count stands apart from the other property items; "
                "it belongs first in that section",
            ],
        )
        # A property ahead of the methods does not pull its section up there.
        ahead = code_class(
            [stored("Value")],
            [method("Sub Alpha()"), method("Sub Beta()"), method("Sub Gamma()")],
            [stored("Count"), stored("Other")],
        )
        self.assertEqual(
            self.layout(ahead),
            (
                code_class(
                    [method("Sub Alpha()"), method("Sub Beta()"), method("Sub Gamma()")],
                    [stored("Count"), stored("Other"), stored("Value")],
                ),
                ["XJT104"],
            ),
        )

    def test_nothing_moves_past_a_line_the_model_does_not_know(self) -> None:
        unknown = code_class([method("Sub Beta()")]).replace(
            "End Class", "\t// stray\n" + method("Sub Alpha()") + "\n\nEnd Class"
        )
        self.assert_untouched(unknown)
        future = "\t#tag FutureItem\n\t#tag EndFutureItem\n"
        self.assert_untouched(
            code_class([method("Sub Beta()"), future, method("Sub Alpha()")])
        )
        unreadable = code_class([method("Sub Beta()"), method("Mystery"), method("Sub Alpha()")])
        self.assert_untouched(unreadable)

    def test_item_interiors_are_never_reordered(self) -> None:
        enum = (
            "\t#tag Enum, Name = Colors, Flags = &h0\n"
            "\t\tRed\n\t\tGreen\n\t\tBlue\n"
            "\t#tag EndEnum\n"
        )
        view = (
            "\t#tag ViewBehavior\n"
            "\t\t#tag ViewProperty\n\t\t\tName=\"Name\"\n\t\t#tag EndViewProperty\n"
            "\t\t#tag ViewProperty\n\t\t\tName=\"Index\"\n\t\t#tag EndViewProperty\n"
            "\t#tag EndViewBehavior\n"
        )
        body = method("Sub Run()").replace(
            "\t\tEnd Sub\n", "\t\t  Var b As Integer\n\n\n\t\t  Var a As Integer\n\t\tEnd Sub\n"
        )
        self.assert_untouched(code_class([body], [enum], [view]))

    def test_control_event_handlers_keep_their_order(self) -> None:
        def event(name: str) -> str:
            return f"\t#tag Event\n\t\tSub {name}()\n\t\tEnd Sub\n\t#tag EndEvent\n"

        window = (
            "#tag DesktopWindow\n"
            "Begin DesktopWindow Window1\n"
            "   Height          =   400\n"
            "   Width           =   600\n"
            "End\n"
            "#tag EndDesktopWindow\n"
            "\n"
            "#tag WindowCode\n"
            + event("Closing") + "\n" + event("Opening") + "\n\n"
            "#tag EndWindowCode\n"
            "\n"
            "#tag Events Button1\n"
            + event("Pressed") + event("Opening") + event("Closing")
            + "#tag EndEvents\n"
        )
        self.assert_untouched(window)
        swapped = window.replace(
            event("Closing") + "\n" + event("Opening"),
            event("Opening") + "\n" + event("Closing"),
        )
        self.assertEqual(self.layout(swapped), (window, ["XJT103"]))

    def test_designer_properties_sort_within_their_own_block(self) -> None:
        wanted = (
            "#tag MobileScreen\n"
            "Begin MobileScreen Screen1\n"
            "   BackgroundColor =   \n"
            "   Compatibility   =   \"\"\n"
            "   Device = 7\n"
            "   HasNavigationBar=   True\n"
            "   _mName          =   \"\"\n"
            "   Begin iOSLabel Label1\n"
            "      AccessibilityHint=   \"\"\n"
            "      AutoLayout      =   Label1, 9, <Parent>, 9, False, +1.00, 1, 1, 0, , True\n"
            "      AutoLayout      =   Label1, 7, , 0, False, +1.00, 1, 1, 100, , True\n"
            "      AutoLayout      =   Label1, 3, <Parent>, 3, False, +1.00, 1, 1, 40, , True\n"
            "      Height          =   30\n"
            "      LockedInPosition=   False\n"
            "      Width           =   100.0\n"
            "   End\n"
            "End\n"
            "#tag EndMobileScreen\n"
        )
        self.assert_untouched(wanted)
        lines = wanted.splitlines(keepends=True)
        # Root: _mName first. Label: Width, then the constraint rows, last.
        found = "".join(
            [lines[0], lines[1], lines[6], *lines[2:6], lines[7], lines[8]]
            + [lines[14], lines[12], lines[13]]
            + lines[9:12]
            + lines[15:]
        )
        formatted, codes = self.layout(found)
        self.assertEqual(formatted, wanted)
        self.assertEqual(set(codes), {"XJB101"})
        self.assertIn(
            "property BackgroundColor is out of order; it belongs first in its block",
            [issue.message for issue in xojo_lint.plan_layout(found)[1]],
        )

    def test_a_report_band_keeps_type_ahead_of_the_rest(self) -> None:
        report = (
            "#tag Report\n"
            "Begin Report NameReport\n"
            "   Compatibility   =   \"\"\n"
            "   Units           =   0\n"
            "   Width           =   8.5\n"
            "   Begin  PageHeader\n"
            "      Type            =   1\n"
            "      Height          =   0.93\n"
            "      Begin ReportLabel Label1\n"
            "         Bold            =   True\n"
            "         Type            =   0\n"
            "         Width           =   1.88\n"
            "      End\n"
            "   End\n"
            "End\n"
            "#tag EndReport\n"
        )
        self.assert_untouched(report)
        # Compatibility has no place of its own: it sorts by name.
        self.assertEqual(
            self.layout(report.replace("   Units  ", "   Alpha  "))[1], ["XJB101"]
        )
        # A band whose Type is not first is not one this model can place.
        lines = report.splitlines(keepends=True)
        self.assert_untouched("".join(lines[:6] + [lines[7], lines[6]] + lines[8:]))
        misplaced = "".join(lines[:9] + [lines[11], lines[9], lines[10]] + lines[12:])
        self.assertEqual(self.layout(misplaced), (report, ["XJB101", "XJB101"]))

    def test_fixed_sequence_designer_families_are_not_sorted(self) -> None:
        samples = {
            "Toolbar1.xojo_toolbar": (
                "#tag DesktopToolbar\n"
                "Begin DesktopToolbar Toolbar1\n"
                "Inherits DesktopToolbar\n"
                "\tStyle = 0\n"
                "\tBegin DesktopToolbarButton NewButton\n"
                "\t\tCaption = \"New\"\n"
                "\t\tTooltip = \"Create\"\n"
                "\t\tButtonStyle = 0\n"
                "\t\tSymbol = \"\"\n"
                "\t\tIcon = 204128255\n"
                "\tEnd\n"
                "End\n"
                "#tag EndDesktopToolbar\n"
            ),
            "MainMenuBar.xojo_menu": (
                "#tag Menu\n"
                "Begin Menu MainMenuBar\n"
                "   Begin DesktopMenuItem FileMenu\n"
                "      SpecialMenu = 0\n"
                "      Index = -2147483648\n"
                "      Text = \"&File\"\n"
                "      AutoEnabled = True\n"
                "   End\n"
                "End\n"
                "#tag EndMenu\n"
            ),
            "Build Automation.xojo_code": (
                "#tag BuildAutomation\n"
                "\t\t\tBegin BuildStepList Linux\n"
                "\t\t\t\tBegin CopyFilesBuildStep CopyFiles\n"
                "\t\t\t\t\tAppliesTo = 0\n"
                "\t\t\t\t\tDestination = 1\n"
                "\t\t\t\t\tSubdirectory = \n"
                "\t\t\t\t\tFolderItem = Li4vWg==\n"
                "\t\t\t\t\tFolderItem = Li4vQQ==\n"
                "\t\t\t\tEnd\n"
                "\t\t\tEnd\n"
                "#tag EndBuildAutomation\n"
            ),
            "iPhoneLayout.xojo_code": (
                "#tag IOSLayout\n"
                "Begin iOSLayout iPhoneLayout\n"
                "   Begin ScreenContent\n"
                "      ItemName        =   \"\"\n"
                "      Target          =   1\n"
                "      Icon            =   0\n"
                "   End ScreenContent\n"
                "End\n"
                "#tag EndIOSLayout\n"
            ),
            "Database.xojo_database_connection": DATABASE_CONNECTION,
        }
        for name, text in samples.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                self.assert_untouched(text)
                path = Path(folder) / name
                path.write_text(text, encoding="utf-8")
                self.assertEqual(
                    xojo_lint.validate_file(path, warn_unknown=True, check_paths=False),
                    [],
                )

    def test_a_block_with_an_unknown_line_or_late_property_stays_as_found(self) -> None:
        window = (
            "#tag Window\n"
            "Begin Window Window1\n"
            "   Width           =   600\n"
            "   {}\n"
            "   Height          =   400\n"
            "   BeginSegmented SegmentedControl Segments\n"
            "      Width           =   80\n"
            "      Enabled         =   True\n"
            "   End\n"
            "End\n"
            "#tag EndWindow\n"
        )
        fixed_child = window.replace(
            "      Width           =   80\n      Enabled         =   True\n",
            "      Enabled         =   True\n      Width           =   80\n",
        )
        # The unreadable root is left alone; its readable child is still sorted.
        for stray in ("Inherits Something", "", "#tag Future"):
            with self.subTest(stray=stray):
                self.assertEqual(
                    xojo_lint.plan_layout(window.format(stray))[0],
                    fixed_child.format(stray),
                )
        late = fixed_child.replace("   {}\n", "").replace(
            "   End\nEnd\n", "   End\n   Alpha           =   1\nEnd\n"
        )
        self.assert_untouched(late)

    def test_check_and_format_agree_through_the_command_line(self) -> None:
        found = code_class(
            [method("Sub Beta()"), method("Sub Alpha()")], [stored("Value")]
        ).replace("EndMethod\n\n\n", "EndMethod\n")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "Thing.xojo_code"
            path.write_text(found, encoding="utf-8")
            codes = [
                item.code
                for item in xojo_lint.validate_file(
                    path, warn_unknown=True, check_paths=False
                )
            ]
            self.assertEqual(sorted(codes), ["XJF101", "XJT103"])
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(xojo_lint.main(["check", str(path)]), 0)
                self.assertEqual(
                    xojo_lint.main(["check", "--warnings-as-errors", str(path)]), 1
                )
                self.assertEqual(xojo_lint.main(["format", "--check", str(path)]), 1)
                self.assertEqual(xojo_lint.main(["format", str(path)]), 0)
                self.assertEqual(
                    xojo_lint.main(["check", "--warnings-as-errors", str(path)]), 0
                )
            self.assertEqual(
                path.read_text(encoding="utf-8"),
                code_class([method("Sub Alpha()"), method("Sub Beta()")], [stored("Value")]),
            )

    def test_unbalanced_tags_are_reported_once_and_never_reordered(self) -> None:
        broken = code_class([method("Sub Beta()"), method("Sub Alpha()")]).replace(
            "\t#tag EndMethod\n\n\nEnd Class", "End Class"
        )
        self.assertNotEqual(broken, code_class([method("Sub Beta()"), method("Sub Alpha()")]))
        self.assertEqual(xojo_lint.plan_layout(broken), (broken, []))

    def test_format_leaves_ide_written_projects_byte_for_byte(self) -> None:
        projects = SCRIPTS.parent.parent / "xojo" / "references" / "projects"
        if not projects.is_dir():
            self.skipTest("the xojo skill's starter projects are not beside this skill")
        options = xojo_lint.FormatOptions()
        checked = 0
        for path in sorted(projects.rglob("*")):
            if xojo_lint.extension_for(path) not in xojo_lint.TEXT_EXTENSIONS:
                continue
            document, _ = xojo_lint.read_text_document(path)
            with self.subTest(path=path.name):
                self.assertEqual(
                    xojo_lint.format_document(path, document, options), document.raw
                )
                self.assertEqual(
                    xojo_lint.validate_file(path, warn_unknown=True, check_paths=True),
                    [],
                )
            checked += 1
        self.assertGreater(checked, 20)


@unittest.skipUnless(shutil.which("git"), "git is required for hook tests")
class PreCommitHookTests(unittest.TestCase):
    """The sample hook lints staged content, not the working tree."""

    VALID = "#tag Class\nProtected Class Hook\n#tag EndClass\n"
    INVALID = "#tag Class\n\t#tag Method\n\t#tag EndProperty\n#tag EndClass\n"

    def git(self, root: Path, *args: str) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["XOJO_LINT"] = str(SCRIPTS / "xojo_lint.py")
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        env["GIT_CONFIG_SYSTEM"] = os.devnull
        # A GIT_DIR (or friend) exported by the caller would override cwd
        # discovery and point every command at the caller's real repository.
        for name in (
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_COMMON_DIR",
            "GIT_OBJECT_DIRECTORY",
        ):
            env.pop(name, None)
        return subprocess.run(
            ["git", *args],
            cwd=str(root),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def init_repo(self, root: Path) -> None:
        for args in (
            ("init", "--quiet"),
            ("config", "user.name", "Tester"),
            ("config", "user.email", "tester@example.invalid"),
        ):
            completed = self.git(root, *args)
            self.assertEqual(completed.returncode, 0, completed.stderr)
        hook = root / ".git" / "hooks" / "pre-commit"
        shutil.copy(SCRIPTS / "pre-commit.sample", hook)
        hook.chmod(0o755)

    def commit(self, root: Path) -> subprocess.CompletedProcess:
        return self.git(root, "commit", "--quiet", "-m", "test")

    def test_invalid_staged_content_blocks_despite_a_fixed_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.init_repo(root)
            (root / "App.xojo_code").write_text(self.INVALID, encoding="utf-8")
            self.git(root, "add", "App.xojo_code")
            (root / "App.xojo_code").write_text(self.VALID, encoding="utf-8")
            completed = self.commit(root)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("XJT002", completed.stdout + completed.stderr)

    def test_valid_staged_content_passes_despite_a_broken_worktree(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.init_repo(root)
            nested = root / "Sources" / "App.xojo_code"
            nested.parent.mkdir()
            nested.write_text(self.VALID, encoding="utf-8")
            self.git(root, "add", "Sources/App.xojo_code")
            nested.write_text(self.INVALID, encoding="utf-8")
            completed = self.commit(root)
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_a_leading_dash_filename_is_linted_not_parsed_as_a_flag(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.init_repo(root)
            (root / "-evil.xojo_code").write_text(self.VALID, encoding="utf-8")
            self.git(root, "add", "--", "-evil.xojo_code")
            completed = self.commit(root)
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_a_staged_file_deleted_from_the_worktree_still_passes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.init_repo(root)
            (root / "App.xojo_code").write_text(self.VALID, encoding="utf-8")
            self.git(root, "add", "App.xojo_code")
            (root / "App.xojo_code").unlink()
            completed = self.commit(root)
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_a_staged_manifest_finds_its_unchanged_companions(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.init_repo(root)
            (root / "App.xojo_code").write_text(self.VALID, encoding="utf-8")
            # The non-xojo asset proves the whole index is materialized for
            # the lint, not only the .xojo_* files the manifest sits among.
            (root / "logo.png").write_bytes(b"png bytes")
            manifest = root / "Example.xojo_project"
            manifest.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.020\n"
                "Class=Hook;App.xojo_code;&h1;&h0;false\n"
                "Picture=logo;logo.png;&h2;&h0;false\n",
                encoding="utf-8",
            )
            self.git(root, "add", "App.xojo_code", "logo.png", "Example.xojo_project")
            completed = self.commit(root)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            manifest.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.021\n"
                "Class=Hook;App.xojo_code;&h1;&h0;false\n"
                "Picture=logo;logo.png;&h2;&h0;false\n",
                encoding="utf-8",
            )
            self.git(root, "add", "Example.xojo_project")
            completed = self.commit(root)
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_a_manifest_companion_inside_a_submodule_commits_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            dependency = base / "dependency"
            dependency.mkdir()
            for args in (
                ("init", "--quiet"),
                ("config", "user.name", "Tester"),
                ("config", "user.email", "tester@example.invalid"),
            ):
                completed = self.git(dependency, *args)
                self.assertEqual(completed.returncode, 0, completed.stderr)
            (dependency / "Thing.xojo_code").write_text(self.VALID, encoding="utf-8")
            self.git(dependency, "add", "Thing.xojo_code")
            completed = self.git(dependency, "commit", "--quiet", "-m", "dep")
            self.assertEqual(completed.returncode, 0, completed.stderr)

            root = base / "super"
            root.mkdir()
            self.init_repo(root)
            # Submodule content is absent from the superproject's index, so
            # this only passes if the hook copies the submodule's worktree.
            completed = self.git(
                root,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                "--quiet",
                dependency.as_uri(),
                "Dependency",
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            manifest = root / "Example.xojo_project"
            manifest.write_text(
                "Type=Desktop\n"
                "RBProjectVersion=2026.021\n"
                "Class=Thing;Dependency/Thing.xojo_code;&h1;&h0;false\n",
                encoding="utf-8",
            )
            self.git(root, "add", "Example.xojo_project")
            completed = self.commit(root)
            self.assertEqual(
                completed.returncode, 0, completed.stdout + completed.stderr
            )

    def test_format_divergence_blocks_with_the_restage_hint(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.init_repo(root)
            (root / "App.xojo_code").write_bytes(
                b"#tag Class\nProtected Class Hook\n#tag EndClass"
            )
            self.git(root, "add", "App.xojo_code")
            completed = self.commit(root)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn("format", completed.stderr)
            self.assertIn("commit again", completed.stderr)


if __name__ == "__main__":
    unittest.main()
