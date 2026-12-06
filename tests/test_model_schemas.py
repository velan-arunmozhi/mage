from helpers import MageCase

SRC = {"path": "a.py", "start_line": 1, "end_line": 1, "snippet_hash": "0" * 64}


class ModelSchemaTests(MageCase):
    def check(self, claims, model):
        self.write_model(claims, model=model)
        return self.mage("validate")

    def structural(self, kind="IMPORTS", body=None):
        body = {"source": "api", "target": "db"} if body is None else body
        return {**self.claim("c", [SRC], model="structural"), "kind": kind, "body": body}

    def ownership(self, kind="OPERATION", body=None):
        body = {"resource": "lease", "statement": "release needs the current grant"} if body is None else body
        return {**self.claim("o", [SRC], model="ownership"), "kind": kind, "body": body}

    def test_every_structural_relation_kind_is_accepted(self):
        for kind in ("CONTAINS", "IMPORTS", "CALLS", "IMPLEMENTS", "READS", "WRITES",
                     "DATA_FLOW", "CONTROL_GATE", "CROSS_SERVICE"):
            out = self.check([self.structural(kind)], "structural")
            self.assertEqual(out.code, 0, kind + out.stdout)

    def test_structural_rejects_unknown_kind(self):
        out = self.check([self.structural("LIKES")], "structural")
        self.assertEqual(out.code, 2)
        self.assertTrue(any("structural.json" in e and "kind" in e for e in out.json["errors"]))

    def test_structural_body_needs_source_and_target(self):
        self.assertEqual(self.check([self.structural(body={"source": "api"})], "structural").code, 2)
        self.assertEqual(self.check([self.structural(body="api imports db")], "structural").code, 2)

    def test_structural_body_rejects_unknown_fields(self):
        body = {"source": "api", "target": "db", "colour": "red"}
        self.assertEqual(self.check([self.structural(body=body)], "structural").code, 2)

    def test_structural_body_accepts_optional_meaning(self):
        body = {"source": "api", "target": "db", "meaning": "queries via the pool"}
        self.assertEqual(self.check([self.structural(body=body)], "structural").code, 0)

    def test_good_ownership_claim_is_valid(self):
        self.assertEqual(self.check([self.ownership()], "ownership").code, 0)

    def test_ownership_rejects_structural_kind_and_bad_body(self):
        self.assertEqual(self.check([self.ownership(kind="IMPORTS")], "ownership").code, 2)
        self.assertEqual(self.check([self.ownership(body={"resource": "lease"})], "ownership").code, 2)
        self.assertEqual(self.check([self.ownership(body="free text")], "ownership").code, 2)

    def test_models_without_a_specific_schema_keep_free_form_claims(self):
        claim = {**self.claim("d", [SRC], model="decision"), "kind": "RULE", "body": "free text"}
        self.assertEqual(self.check([claim], "decision").code, 0)
