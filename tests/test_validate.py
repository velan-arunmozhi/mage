import json
import unittest

from helpers import MageCase


class ValidateTests(MageCase):
    def test_good_model_is_valid(self):
        self.setup_service()
        out = self.mage("validate")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertEqual(out.json["status"], "valid")
        self.assertEqual(out.json["errors"], [])

    def test_intended_claim_may_have_empty_evidence(self):
        self.write_model([self.claim("rule", [], authority="intended")])
        self.assertEqual(self.mage("validate").code, 0)

    def test_observed_claim_with_empty_evidence_is_malformed(self):
        self.write_model([self.claim("obs", [], authority="observed")])
        out = self.mage("validate")
        self.assertEqual(out.code, 2)
        self.assertEqual(out.json["status"], "invalid")

    def test_missing_required_field_is_malformed(self):
        claim = self.claim("c", [], authority="intended")
        del claim["body"]
        self.write_model([claim])
        self.assertEqual(self.mage("validate").code, 2)

    def test_bad_enum_values_are_malformed(self):
        self.write_model([self.claim("c", [], authority="intended", status="fine")])
        self.assertEqual(self.mage("validate").code, 2)
        self.write_model([self.claim("c", [], authority="whatever")])
        self.assertEqual(self.mage("validate").code, 2)

    def test_malformed_evidence_is_malformed(self):
        ev = {"path": "a.py", "start_line": 0, "end_line": 1, "snippet_hash": "abc"}
        self.write_model([self.claim("c", [ev])])
        self.assertEqual(self.mage("validate").code, 2)

    def test_duplicate_claim_ids_are_malformed_within_and_across_models(self):
        self.write_model([self.claim("dup", [], authority="intended"),
                          self.claim("dup", [], authority="intended")])
        out = self.mage("validate")
        self.assertEqual(out.code, 2)
        self.assertTrue(any("dup" in e for e in out.json["errors"]))
        self.write_model([self.claim("dup", [], authority="intended")])
        self.write_model([self.claim("dup", [], authority="intended", model="ownership")],
                         model="ownership")
        self.assertEqual(self.mage("validate").code, 2)

    def test_claim_model_must_match_its_file(self):
        self.write_model([self.claim("c", [], authority="intended", model="ownership")])
        self.assertEqual(self.mage("validate").code, 2)

    def test_unparseable_json_is_malformed(self):
        self.write(".mage/structural.json", "{not json")
        out = self.mage("validate")
        self.assertEqual(out.code, 2)
        self.assertEqual(out.json["status"], "invalid")

    def test_inverted_line_range_is_malformed(self):
        ev = {"path": "a.py", "start_line": 5, "end_line": 2, "snippet_hash": "a" * 64}
        self.write_model([self.claim("c", [ev])])
        self.assertEqual(self.mage("validate").code, 2)

    def test_schema_documents_every_field(self):
        from helpers import SRC
        path = SRC.parent / "schemas" / "claim.schema.json"
        schema = json.loads(path.read_text())
        missing = []

        def walk(node, where):
            if isinstance(node, dict):
                for name, sub in node.get("properties", {}).items():
                    if "description" not in sub:
                        missing.append(where + "." + name)
                    walk(sub, where + "." + name)
                for name, sub in node.get("$defs", {}).items():
                    walk(sub, where + "#" + name)
                if "items" in node:
                    walk(node["items"], where + "[]")

        walk(schema, "")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
