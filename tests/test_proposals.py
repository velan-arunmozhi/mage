"""mage propose / accept / reject: the only way an intended claim changes."""

import json
import unittest

from helpers import MageCase

NEW_BODY = json.dumps({"source": "api", "target": "database", "meaning": "renamed package"})


class ProposalTests(MageCase):
    def setUp(self):
        super().setUp()
        self.setup_service(authority="intended")

    def propose(self, *extra, claim="api-imports-db"):
        return self.mage("propose", "--claim", claim, "--rationale", "package was renamed", *extra)

    def proposal_file(self, pid="P0001"):
        return json.loads((self.repo / (".mage/proposals/%s.json" % pid)).read_text())

    def test_propose_records_rationale_and_evidence_and_leaves_the_model_alone(self):
        before = (self.repo / ".mage/structural.json").read_text()
        out = self.propose("--body", NEW_BODY, "--evidence", "service.py:1-1")
        self.assertEqual(out.code, 0, out.stdout + out.stderr)
        self.assertEqual(out.json["proposal"]["id"], "P0001")
        record = self.proposal_file()
        self.assertEqual(record["status"], "open")
        self.assertEqual(record["claim_id"], "api-imports-db")
        self.assertEqual(record["rationale"], "package was renamed")
        self.assertEqual(record["evidence"][0]["path"], "service.py")
        self.assertEqual(record["change"]["body"]["target"], "database")
        self.assertEqual((self.repo / ".mage/structural.json").read_text(), before)

    def test_ids_are_sequential_and_listing_shows_open_ones(self):
        self.propose("--body", NEW_BODY)
        self.propose("--retire")
        self.assertEqual(self.proposal_file("P0002")["id"], "P0002")
        self.mage("reject", "P0001", "--reason", "no")
        listed = self.mage("propose", "--list")
        self.assertEqual([p["id"] for p in listed.json["proposals"]], ["P0002"])
        everything = self.mage("propose", "--list", "--all")
        self.assertEqual([p["id"] for p in everything.json["proposals"]], ["P0001", "P0002"])

    def test_status_reports_open_proposals(self):
        self.propose("--body", NEW_BODY)
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0)
        self.assertEqual(out.json["open_proposals"], ["P0001"])

    def test_propose_requires_an_intended_existing_claim_and_a_rationale(self):
        self.assertEqual(self.propose("--body", NEW_BODY, claim="nope").code, 2)
        self.assertEqual(self.mage("propose", "--claim", "api-imports-db", "--body", NEW_BODY).code, 2)
        self.assertEqual(self.mage("propose", "--claim", "api-imports-db", "--rationale", "x").code, 2)
        claims = self.read_claims()
        claims["api-imports-db"]["authority"] = "observed"
        self.write_model(list(claims.values()))
        out = self.propose("--body", NEW_BODY)
        self.assertEqual(out.code, 2)
        self.assertIn("observed", out.json["error"])

    def test_accept_applies_body_and_evidence_and_records_the_outcome(self):
        self.write("service.py", "import database\n\ndef run():\n    return 1\n")
        self.assertEqual(self.mage("status", "--json").json["claims"][0]["status"], "conflict")
        self.propose("--body", NEW_BODY, "--evidence", "service.py:1-1")
        out = self.mage("accept", "P0001", "--reason", "agreed in review")
        self.assertEqual(out.code, 0, out.stdout)
        claim = self.read_claims()["api-imports-db"]
        self.assertEqual(claim["body"]["target"], "database")
        self.assertEqual(claim["status"], "current")
        self.assertEqual(claim["authority"], "intended")
        record = self.proposal_file()
        self.assertEqual(record["status"], "accepted")
        self.assertEqual(record["resolution"]["reason"], "agreed in review")
        self.assertEqual(self.mage("status", "--json").code, 0)
        self.assertEqual(self.mage("validate").code, 0)

    def test_accept_rerenders_the_affected_view(self):
        self.propose("--body", NEW_BODY)
        self.mage("accept", "P0001")
        view = (self.repo / ".mage/structural/README.md").read_text()
        self.assertIn("renamed package", view)
        self.assertEqual(self.mage("render", "--check").code, 0)

    def test_accept_retire_marks_the_claim_retired(self):
        self.propose("--retire")
        self.assertEqual(self.mage("accept", "P0001").code, 0)
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "retired")

    def test_accept_add_creates_a_new_intended_claim(self):
        new = {"id": "api-not-db", "model": "structural", "kind": "IMPORTS",
               "body": {"source": "api", "target": "billing"}}
        out = self.mage("propose", "--add", json.dumps(new), "--rationale", "new boundary",
                        "--evidence", "service.py:1-1")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertNotIn("api-not-db", self.read_claims())
        self.assertEqual(self.mage("accept", "P0001").code, 0)
        added = self.read_claims()["api-not-db"]
        self.assertEqual((added["authority"], added["status"]), ("intended", "current"))
        self.assertEqual(added["evidence"][0]["path"], "service.py")

    def test_reject_records_reason_and_keeps_the_rule(self):
        self.propose("--body", NEW_BODY)
        before = (self.repo / ".mage/structural.json").read_text()
        self.assertEqual(self.mage("reject", "P0001").code, 2)  # a reason is required
        out = self.mage("reject", "P0001", "--reason", "rule still holds")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertEqual((self.repo / ".mage/structural.json").read_text(), before)
        record = self.proposal_file()
        self.assertEqual((record["status"], record["resolution"]["reason"]), ("rejected", "rule still holds"))

    def test_unknown_and_already_resolved_ids_exit_two(self):
        self.assertEqual(self.mage("accept", "P0042").code, 2)
        self.assertEqual(self.mage("reject", "P0042", "--reason", "x").code, 2)
        self.propose("--body", NEW_BODY)
        self.mage("reject", "P0001", "--reason", "no")
        self.assertEqual(self.mage("accept", "P0001").code, 2)
        self.assertEqual(self.mage("reject", "P0001", "--reason", "again").code, 2)

    def test_accept_that_would_make_the_model_invalid_changes_nothing(self):
        self.propose("--body", '"free text"')  # structural bodies must be objects
        before = (self.repo / ".mage/structural.json").read_text()
        self.assertEqual(self.mage("accept", "P0001").code, 2)
        self.assertEqual((self.repo / ".mage/structural.json").read_text(), before)
        self.assertEqual(self.proposal_file()["status"], "open")


