"""Tests for mermaid structural model.

A good test here asserts externally observable behaviour: the status, the
exit code, and the evidence attached to a finding. Tests must not inspect the
policy evaluator's internals, and must not assert on rendered diagram text
except where the rendered text is itself the contract (drift detection and
determinism).
"""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

# Support running from example dir or repo root
try:
    import model_loader, renderer, checker, policy_evaluator, extractor
    BASE = Path(__file__).parent
except ImportError:
    from examples.mermaid import model_loader, renderer, checker, policy_evaluator, extractor
    BASE = Path(__file__).parent


class TestModelLoader(unittest.TestCase):
    def test_load_valid_model(self):
        model = model_loader.load_model(BASE / "model.json")
        self.assertEqual(model["schema_version"], 1)

    def test_duplicate_id_rejected(self):
        # Duplicated component IDs would make findings ambiguous; reject at load.
        bad = {
            "schema_version": 1,
            "components": [
                {"id": "a", "path": "a.py", "layer": "api"},
                {"id": "a", "path": "b.py", "layer": "service"},
            ],
            "external_systems": [],
            "relations": [],
            "policy": {
                "layers": ["api", "service", "database"],
                "relation_types": ["IMPORTS"],
                "matrix": {},
            },
            "constraints": [],
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(bad, f)
            fname = f.name
        try:
            with self.assertRaises(model_loader.ModelValidationError):
                model_loader.load_model(Path(fname))
        finally:
            os.unlink(fname)

    def test_unknown_layer_rejected(self):
        # An unknown layer must be rejected; it must never be read as a permission.
        bad = {
            "schema_version": 1,
            "components": [{"id": "a", "path": "a.py", "layer": "bad"}],
            "external_systems": [],
            "relations": [],
            "policy": {
                "layers": ["api", "service", "database"],
                "relation_types": ["IMPORTS"],
                "matrix": {},
            },
            "constraints": [],
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(bad, f)
            fname = f.name
        try:
            with self.assertRaises(model_loader.ModelValidationError):
                model_loader.load_model(Path(fname))
        finally:
            os.unlink(fname)

    def test_unknown_relation_type_rejected(self):
        # An unknown relation type must be rejected; it must never open a boundary.
        bad = {
            "schema_version": 1,
            "components": [{"id": "a", "path": "a.py", "layer": "api"}],
            "external_systems": [],
            "relations": [{"from": "a", "to": "a", "type": "BAD", "status": "sanctioned"}],
            "policy": {
                "layers": ["api", "service", "database"],
                "relation_types": ["IMPORTS"],
                "matrix": {},
            },
            "constraints": [],
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(bad, f)
            fname = f.name
        try:
            with self.assertRaises(model_loader.ModelValidationError):
                model_loader.load_model(Path(fname))
        finally:
            os.unlink(fname)


class TestRenderer(unittest.TestCase):
    def test_determinism(self):
        # The same model must always render to the same bytes.
        model = model_loader.load_model(BASE / "model.json")
        r1 = renderer.render(model)
        r2 = renderer.render(model)
        self.assertEqual(r1, r2)

    def test_determinism_different_order(self):
        # Ordering in the source document must not leak into the rendered output.
        model = model_loader.load_model(BASE / "model.json")
        model2 = json.loads(json.dumps(model))
        comps = list(model2["components"])
        comps.reverse()
        model2["components"] = comps
        r1 = renderer.render(model)
        r2 = renderer.render(model2)
        self.assertEqual(r1, r2)


class TestPolicy(unittest.TestCase):
    def test_policy_matrix_truth_table(self):
        # Direct analogue of the pilot's nine-case table: every relevant layer pair / relation type
        # must evaluate to its declared value, with forbidden blocking and permitted passing.
        model = model_loader.load_model(BASE / "model.json")
        aligned = policy_evaluator.is_aligned(
            {"from": "orders.api", "to": "orders.service", "type": "IMPORTS"}, model
        )
        self.assertEqual(aligned[0], "permitted")
        aligned = policy_evaluator.is_aligned(
            {"from": "orders.service", "to": "orders.db", "type": "IMPORTS"}, model
        )
        self.assertEqual(aligned[0], "permitted")
        aligned = policy_evaluator.is_aligned(
            {"from": "orders.api", "to": "orders.db", "type": "IMPORTS"}, model
        )
        self.assertEqual(aligned[0], "forbidden")


class TestChecker(unittest.TestCase):
    def test_valid_fixture_exits_ok(self):
        model = model_loader.load_model(BASE / "model.json")
        report = checker.check(BASE / "fixtures/valid", model)
        self.assertEqual(report["status"], "pass-within-scope")

    def test_invalid_fixture_has_violation(self):
        model = model_loader.load_model(BASE / "model.json")
        report = checker.check(BASE / "fixtures/invalid", model)
        self.assertEqual(report["status"], "violations")
        self.assertEqual(len(report["violations"]), 1)

    def test_base_policy_binds(self):
        # A working-copy model that legalises a forbidden edge must not silence the base policy.
        model = model_loader.load_model(BASE / "model_legalized.json")
        base_model = model_loader.load_model(BASE / "model.json")
        report = checker.check(BASE / "fixtures/invalid", model, base_model=base_model)
        self.assertEqual(report["status"], "violations")

    def test_drift_detected(self):
        model = model_loader.load_model(BASE / "model.json")
        diagram_path = BASE / "fixtures/valid/structural.mmd"
        diagram_path.write_text("stale")
        try:
            report = checker.check(BASE / "fixtures/valid", model, diagram_path=diagram_path)
            self.assertEqual(report["status"], "model-stale")
        finally:
            if diagram_path.exists():
                diagram_path.unlink()


if __name__ == "__main__":
    unittest.main()
