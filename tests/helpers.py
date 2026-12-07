"""Fixture helpers: throwaway git repos and a subprocess runner for the mage CLI."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
SERVICE = "\n".join(["import db", "", "def run():", "    return db.query()", ""])
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env={**os.environ, **GIT_ENV})


class Result:
    def __init__(self, proc):
        self.code = proc.returncode
        self.stdout = proc.stdout
        self.stderr = proc.stderr
        try:
            self.json = json.loads(proc.stdout)
        except ValueError:
            self.json = None


class MageCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-q")
        (self.repo / ".mage").mkdir()

    def mage(self, *args, cwd=None):
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        return Result(subprocess.run([sys.executable, "-m", "mage", *args],
                                     cwd=cwd or self.repo, capture_output=True,
                                     text=True, env=env))

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message="c"):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def head(self):
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, text=True,
                              capture_output=True).stdout.strip()

    def anchor(self, spec):
        result = self.mage("anchor", spec)
        self.assertEqual(result.code, 0, result.stdout + result.stderr)
        return result.json

    def claim(self, cid, evidence, authority="observed", status="current", model="structural"):
        kind, body = (("IMPORTS", {"source": "api", "target": "db", "meaning": cid + " body"})
                      if model == "structural" else ("OPERATION", {"resource": "r", "statement": cid}))
        return {"id": cid, "model": model, "kind": kind, "body": body,
                "authority": authority, "status": status, "evidence": evidence,
                "verified_rev": "unknown"}

    def write_model(self, claims, model="structural"):
        doc = {"model": model,
               "card": {"question": "What are the parts?", "scope": "all", "exclusions": []},
               "claims": claims}
        self.write(".mage/%s.json" % model, json.dumps(doc, indent=2))

    def write_manifest(self, models=None):
        self.write(".mage/manifest.json", json.dumps(
            {"mage_version": "0.1.0", "last_verified_rev": None,
             "models": models or {"structural": {"coverage": "built"}}}))

    def read_claims(self, model="structural"):
        doc = json.loads((self.repo / (".mage/%s.json" % model)).read_text())
        return {c["id"]: c for c in doc["claims"]}

    def setup_service(self, authority="observed"):
        """Commit service.py with one anchored claim on `import db` (line 1)."""
        self.write("service.py", SERVICE)
        self.commit()
        self.write_model([self.claim("api-imports-db", [self.anchor("service.py:1-1")],
                                     authority=authority)])
        self.write_manifest()
        self.commit("model")