class UnproposedChangeTests(MageCase):
    def setUp(self):
        super().setUp()
        self.setup_service(authority="intended")

    def edit_body(self, target):
        claims = self.read_claims()
        claims["api-imports-db"]["body"]["target"] = target
        self.write_model(list(claims.values()))

    def test_direct_edit_of_an_intended_claim_is_flagged(self):
        self.edit_body("sneaky")
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 1)
        self.assertEqual(out.json["unproposed_intended_changes"], ["api-imports-db"])

    def test_direct_retirement_is_flagged(self):
        claims = self.read_claims()
        claims["api-imports-db"]["status"] = "retired"
        self.write_model(list(claims.values()))
        self.assertEqual(self.mage("status", "--json").json["unproposed_intended_changes"], ["api-imports-db"])

    def test_change_applied_by_an_accepted_proposal_is_not_flagged(self):
        self.mage("propose", "--claim", "api-imports-db", "--rationale", "r", "--body", NEW_BODY)
        self.mage("accept", "P0001")
        out = self.mage("status", "--json")
        self.assertEqual((out.code, out.json["unproposed_intended_changes"]), (0, []))

    def test_unrelated_status_transitions_and_observed_edits_are_not_flagged(self):
        self.write("service.py", "import database\n")
        out = self.mage("status", "--json")  # intended claim goes to conflict: a finding, not an unproposed change
        self.assertEqual(out.json["unproposed_intended_changes"], [])


if __name__ == "__main__":
    unittest.main()
