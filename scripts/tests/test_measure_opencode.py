import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import textwrap
import unittest


COLLECTOR = Path(__file__).resolve().parents[1] / "measure_opencode.py"
PROMPT = 'Inspect "main.py" and run the tests.\nKeep the prompt intact.'


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mage measurement ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.output = self.root / "results"
        self.opencode = self.root / "opencode"

    def create_agent(self, body):
        fixture = self.root / "agent_fixture.py"
        fixture.write_text(textwrap.dedent("""
            import json
            from pathlib import Path
            import sys

            def event(kind, **fields):
                print(json.dumps({"type": kind, "sessionID": "main", **fields}))

            def read(part_id, path, status="completed", kind="file"):
                event("tool_use", part={"id": part_id, "tool": "read", "state": {
                    "status": status, "metadata": {"display": {"type": kind, "path": path}}
                }})

            def step(part_id, input_count, output_count, cache_read=0, cache_write=0, reasoning=0):
                event("step_finish", part={"id": part_id, "tokens": {
                    "input": input_count, "output": output_count, "reasoning": reasoning,
                    "cache": {"read": cache_read, "write": cache_write}
                }})
            assert sys.argv[1:4] == ["run", "--format", "json"]
            assert Path(sys.argv[sys.argv.index("--dir") + 1]) == Path.cwd()
            """) + f"assert sys.stdin.read() == {PROMPT!r}\n" + textwrap.dedent(body), encoding="utf-8")
        self.opencode.write_text(
            f'#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(fixture))} "$@"\n',
            encoding="utf-8",
        )
        self.opencode.chmod(0o700)

    def collect(self, *test_command):
        completed = subprocess.run([
            sys.executable, str(COLLECTOR), "--workspace", str(self.workspace), "--prompt", PROMPT,
            "--opencode", str(self.opencode), "--output-dir", str(self.output), "--condition", "mage",
            *test_command,
        ], text=True, capture_output=True, timeout=10)
        records = list(self.output.glob("*.json"))
        self.assertEqual(len(records), 1, completed.stderr)
        return completed, json.loads(records[0].read_text(encoding="utf-8"))

    def test_full_run_counts_read_calls_and_reports_regressions(self):
        self.create_agent("""
            read("read-1", "main.py")
            read("read-1", "main.py")
            read("read-2", str(Path.cwd() / "main.py"))
            read("read-3", "bad.py", status="error")
            read("read-4", "folder.py", kind="directory")
            read("read-5", "notes.md")
            read("read-6", "../outside.py")
            step("step-1", 6, 3, cache_read=2, cache_write=1, reasoning=2)
            step("step-1", 6, 3, cache_read=2, cache_write=1, reasoning=2)
            step("step-2", 4, 2)
            Path("changed").touch()
            event("text", part={"text": "Agent output"})
        """)
        test_script = self.root / "test_runner.py"
        test_script.write_text(textwrap.dedent("""
            from pathlib import Path
            import sys

            changed = Path("changed").exists()
            tests = '<testsuite><testcase classname="app" name="stable"/>'
            if changed:
                tests += '<testcase classname="app" name="regressed"><failure/></testcase>'
                tests += '<testcase classname="app" name="fixed"/>'
            else:
                tests += '<testcase classname="app" name="regressed"/>'
                tests += '<testcase classname="app" name="fixed"><failure/></testcase>'
            Path(sys.argv[1]).write_text(tests + '</testsuite>')
            sys.exit(1)
        """), encoding="utf-8")
        process, result = self.collect("--", sys.executable, str(test_script), "{report}")
        self.assertEqual(process.returncode, 1, process.stderr)
        self.assertIn("Agent output", process.stdout)
        self.assertEqual(result["condition"], "mage")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["agent"]["observed_source_files"], ["main.py"])
        self.assertEqual(result["agent"]["source_file_read_calls"], 2)
        self.assertEqual(result["agent"]["distinct_source_files_read"], 1)
        self.assertEqual(result["agent"]["input_tokens"], 13)
        self.assertEqual(result["agent"]["output_tokens"], 7)
        self.assertGreater(result["agent"]["agent_wall_time_seconds"], 0)
        self.assertEqual(result["tests_before"]["tests_passed"], 2)
        self.assertEqual(result["tests_after"]["tests_passed"], 2)
        self.assertEqual(result["tests_after"]["verdict"], "failed")
        self.assertEqual(result["regressions"], 1)
        self.assertEqual(result["regression_test_ids"], ["app::regressed"])

    def test_no_reported_usage_or_tests_remains_unknown(self):
        self.create_agent('step("step-1", 0, 0)\n')
        process, result = self.collect()
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(result["agent"]["source_file_read_calls"], 0)
        self.assertEqual(result["agent"]["distinct_source_files_read"], 0)
        self.assertEqual(result["agent"]["input_tokens"], "unknown")
        self.assertEqual(result["agent"]["output_tokens"], "unknown")
        self.assertEqual(result["tests_after"]["verdict"], "unknown")
        self.assertEqual(result["regressions"], "unknown")

    def test_failed_agent_preserves_partial_evidence(self):
        self.create_agent('read("read-1", "main.py")\nstep("step-1", 4, 2)\nsys.exit(1)\n')
        process, result = self.collect()
        self.assertEqual(process.returncode, 2, process.stderr)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["agent"]["observed_source_files"], ["main.py"])
        self.assertEqual(result["agent"]["source_file_read_calls"], "unknown")
        self.assertEqual(result["agent"]["distinct_source_files_read"], "unknown")
        self.assertEqual(result["agent"]["input_tokens"], "unknown")

    def test_missing_read_id_leaves_only_call_count_unknown(self):
        self.create_agent('read(None, "main.py")\nstep("step-1", 4, 2)\n')
        process, result = self.collect()
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(result["agent"]["source_file_read_calls"], "unknown")
        self.assertEqual(result["agent"]["distinct_source_files_read"], 1)


if __name__ == "__main__":
    unittest.main()
