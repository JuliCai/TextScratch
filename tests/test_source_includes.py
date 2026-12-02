import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

from textscratch.diagnostics import DiagnosticContext
from textscratch.project_io import convert_folder_to_sb3
from textscratch.source_includes import IncludeError, load_source
from textscratch.text_to_blocks import code_to_blocks


class IncludeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.entry = self.root / "Sprites/One/code.scratchblocks"

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def source(self, content):
        self.write("Sprites/One/code.scratchblocks", content)
        return load_source(str(self.entry), str(self.root))

    def compile(self, content, context=None):
        self.write("Sprites/One/code.scratchblocks", content)
        return code_to_blocks(str(self.entry), {}, {}, {}, {}, {}, context,
                              project_root=str(self.root))

    def test_existing_project_without_scripts(self):
        blocks = self.compile("when green flag clicked\nsay [hello]")
        self.assertEqual(len(blocks), 2)
        self.assertFalse((self.root / "scripts").exists())

    def test_nested_paths_are_always_scripts_relative(self):
        self.write("scripts/physics.scratchblocks", "#include coolness/yay/no\nsay [physics]")
        self.write("scripts/coolness/yay/no.scratchblocks", "#include shared helpers\nsay [nested]")
        self.write("scripts/shared helpers.scratchblocks", "say [shared]")
        content = self.source("#include physics\nsay [entry]").content
        self.assertEqual([line for line in content.splitlines() if line],
                         ["say [entry]", "say [physics]", "say [nested]", "say [shared]"])

    def test_cycles_diamond_duplicates_and_aliases(self):
        self.write("scripts/a.scratchblocks", "#include common\nsay [a]\n#include b")
        self.write("scripts/b.scratchblocks", "#include a\n#include ./common.scratchblocks\nsay [b]")
        self.write("scripts/common.scratchblocks", "say [common]")
        text = self.source("#include a\n#include b\n#include common").content
        self.assertEqual([line for line in text.splitlines() if line],
                         ["say [a]", "say [common]", "say [b]"])

    def test_forward_and_mutual_procedure_calls_share_one_target(self):
        self.write("scripts/a.scratchblocks", "#include b\ndefine alpha #norefresh\nbeta")
        self.write("scripts/b.scratchblocks", "#include a\ndefine beta #norefresh\nalpha")
        context = DiagnosticContext("One")
        blocks = self.compile("when green flag clicked\nalpha\n\n#include a", context)
        self.assertFalse(context.has_errors(), str(context.diagnostics))
        self.assertEqual(sum(b["opcode"] == "procedures_definition" for b in blocks.values()), 2)
        self.assertEqual(sum(b["opcode"] == "procedures_call" for b in blocks.values()), 3)
        self.assertTrue(all(b["mutation"]["warp"] == "true" for b in blocks.values()
                            if b["opcode"] == "procedures_prototype"))

    def test_comments_literals_and_trailing_directive_comment(self):
        self.write("scripts/a.scratchblocks", "say [included]")
        text = self.source("// #include absent\nsay [#include absent]\n  #include a // explanation").content
        self.assertIn("// #include absent", text)
        self.assertIn("say [#include absent]", text)
        self.assertIn("say [included]", text)

    def test_unreferenced_files_are_not_compiled(self):
        self.write("scripts/unused.scratchblocks", "#include missing\ninvalid block")
        self.assertIn("say [ok]", self.source("say [ok]").content)

    def test_file_boundaries_without_final_newlines(self):
        self.write("scripts/a.scratchblocks", "say [a]")
        blocks = self.compile("say [root]\n#include a")
        self.assertEqual(sum(b["topLevel"] for b in blocks.values()), 2)

    def test_errors_report_included_filename_and_original_line(self):
        self.write("scripts/nested/bad.scratchblocks", "// heading\n\nnot_a_block")
        context = DiagnosticContext("One")
        self.compile("// heading\n#include nested/bad", context)
        error = context.get_errors()[0]
        self.assertEqual(error.source_path, "scripts/nested/bad.scratchblocks")
        self.assertEqual(error.line, 3)
        self.assertIn("scripts/nested/bad.scratchblocks", str(error))

    def test_missing_includes_report_the_directive_location(self):
        self.write("scripts/a.scratchblocks", "// heading\n#include missing")
        with self.assertRaisesRegex(IncludeError, r"scripts/a.scratchblocks:2:.*not found"):
            self.source("#include a")

    def test_rejects_external_absolute_drive_unc_and_parent_paths(self):
        for name in ["/tmp/script", "C:/users/example/downloads/script", "C:script",
                     "\\\\server\\share\\script", "../escape", "x/../../escape", "x/../ok",
                     "x\\..\\escape", "file:stream", "", "x//y"]:
            with self.subTest(name=name), self.assertRaises(IncludeError):
                self.source("#include " + name)

    def test_windows_separators_and_canonical_case_dedup(self):
        self.write("scripts/folder/a.scratchblocks", "say [one]")
        text = self.source("#include folder\\a\n#include folder/./a.scratchblocks").content
        self.assertEqual(text.count("say [one]"), 1)
        if __import__('os').name == 'nt':
            text = self.source("#include folder/a\n#include FOLDER/A").content
            self.assertEqual(text.count("say [one]"), 1)

    def test_symlinks_cannot_escape_scripts(self):
        outside = self.write("private/escape.scratchblocks", "say [private]").parent
        scripts = self.root / "scripts"
        scripts.mkdir()
        self.link_directory(scripts / "external", outside)
        with self.assertRaisesRegex(IncludeError, "escapes scripts"):
            self.source("#include external/escape")

    def link_directory(self, link, target):
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            if os.name != 'nt':
                raise
            # Junctions need no elevated symlink privilege on Windows.
            subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                           check=True, capture_output=True)
        def cleanup():
            try:
                link.rmdir()
            except FileNotFoundError:
                pass
        self.addCleanup(cleanup)

    def test_scripts_folder_itself_cannot_link_outside_project(self):
        with tempfile.TemporaryDirectory() as outside:
            Path(outside, "a.scratchblocks").write_text("say [outside]", encoding="utf-8")
            link = self.root / "scripts"
            self.link_directory(link, Path(outside))
            with self.assertRaisesRegex(IncludeError, "escapes scripts"):
                self.source("#include a")
            # Remove the junction before its external temporary target is cleaned.
            link.rmdir()

    def test_deep_chain_does_not_use_python_recursion(self):
        for n in range(1050):
            self.write(f"scripts/f{n}.scratchblocks", f"#include f{n+1}" if n < 1049 else "say [end]")
        self.assertIn("say [end]", self.source("#include f0").content)

    def test_direct_compiler_requires_project_root_for_includes(self):
        self.write("Sprites/One/code.scratchblocks", "#include a")
        with self.assertRaisesRegex(IncludeError, "requires project_root"):
            code_to_blocks(str(self.entry), {}, {}, {}, {}, {})

    def test_stage_and_two_sprites_each_get_shared_code_once(self):
        shared = "define shared #norefresh\nset [answer v] to [42]"
        self.write("scripts/shared.scratchblocks", shared)
        self.write("variables.json", json.dumps({"variables": [{"name": "answer", "id": "answer"}]}))
        for target in ["Stage", "Sprites/One", "Sprites/Two"]:
            self.write(target + "/code.scratchblocks", "#include shared\n#include shared\nwhen green flag clicked\nshared")
        output = self.root / "out.sb3"
        with contextlib.redirect_stdout(io.StringIO()):
            convert_folder_to_sb3(str(self.root), str(output))
        with zipfile.ZipFile(output) as archive:
            project = json.loads(archive.read("project.json"))
        self.assertEqual(len(project["targets"]), 3)
        for target in project["targets"]:
            self.assertEqual(sum(b["opcode"] == "procedures_definition" for b in target["blocks"].values()), 1)

    def test_invalid_include_fails_build_without_replacing_output(self):
        self.write("Stage/code.scratchblocks", "#include missing")
        output = self.write("out.sb3", "existing artifact")
        with self.assertRaises(IncludeError):
            convert_folder_to_sb3(str(self.root), str(output))
        self.assertEqual(output.read_text(), "existing artifact")


if __name__ == "__main__":
    unittest.main()
