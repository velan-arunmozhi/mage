import unittest

from helpers import MageCase, SERVICE, git


def claim_of(out, cid):
    return next(c for c in out.json["claims"] if c["id"] == cid)


class StatusTests(MageCase):
    def test_unchanged_code_is_fresh_and_exits_zero(self):
        self.setup_service()
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertEqual(claim_of(out, "api-imports-db")["anchors"][0]["result"], "fresh")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "current")

    def test_line_shift_is_moved_and_repointed_without_status_change(self):
        self.setup_service()
        self.write("service.py", "# header\n# more\n" + SERVICE)
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0)
        self.assertEqual(claim_of(out, "api-imports-db")["anchors"][0]["result"], "moved")
        claim = self.read_claims()["api-imports-db"]
        self.assertEqual(claim["status"], "current")
        self.assertEqual((claim["evidence"][0]["start_line"], claim["evidence"][0]["end_line"]), (3, 3))
        # second run sees the repointed anchor as fresh
        again = self.mage("status", "--json")
        self.assertEqual(claim_of(again, "api-imports-db")["anchors"][0]["result"], "fresh")

    def test_whitespace_only_reformat_is_not_a_change(self):
        self.setup_service()
        self.write("service.py", SERVICE.replace("import db", "import    db  "))
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0)
        self.assertEqual(claim_of(out, "api-imports-db")["anchors"][0]["result"], "fresh")

    def test_line_edit_makes_observed_claim_stale(self):
        self.setup_service()
        self.write("service.py", SERVICE.replace("import db", "import database"))
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 1)
        self.assertEqual(claim_of(out, "api-imports-db")["anchors"][0]["result"], "changed")
        self.assertEqual(claim_of(out, "api-imports-db")["status"], "stale")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "stale")

    def test_file_deletion_makes_claim_broken(self):
        self.setup_service()
        (self.repo / "service.py").unlink()
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 1)
        self.assertEqual(claim_of(out, "api-imports-db")["anchors"][0]["result"], "broken")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "broken")

    def test_truncated_file_makes_claim_broken(self):
        self.write("service.py", SERVICE)
        self.commit()
        self.write_model([self.claim("tail", [self.anchor("service.py:4-4")])])
        self.write("service.py", "import db\n")
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 1)
        self.assertEqual(self.read_claims()["tail"]["status"], "broken")

    def test_range_partly_past_the_end_of_a_shortened_file_is_changed_not_broken(self):
        self.write("service.py", SERVICE)
        self.commit()
        self.write_model([self.claim("span", [self.anchor("service.py:3-4")])])
        self.write("service.py", "import db\n\ndef other():\n")
        self.mage("status", "--json")
        self.assertEqual(self.read_claims()["span"]["status"], "stale")

    def test_emptied_file_makes_claim_broken(self):
        self.setup_service()
        self.write("service.py", "")
        self.mage("status", "--json")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "broken")

    def test_git_rename_is_followed_as_moved_and_repointed(self):
        self.setup_service()
        git(self.repo, "mv", "service.py", "api_service.py")
        self.commit("rename")
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertEqual(claim_of(out, "api-imports-db")["anchors"][0]["result"], "moved")
        claim = self.read_claims()["api-imports-db"]
        self.assertEqual(claim["status"], "current")
        self.assertEqual(claim["evidence"][0]["path"], "api_service.py")

    def test_rename_plus_line_shift_is_moved(self):
        self.setup_service()
        git(self.repo, "mv", "service.py", "api_service.py")
        self.write("api_service.py", "# top\n" + SERVICE)
        self.commit("rename and shift")
        out = self.mage("status", "--json")
        claim = self.read_claims()["api-imports-db"]
        self.assertEqual((claim["evidence"][0]["path"], claim["evidence"][0]["start_line"]),
                         ("api_service.py", 2))
        self.assertEqual(out.code, 0)

    def test_edit_under_intended_claim_is_conflict(self):
        self.setup_service(authority="intended")
        self.write("service.py", SERVICE.replace("import db", "import database"))
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 1)
        self.assertEqual(claim_of(out, "api-imports-db")["status"], "conflict")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "conflict")

    def test_deleted_file_under_intended_claim_is_conflict(self):
        self.setup_service(authority="intended")
        (self.repo / "service.py").unlink()
        self.mage("status", "--json")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "conflict")

    def test_intended_claim_without_evidence_is_left_alone(self):
        self.write_model([self.claim("rule", [], authority="intended")])
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0)
        self.assertEqual(self.read_claims()["rule"]["status"], "current")

    def test_retired_and_proposed_claims_are_not_checked(self):
        self.write_model([self.claim("old", [{"path": "gone.py", "start_line": 1, "end_line": 1,
                                              "snippet_hash": "a" * 64}], status="retired"),
                          self.claim("prop", [{"path": "gone.py", "start_line": 1, "end_line": 1,
                                               "snippet_hash": "a" * 64}], status="proposed")])
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0)
        self.assertEqual(self.read_claims()["old"]["status"], "retired")
        self.assertEqual(self.read_claims()["prop"]["status"], "proposed")

    def test_existing_stale_claim_keeps_reporting_until_repaired(self):
        self.setup_service()
        self.write("service.py", SERVICE.replace("import db", "import database"))
        self.mage("status")
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 1)
        self.assertEqual(claim_of(out, "api-imports-db")["status"], "stale")

    def test_reverted_code_returns_stale_claim_to_current(self):
        self.setup_service()
        self.write("service.py", SERVICE.replace("import db", "import database"))
        self.mage("status")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "stale")
        self.write("service.py", SERVICE)
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "current")

    def test_restored_file_returns_broken_claim_to_current(self):
        self.setup_service()
        (self.repo / "service.py").unlink()
        self.mage("status")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "broken")
        self.write("service.py", "# top\n" + SERVICE)  # restored, text moved
        self.assertEqual(self.mage("status", "--json").code, 0)
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "current")

    def test_reverted_code_returns_conflict_claim_to_current(self):
        self.setup_service(authority="intended")
        self.write("service.py", SERVICE.replace("import db", "import database"))
        self.mage("status")
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "conflict")
        self.write("service.py", SERVICE)
        out = self.mage("status", "--json")
        self.assertEqual((out.code, out.json["unproposed_intended_changes"]), (0, []))
        self.assertEqual(self.read_claims()["api-imports-db"]["status"], "current")

    def test_multi_anchor_claim_takes_worst_result(self):
        self.write("service.py", SERVICE)
        self.write("other.py", "x = 1\n")
        self.commit()
        self.write_model([self.claim("two", [self.anchor("service.py:1-1"), self.anchor("other.py:1-1")])])
        (self.repo / "other.py").unlink()
        out = self.mage("status", "--json")
        self.assertEqual(self.read_claims()["two"]["status"], "broken")
        self.assertEqual([a["result"] for a in claim_of(out, "two")["anchors"]], ["fresh", "broken"])

    def test_verified_rev_is_updated_for_verified_claims(self):
        self.setup_service()
        self.mage("status")
        self.assertEqual(self.read_claims()["api-imports-db"]["verified_rev"], self.head())

    def test_clean_unscoped_run_records_last_verified_rev_in_manifest(self):
        import json
        self.setup_service()
        self.mage("status")
        manifest = json.loads((self.repo / ".mage/manifest.json").read_text())
        self.assertEqual(manifest["last_verified_rev"], self.head())

    def test_malformed_model_exits_two(self):
        self.write(".mage/structural.json", "{oops")
        self.assertEqual(self.mage("status", "--json").code, 2)

    def test_missing_mage_dir_exits_two(self):
        import shutil
        shutil.rmtree(self.repo / ".mage")
        self.assertEqual(self.mage("status", "--json").code, 2)

    def test_json_report_lists_coverage_and_summary(self):
        self.setup_service()
        out = self.mage("status", "--json")
        self.assertEqual(out.json["coverage"], {"structural": "built"})
        self.assertEqual(out.json["summary"]["fresh"], 1)
        self.assertEqual(out.json["rev"], self.head())

    def test_human_output_without_json_flag(self):
        self.setup_service()
        self.write("service.py", SERVICE.replace("import db", "import database"))
        out = self.mage("status")
        self.assertEqual(out.code, 1)
        self.assertIn("api-imports-db", out.stdout)
        self.assertIsNone(out.json)


