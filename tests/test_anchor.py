import hashlib
import unittest

from helpers import MageCase


class AnchorTests(MageCase):
    def test_emits_evidence_with_whitespace_normalized_hash(self):
        self.write("a.py", "x = 1\n\tdef  f(a,   b):\n        return a\n")
        out = self.mage("anchor", "a.py:2-3")
        self.assertEqual(out.code, 0)
        # independent expectation: whitespace runs collapse to one space, ends stripped
        expected = hashlib.sha256(b"def f(a, b): return a").hexdigest()
        self.assertEqual(out.json, {"path": "a.py", "start_line": 2, "end_line": 3,
                                    "snippet_hash": expected})

    def test_indentation_does_not_change_hash(self):
        self.write("a.py", "if x:\n    y()\n")
        self.write("b.py", "if x:\n\t\ty()\n")
        self.assertEqual(self.anchor("a.py:1-2")["snippet_hash"],
                         self.anchor("b.py:1-2")["snippet_hash"])

    def test_symbol_option_is_recorded(self):
        self.write("a.py", "def f():\n    pass\n")
        out = self.mage("anchor", "a.py:1-2", "--symbol", "f")
        self.assertEqual(out.json["symbol"], "f")

    def test_bad_range_or_missing_file_is_malformed(self):
        self.write("a.py", "one\n")
        self.assertEqual(self.mage("anchor", "a.py:1-5").code, 2)
        self.assertEqual(self.mage("anchor", "a.py:2-1").code, 2)
        self.assertEqual(self.mage("anchor", "nope.py:1-1").code, 2)
        self.assertEqual(self.mage("anchor", "garbage").code, 2)

    def test_path_is_relative_to_repo_root_when_run_in_subdir(self):
        self.write("pkg/a.py", "one\n")
        out = self.mage("anchor", "a.py:1-1", cwd=self.repo / "pkg")
        self.assertEqual(out.json["path"], "pkg/a.py")


if __name__ == "__main__":
    unittest.main()
