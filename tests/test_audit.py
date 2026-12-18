"""mage audit --sample N: random current claims handed to an agent for re-verification."""

import unittest

from helpers import MageCase


class AuditTests(MageCase):
    def setup_many(self, count=6):
        self.write("service.py", "\n".join("line %d" % i for i in range(1, count + 1)) + "\n")
        self.commit()
        claims = [self.claim("c%d" % i, [self.anchor("service.py:%d-%d" % (i, i))]) for i in range(1, count + 1)]
        self.write_model(claims)
        self.write_manifest()

    def ids(self, out):
        return [c["claim"]["id"] for c in out.json["sample"]]

    def test_sample_has_requested_size_and_claim_evidence_and_location(self):
        self.setup_many()
        out = self.mage("audit", "--sample", "3", "--seed", "1")
        self.assertEqual(out.code, 0, out.stdout)
        self.assertEqual(len(out.json["sample"]), 3)
        item = out.json["sample"][0]
        cid = item["claim"]["id"]
        n = cid[1:]
        self.assertEqual(item["claim"]["body"]["meaning"], cid + " body")
        self.assertEqual(item["evidence"], [{"path": "service.py", "start_line": int(n), "end_line": int(n),
                                             "snippet": "line " + n}])

    def test_same_seed_same_sample_and_seed_is_reported(self):
        self.setup_many(20)
        a = self.mage("audit", "--sample", "5", "--seed", "7")
        b = self.mage("audit", "--sample", "5", "--seed", "7")
        self.assertEqual(self.ids(a), self.ids(b))
        self.assertEqual(a.json["seed"], 7)
        others = {tuple(self.ids(self.mage("audit", "--sample", "5", "--seed", str(s)))) for s in range(2, 5)}
        self.assertGreater(len(others | {tuple(self.ids(a))}), 1)
        self.assertIsInstance(self.mage("audit", "--sample", "1").json["seed"], int)

    def test_only_current_claims_are_sampled(self):
        self.setup_many(4)
        claims = self.read_claims()
        for cid, status in (("c1", "stale"), ("c2", "broken"), ("c3", "retired")):
            claims[cid]["status"] = status
        self.write_model(list(claims.values()))
        out = self.mage("audit", "--sample", "10", "--seed", "1")
        self.assertEqual(self.ids(out), ["c4"])
        self.assertEqual(out.json["available"], 1)

    def test_sample_larger_than_population_returns_all(self):
        self.setup_many(3)
        self.assertEqual(sorted(self.ids(self.mage("audit", "--sample", "50"))), ["c1", "c2", "c3"])

    def test_bad_arguments_and_malformed_models_exit_two(self):
        self.setup_many(2)
        self.assertEqual(self.mage("audit", "--sample", "-1").code, 2)
        self.assertEqual(self.mage("audit").code, 2)
        self.write(".mage/structural.json", "{")
        self.assertEqual(self.mage("audit", "--sample", "1").code, 2)


if __name__ == "__main__":
    unittest.main()
