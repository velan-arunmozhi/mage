import json
import shutil

from helpers import MageCase

MODELS = {"structural", "ownership", "behavioral", "decision", "provenance", "measurement"}


class InitTests(MageCase):
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.repo / ".mage")

    def text(self, rel):
        return (self.repo / rel).read_text()

    def test_scaffolds_mage_directory(self):
        out = self.mage("init")
        self.assertEqual(out.code, 0, out.stdout + out.stderr)
        manifest = json.loads(self.text(".mage/manifest.json"))
        self.assertEqual(manifest["mage_version"], "0.1.0")
        self.assertIsNone(manifest["last_verified_rev"])
        self.assertEqual(set(manifest["models"]), MODELS)
        self.assertTrue(all(m["coverage"] == "pending" for m in manifest["models"].values()))
        self.assertIn("mage", self.text(".mage/README.md").lower())

    def test_installs_skills(self):
        self.mage("init")
        for skill in ("mage-maintain", "structural", "ownership"):
            self.assertTrue((self.repo / ".agents/skills" / skill / "SKILL.md").is_file(), skill)
        self.assertTrue(self.text(".agents/skills/mage-maintain/SKILL.md").startswith("---\nname: mage-maintain"))

    def test_creates_agents_md_with_snippet(self):
        self.mage("init")
        text = self.text("AGENTS.md")
        self.assertIn("mage status", text)
        self.assertIn(".mage/", text)

    def test_appends_to_existing_agents_md_preserving_content(self):
        self.write("AGENTS.md", "# Project rules\n\nUse tabs.\n")
        self.mage("init")
        text = self.text("AGENTS.md")
        self.assertTrue(text.startswith("# Project rules\n\nUse tabs.\n"))
        self.assertIn("mage status", text)

    def test_appends_snippet_to_existing_claude_md_once(self):
        self.write("CLAUDE.md", "# Claude notes\n")
        out = self.mage("init")
        self.assertIn("CLAUDE.md", out.json["created"])
        text = self.text("CLAUDE.md")
        self.assertTrue(text.startswith("# Claude notes\n"))
        self.assertIn("mage status", text)
        self.mage("init")
        self.assertEqual(self.text("CLAUDE.md"), text)
        self.assertEqual(self.mage("init").json["created"], [])

    def test_never_creates_claude_md(self):
        self.mage("init")
        self.assertFalse((self.repo / "CLAUDE.md").exists())

    def test_second_run_is_idempotent_and_keeps_edits(self):
        self.mage("init")
        self.write("AGENTS.md", self.text("AGENTS.md") + "\nMy own rule.\n")
        self.write(".agents/skills/structural/SKILL.md", "my local edit\n")
        manifest = json.loads(self.text(".mage/manifest.json"))
        manifest["models"]["structural"]["coverage"] = "built"
        self.write(".mage/manifest.json", json.dumps(manifest))
        before = {p: self.text(p) for p in ("AGENTS.md", ".mage/manifest.json", ".mage/README.md")}
        out = self.mage("init")
        self.assertEqual(out.code, 0)
        for path, content in before.items():
            self.assertEqual(self.text(path), content, path)
        self.assertEqual(self.text(".agents/skills/structural/SKILL.md"), "my local edit\n")

    def test_reports_what_it_did_as_json(self):
        first = self.mage("init").json
        self.assertIn("AGENTS.md", first["created"])
        second = self.mage("init").json
        self.assertEqual(second["created"], [])

    def test_runs_from_a_subdirectory_of_a_fresh_repo(self):
        (self.repo / "src").mkdir()
        out = self.mage("init", cwd=self.repo / "src")
        self.assertEqual(out.code, 0, out.stdout + out.stderr)
        self.assertTrue((self.repo / ".mage/manifest.json").is_file())

    def test_scaffold_passes_validate_and_status_reports_pending(self):
        self.mage("init")
        self.assertEqual(self.mage("validate").code, 0)
        status = self.mage("status", "--json")
        self.assertEqual(set(status.json["pending"]), MODELS)
