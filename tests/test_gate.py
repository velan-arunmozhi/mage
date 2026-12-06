"""The drift gate: exit codes a CI job relies on, and the shipped gate templates."""

from pathlib import Path
import re
import unittest

from helpers import MageCase, SERVICE

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
SHIPPED = ["pre-commit.yaml", "mage-check.yml"]


class GateExitCodeTests(MageCase):
    def test_clean_repo_passes_both_gate_commands(self):
        self.setup_service()
        self.assertEqual(self.mage("validate").code, 0)
        self.assertEqual(self.mage("status", "--strict").code, 0)

    def test_stale_claim_from_an_agentless_commit_fails_the_gate(self):
        self.setup_service()
        self.write("service.py", SERVICE.replace("import db", "import database"))
        self.commit("hand edit, no agent")
        self.assertEqual(self.mage("validate").code, 0)
        self.assertEqual(self.mage("status", "--strict").code, 1)

    def test_malformed_model_exits_two(self):
        self.setup_service()
        self.write(".mage/structural.json", "{not json")
        self.assertEqual(self.mage("validate").code, 2)
        self.assertEqual(self.mage("status", "--strict").code, 2)

    def test_repo_without_mage_dir_is_not_a_pass(self):
        (self.repo / ".mage").rmdir()
        self.assertEqual(self.mage("validate").code, 2)
        self.assertEqual(self.mage("status", "--strict").code, 2)


class TemplateTests(MageCase):
    def test_templates_exist_with_enable_note_at_top(self):
        for name in SHIPPED:
            text = (TEMPLATES / name).read_text()
            self.assertTrue(text.startswith("#"), name)
            self.assertIn("How to enable", text.split("\n\n")[0], name)

    def test_templates_invoke_real_commands(self):
        # `mage render --check` is deliberately excluded: it ships with Phase 3
        # and appears in the templates only as a commented-out line.
        for name in SHIPPED:
            text = (TEMPLATES / name).read_text()
            commands = {m.group(1) for m in re.finditer(r"mage (status|validate)\b", text)}
            self.assertEqual(commands, {"status", "validate"}, name)
            self.assertIn("mage status --strict", text, name)
            for cmd in commands:
                self.assertEqual(self.mage(cmd, "--help").code, 0, (name, cmd))


if __name__ == "__main__":
    unittest.main()
