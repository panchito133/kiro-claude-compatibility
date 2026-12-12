"""Regression tests for the bugs found in the 2026-12 code review (install.py and migrate_claude.py)."""
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(KIT / "tests"))
import migrate_claude as mc  # noqa: E402
from test_migrate_claude import make_project, run  # noqa: E402

BEGIN, END = mc.MEM_BEGIN, mc.MEM_END


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root, self.mem = base / "proj", base / "mem"
        self.root.mkdir()
        make_project(self.root)
        self.mem.mkdir()
        (self.mem / "fb.md").write_text("---\nname: fb\nmetadata:\n  type: feedback\n---\nPlain text.\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def go(self, *extra):
        return run(self.root, "--memory-dir", self.mem, *extra)

    def agents(self):
        return (self.root / "AGENTS.md").read_text(encoding="utf-8")


class MigrateFixes(Base):
    def test_yaml_list_tools_keep_read_only(self):
        out, _ = mc.convert_agent("---\nname: a\ntools:\n  - Read\n  - Grep\n---\nB\n", "a")
        self.assertIn('tools: ["read"]', out)

    def test_broken_end_marker_never_deletes_user_text(self):
        self.go("--apply")
        (self.root / "AGENTS.md").write_text(self.agents().replace(END, "") + "\nMY TAIL\n", encoding="utf-8")
        for _ in range(2):
            r = self.go("--apply")
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MY TAIL", self.agents())
        self.assertEqual(self.agents().count(BEGIN), 1)
        self.assertIn("markers are damaged", r.stdout)

    def test_undo_with_broken_markers_does_not_crash(self):
        (self.root / "AGENTS.md").write_text("# Mine\n", encoding="utf-8")  # user's own: undo edits it in place
        self.go("--apply")
        (self.root / "AGENTS.md").write_text(self.agents().replace(END, ""), encoding="utf-8")
        r = self.go("--undo", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_second_undo_keeps_first_trash(self):
        self.go("--apply")
        self.go("--undo", "--apply")
        self.go("--apply")
        self.go("--undo", "--apply")
        trash = self.root / ".kiro" / "kcc" / "undo-trash"
        self.assertEqual(len([d for d in trash.iterdir() if d.is_dir()]), 2)

    def test_second_apply_no_false_merge_warning(self):
        (self.root / "CLAUDE.md").write_text("# Rules\n- Hi\n", encoding="utf-8")
        self.go("--apply")
        r = self.go("--apply")
        self.assertNotIn("both exist with their own content", r.stdout)

    def test_mcp_json_not_an_object(self):
        for bad in ("[]", '{"mcpServers": null}'):
            (self.root / ".mcp.json").write_text(bad, encoding="utf-8")
            r = run(self.root)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("mcpServers", r.stdout)

    def test_bom_files_are_read(self):
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"bom": {"command": "x"}}}), encoding="utf-8-sig")
        r = run(self.root)
        self.assertIn("mcp bom", r.stdout)

    def test_manifest_written_even_if_a_step_crashes(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        (self.mem / "arrow.md").write_text("---\nname: A → B 中\nmetadata:\n  type: user\n---\nx\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(KIT / "migrate_claude.py"), str(self.root), "--memory-dir", str(self.mem),
                            "--apply"], capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.root / mc.MANIFEST).exists())

    def test_note_named_index_does_not_clobber_index(self):
        (self.mem / "INDEX.md").write_text("---\nname: idx\nmetadata:\n  type: project\n---\nmy note\n", encoding="utf-8")
        self.go("--apply")
        d = self.root / ".kiro" / "kcc" / "memory"
        self.assertIn("Index of project notes", (d / "INDEX.md").read_text(encoding="utf-8"))
        self.assertIn("my note", (d / "index-note.md").read_text(encoding="utf-8"))


class InstallBackups(unittest.TestCase):
    def test_install_then_uninstall_same_day_keeps_user_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = dict(os.environ, USERPROFILE=str(home), HOME=str(home))
            steer = home / ".kiro" / "steering"
            steer.mkdir(parents=True)
            (steer / "kcc-00-claude-way.md").write_text("USER ORIGINAL", encoding="utf-8")
            for extra in ([], ["--uninstall"]):
                r = subprocess.run([sys.executable, str(KIT / "install.py"), "--apply", *extra],
                                   capture_output=True, text=True, encoding="utf-8", env=env)
                self.assertEqual(r.returncode, 0, r.stderr)
            backups = list((home / ".kiro" / "kcc" / "backup").rglob("kcc-00-claude-way*.md"))
            self.assertEqual(len(backups), 2)
            self.assertIn("USER ORIGINAL", [b.read_text(encoding="utf-8") for b in backups])


if __name__ == "__main__":
    unittest.main()
