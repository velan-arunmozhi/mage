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

    def other(self, model, kind, body):
        return {**self.claim("x", [SRC], model=model), "kind": kind, "body": body}

    def assert_valid(self, model, kind, body):
        out = self.check([self.other(model, kind, body)], model)
        self.assertEqual(out.code, 0, "%s %s: %s" % (model, kind, out.stdout))

    def assert_invalid(self, model, kind, body):
        out = self.check([self.other(model, kind, body)], model)
        self.assertEqual(out.code, 2, "%s %s accepted" % (model, kind))
        self.assertTrue(any(model + ".json" in e for e in out.json["errors"]))

    def test_good_behavioral_claims_are_valid(self):
        self.assert_valid("behavioral", "STATE", {"component": "worker", "state": "Ready"})
        self.assert_valid("behavioral", "TRANSITION", {"component": "worker", "from": "Starting", "to": "Ready", "trigger": "init()"})
        self.assert_valid("behavioral", "FORBIDDEN_TRANSITION", {"component": "worker", "from": "Starting", "to": "Done"})
        self.assert_valid("behavioral", "INVARIANT", {"component": "worker", "statement": "never Done before Ready", "property_type": "safety"})

    def test_malformed_behavioral_claims_are_rejected(self):
        self.assert_invalid("behavioral", "STATE", {"component": "worker"})
        self.assert_invalid("behavioral", "TRANSITION", {"component": "worker", "from": "A", "to": "B"})
        self.assert_invalid("behavioral", "INVARIANT", {"component": "w", "statement": "s", "property_type": "nice"})
        self.assert_invalid("behavioral", "RULE", {"component": "w", "state": "A"})
        self.assert_invalid("behavioral", "STATE", "Ready")
        self.assert_invalid("behavioral", "STATE", {"component": "w", "state": "A", "colour": "red"})

    def test_good_decision_claims_are_valid(self):
        self.assert_valid("decision", "RULE", {"subject": "refund", "case": "amount <= 50", "verdict": "permit", "source": "policy.md"})
        self.assert_valid("decision", "DEFAULT", {"subject": "refund", "verdict": "forbid"})
        self.assert_valid("decision", "SITE", {"subject": "refund", "site": "api/refund.py", "consumes_model": True})
        self.assert_valid("decision", "PROPERTY", {"subject": "refund", "statement": "uncovered cases are forbidden", "property_type": "safety"})

    def test_malformed_decision_claims_are_rejected(self):
        self.assert_invalid("decision", "RULE", {"subject": "refund", "case": "x"})
        self.assert_invalid("decision", "RULE", {"subject": "refund", "case": "x", "verdict": "maybe"})
        self.assert_invalid("decision", "SITE", {"subject": "refund", "site": "s", "consumes_model": "yes"})
        self.assert_invalid("decision", "OPERATION", {"subject": "refund", "verdict": "permit"})
        self.assert_invalid("decision", "DEFAULT", "free text")

    def test_good_provenance_claims_are_valid(self):
        body = {"cause": "task/SWE-204", "actor": "coding-agent/run-132", "operation": "modify_function",
                "target": "auth.refresh_token", "mechanism": "patch", "result": "commit/a81f23",
                "timestamp": "2026-09-28T14:30:00Z", "evidence": ["test_refresh: passed"]}
        for kind in ("TASK", "DECISION", "CHANGE", "CHECK", "ARTIFACT"):
            self.assert_valid("provenance", kind, body)
        self.assert_valid("provenance", "CHANGE", {"cause": "c", "actor": "a", "operation": "o", "target": "t"})

    def test_malformed_provenance_claims_are_rejected(self):
        self.assert_invalid("provenance", "CHANGE", {"cause": "c", "actor": "a", "operation": "o"})
        self.assert_invalid("provenance", "CHANGE", {"cause": "c", "actor": "a", "operation": "o", "target": "t", "timestamp": "yesterday"})
        self.assert_invalid("provenance", "LOG", {"cause": "c", "actor": "a", "operation": "o", "target": "t"})
        self.assert_invalid("provenance", "CHANGE", {"cause": "c", "actor": "a", "operation": "o", "target": "t", "evidence": "ok"})

    def test_good_measurement_claims_are_valid(self):
        body = {"bundle": ".mage/measurement/pilot/bundle.json", "record_id": "efficiency.duration",
                "statement": "duration in seconds per run", "unit": "seconds"}
        for kind in ("DEFINITION", "REFERENCE", "COMPARISON"):
            self.assert_valid("measurement", kind, body)

    def test_malformed_measurement_claims_are_rejected(self):
        self.assert_invalid("measurement", "DEFINITION", {"bundle": "b.json", "statement": "s"})
        self.assert_invalid("measurement", "DEFINITION", {"record_id": "r", "statement": "s"})
        self.assert_invalid("measurement", "RESULT", {"bundle": "b.json", "record_id": "r", "statement": "s"})
        self.assert_invalid("measurement", "REFERENCE", "free text")

    def test_unknown_model_names_keep_free_form_claims(self):
        claim = {**self.claim("d", [SRC], model="custom"), "kind": "RULE", "body": "free text"}
        self.assertEqual(self.check([claim], "custom").code, 0)