class ScopingTests(MageCase):
    def setup_two_files(self):
        self.write("a.py", "import x\n")
        self.write("b.py", "import y\n")
        self.commit("base")
        self.base = self.head()
        self.write_model([self.claim("ca", [self.anchor("a.py:1-1")]),
                          self.claim("cb", [self.anchor("b.py:1-1")])])
        self.write_manifest()
        self.commit("model")

    def test_paths_limits_checks_to_claims_touching_those_paths(self):
        self.setup_two_files()
        self.write("a.py", "import changed\n")
        self.write("b.py", "import changed2\n")
        out = self.mage("status", "--json", "--paths", "a.py")
        ids = [c["id"] for c in out.json["claims"]]
        self.assertEqual(ids, ["ca"])
        self.assertEqual(self.read_claims()["ca"]["status"], "stale")
        self.assertEqual(self.read_claims()["cb"]["status"], "current")

    def test_paths_accepts_directory_prefix(self):
        self.write("pkg/a.py", "import x\n")
        self.write("other.py", "import y\n")
        self.commit()
        self.write_model([self.claim("ca", [self.anchor("pkg/a.py:1-1")]),
                          self.claim("cb", [self.anchor("other.py:1-1")])])
        out = self.mage("status", "--json", "--paths", "pkg")
        self.assertEqual([c["id"] for c in out.json["claims"]], ["ca"])

    def test_since_limits_checks_to_files_changed_since_rev(self):
        self.setup_two_files()
        self.write("b.py", "import changed\n")
        self.commit("edit b")
        out = self.mage("status", "--json", "--since", self.base)
        self.assertEqual([c["id"] for c in out.json["claims"]], ["cb"])
        self.assertEqual(out.code, 1)
        self.assertEqual(self.read_claims()["ca"]["status"], "current")

    def test_since_includes_uncommitted_changes(self):
        self.setup_two_files()
        self.write("a.py", "import changed\n")
        out = self.mage("status", "--json", "--since", "HEAD")
        self.assertEqual([c["id"] for c in out.json["claims"]], ["ca"])

    def test_since_includes_claims_anchored_on_renamed_files(self):
        self.setup_two_files()
        git(self.repo, "mv", "a.py", "a2.py")
        self.commit("rename")
        out = self.mage("status", "--json", "--since", self.base)
        self.assertEqual([c["id"] for c in out.json["claims"]], ["ca"])
        self.assertEqual(out.code, 0)

    def test_since_unknown_rev_exits_two(self):
        self.setup_two_files()
        self.assertEqual(self.mage("status", "--json", "--since", "nope").code, 2)

    def test_scoped_run_does_not_report_out_of_scope_stale_as_findings(self):
        self.setup_two_files()
        self.write("b.py", "import changed\n")
        out = self.mage("status", "--json", "--paths", "a.py")
        self.assertEqual(out.code, 0)


class StrictTests(MageCase):
    def pending_manifest(self):
        self.write_manifest({"structural": {"coverage": "built"},
                             "decision": {"coverage": "pending"}})

    def test_pending_model_is_a_finding_so_plain_status_exits_one(self):
        self.setup_service()
        self.pending_manifest()
        out = self.mage("status", "--json")
        self.assertEqual(out.code, 1)
        self.assertEqual(out.json["status"], "findings")
        self.assertEqual(out.json["pending"], ["decision"])

    def test_strict_fails_on_pending_models(self):
        self.setup_service()
        self.pending_manifest()
        self.assertEqual(self.mage("status", "--json", "--strict").code, 1)

    def test_moved_anchor_is_ok_by_default_but_strict_fails(self):
        self.setup_service()
        self.write("service.py", "# top\n" + SERVICE)
        self.assertEqual(self.mage("status", "--json").code, 0)
        self.write("service.py", "# a\n# top\n" + SERVICE)
        self.assertEqual(self.mage("status", "--json", "--strict").code, 1)

    def test_strict_passes_on_a_clean_fully_built_repo(self):
        self.setup_service()
        self.assertEqual(self.mage("status", "--json", "--strict").code, 0)


if __name__ == "__main__":
    unittest.main()
