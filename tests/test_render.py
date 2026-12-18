"""mage render: Markdown views generated from model.json, and --check for drift."""

import unittest

from helpers import MageCase

VIEW = ".mage/structural/README.md"


class RenderTests(MageCase):
    def test_render_writes_a_view_with_a_generated_header_and_the_claims(self):
        self.setup_service()
        out = self.mage("render")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertEqual(out.json["written"], [VIEW])
        text = (self.repo / VIEW).read_text()
        self.assertIn("generated", text.split("\n\n")[0].lower())
        self.assertIn("do not edit", text.split("\n\n")[0].lower())
        self.assertIn("api-imports-db", text)
        self.assertIn("service.py:1-1", text)

    def test_render_is_idempotent(self):
        self.setup_service()
        self.mage("render")
        first = (self.repo / VIEW).read_text()
        out = self.mage("render")
        self.assertEqual(out.json["written"], [])
        self.assertEqual((self.repo / VIEW).read_text(), first)

    def test_check_passes_after_render_and_fails_before(self):
        self.setup_service()
        before = self.mage("render", "--check")
        self.assertEqual(before.code, 1)
        self.assertEqual(before.json["outdated"], [VIEW])
        self.assertFalse((self.repo / VIEW).exists())  # --check never writes
        self.mage("render")
        self.assertEqual(self.mage("render", "--check").code, 0)

    def test_check_detects_hand_edited_view_and_changed_model(self):
        self.setup_service()
        self.mage("render")
        (self.repo / VIEW).write_text("tampered\n")
        out = self.mage("render", "--check")
        self.assertEqual((out.code, out.json["outdated"]), (1, [VIEW]))
        self.mage("render")
        claims = self.read_claims()
        claims["api-imports-db"]["body"]["target"] = "other"
        self.write_model(list(claims.values()))
        self.assertEqual(self.mage("render", "--check").code, 1)

    def test_malformed_model_exits_two(self):
        self.write(".mage/structural.json", "{nope")
        self.assertEqual(self.mage("render").code, 2)
        self.assertEqual(self.mage("render", "--check").code, 2)


if __name__ == "__main__":
    unittest.main()
