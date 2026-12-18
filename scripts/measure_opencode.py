"""Record an ordinary OpenCode prompt run and optional local test results."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import TextIO
from uuid import uuid4
from xml.etree import ElementTree


UNKNOWN = "unknown"
SOURCE_EXTENSIONS = frozenset(
    ".c .cc .cpp .cs .cxx .go .h .hh .hpp .java .js .jsx .kt .m .mm .php "
    ".py .pyi .rb .rs .scala .sh .sql .swift .ts .tsx .vue .zig".split()
)


def object_fields(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def token_counts(part: dict) -> tuple[int, int] | str:
    tokens = object_fields(part.get("tokens"))
    cache = object_fields(tokens.get("cache"))
    fields = [tokens.get("input"), cache.get("read"), cache.get("write"),
              tokens.get("output"), tokens.get("reasoning")]
    if any(type(value) is not int or value < 0 for value in fields):
        return UNKNOWN
    # OpenCode also emits zeros when the provider supplies no usage data.
    if not any(fields) and tokens.get("total") != 0:
        return UNKNOWN
    uncached, cache_read, cache_write, output, reasoning = fields
    return uncached + cache_read + cache_write, output + reasoning


def source_read(part: dict, workspace: Path, extensions: frozenset[str]) -> str | None:
    state = object_fields(part.get("state"))
    if part.get("tool") != "read" or state.get("status") != "completed":
        return None
    metadata = object_fields(state.get("metadata"))
    display = object_fields(metadata.get("display"))
    if display.get("type") == "directory":
        return None
    path = display.get("path") or object_fields(state.get("input")).get("filePath")
    if not isinstance(path, str) or not path:
        raise ValueError("successful read event has no file path")
    if Path(path).suffix.lower() not in extensions:
        return None
    if display.get("type") != "file":
        raise ValueError("successful source read event has no file metadata")
    resolved = (workspace / path).resolve()
    if not resolved.is_relative_to(workspace):
        return None
    return resolved.relative_to(workspace).as_posix()


def run_agent(command: list[str], prompt: TextIO, workspace: Path,
              extensions: frozenset[str], result: dict) -> None:
    steps: dict[str, tuple[int, int] | str] = {}
    reads: set[str] = set()
    read_calls: dict[str, str] = {}
    malformed = False
    invalid_read = False
    unidentified_read = False
    session_error = False
    started = time.monotonic()
    with subprocess.Popen(command, cwd=workspace, stdin=prompt, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace") as process:
        assert process.stdout is not None
        try:
            for line in process.stdout:
                if not line.strip():
                    continue
                try:
                    event = object_fields(json.loads(line))
                except ValueError:
                    malformed = True
                    continue
                kind = event.get("type")
                session = event.get("sessionID")
                if not isinstance(kind, str) or not isinstance(session, str) or not session:
                    malformed = True
                    continue
                if result["session_id"] == UNKNOWN:
                    result["session_id"] = session
                if session != result["session_id"]:
                    continue
                part = object_fields(event.get("part"))
                if kind == "step_finish":
                    part_id = part.get("id")
                    if isinstance(part_id, str) and part_id:
                        steps[part_id] = token_counts(part)
                    else:
                        malformed = True
                elif kind == "tool_use":
                    state = object_fields(part.get("state"))
                    if not isinstance(part.get("tool"), str) or state.get("status") not in ("completed", "error"):
                        malformed = True
                        continue
                    try:
                        path = source_read(part, workspace, extensions)
                    except (OSError, RuntimeError, ValueError):
                        invalid_read = True
                    else:
                        if path is not None:
                            reads.add(path)
                            part_id = part.get("id")
                            if isinstance(part_id, str) and part_id:
                                if read_calls.setdefault(part_id, path) != path:
                                    unidentified_read = True
                            else:
                                unidentified_read = True
                elif kind == "text" and isinstance(part.get("text"), str):
                    print(part["text"], flush=True)
                elif kind == "error":
                    session_error = True
            result["exit_code"] = process.wait()
        except KeyboardInterrupt:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
            raise
        finally:
            result["agent_wall_time_seconds"] = round(time.monotonic() - started, 6)
            result["observed_source_files"] = sorted(reads)

    complete = result["exit_code"] == 0 and not (session_error or malformed) and bool(steps)
    result["trace_complete"] = complete
    if session_error:
        result["error"] = "OpenCode reported a session error"
    elif result["exit_code"] != 0:
        result["error"] = f"OpenCode exited with status {result['exit_code']}"
    elif malformed or not steps:
        result["error"] = "OpenCode did not emit a complete JSON event stream"
    if not complete:
        print(result["error"], file=sys.stderr)
    if complete and not invalid_read:
        result["distinct_source_files_read"] = len(reads)
        if not unidentified_read:
            result["source_file_read_calls"] = len(read_calls)
    if complete and all(usage != UNKNOWN for usage in steps.values()):
        result["input_tokens"] = sum(usage[0] for usage in steps.values())
        result["output_tokens"] = sum(usage[1] for usage in steps.values())


def empty_test_result() -> dict:
    return {"verdict": UNKNOWN, "exit_code": UNKNOWN, "tests_passed": UNKNOWN,
            "tests_total": UNKNOWN, "cases": {}, "status": "not_run"}


def run_tests(command: list[str], workspace: Path) -> dict:
    result = empty_test_result()
    result["status"] = "unavailable"
    with tempfile.TemporaryDirectory(prefix="mage-tests-") as scratch:
        report = Path(scratch) / "junit.xml"
        try:
            args = [arg.replace("{report}", str(report)) for arg in command]
            completed = subprocess.run(args, cwd=workspace, stdin=subprocess.DEVNULL)
            result["exit_code"] = completed.returncode
            if completed.returncode not in (0, 1):
                raise ValueError("test command did not finish with a test verdict")
            root = ElementTree.parse(report).getroot()
            if root.tag not in ("testsuite", "testsuites"):
                raise ValueError("expected a JUnit XML report")
            cases = {}
            for case in root.iter("testcase"):
                name = case.get("name")
                if not name:
                    raise ValueError("test case is missing a name")
                test_id = f"{case.get('classname', '')}::{name}"
                if test_id in cases:
                    raise ValueError(f"duplicate test ID {test_id}")
                outcomes = {child.tag for child in case} & {"failure", "error", "skipped"}
                if len(outcomes) > 1:
                    raise ValueError(f"conflicting outcomes for {test_id}")
                cases[test_id] = next(iter(outcomes), "passed")
            if not cases:
                raise ValueError("test report contains no test cases")
            failed = any(status in ("failure", "error") for status in cases.values())
            if failed != (completed.returncode == 1):
                raise ValueError("test exit code disagrees with the XML report")
        except (ElementTree.ParseError, OSError, ValueError) as exc:
            result["error"] = str(exc)
            print(f"Test results unavailable: {exc}", file=sys.stderr)
            return result

    passed = sum(status == "passed" for status in cases.values())
    verdict = "failed" if failed else "passed" if passed else UNKNOWN
    result.update(status="recorded", verdict=verdict, tests_passed=passed,
                  tests_total=len(cases), cases=cases)
    return result


def record_regressions(record: dict) -> None:
    before, after = record["tests_before"], record["tests_after"]
    if before["status"] != "recorded" or after["status"] != "recorded":
        return
    regressions = []
    unverified = []
    for test_id, outcome in before["cases"].items():
        if outcome != "passed":
            continue
        current = after["cases"].get(test_id)
        if current in ("failure", "error"):
            regressions.append(test_id)
        elif current != "passed":
            unverified.append(test_id)
    record["regression_test_ids"] = sorted(regressions)
    record["previously_passing_tests_unverified"] = sorted(unverified)
    if not unverified:
        record["regressions"] = len(regressions)


def write_record(path: Path, record: dict) -> None:
    stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(record, stream, indent=2, sort_keys=True)
            stream.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    parser.add_argument("--opencode", default="opencode", help="OpenCode executable on PATH or by absolute path")
    parser.add_argument("--model", help="OpenCode provider/model name")
    parser.add_argument("--condition", help="Run label, such as baseline or mage")
    parser.add_argument("--output-dir", type=Path, help="Defaults to .mage/measurement/runs in the workspace")
    parser.add_argument("--source-extension", action="append", help="Replace the default source extensions; repeat as needed")
    parser.add_argument("test_command", nargs=argparse.REMAINDER,
                        help="Optional JUnit-producing command after --; use {report} for its report path")
    args = parser.parse_args()
    if not args.prompt.strip():
        parser.error("--prompt must contain text")
    workspace = args.workspace.resolve()
    if not workspace.is_dir():
        parser.error("--workspace must be a directory")
    test_command = args.test_command
    if test_command[:1] == ["--"]:
        test_command = test_command[1:]
    if test_command and not any("{report}" in arg for arg in test_command):
        parser.error("test command needs a {report} argument or flag value")
    extensions = SOURCE_EXTENSIONS
    if args.source_extension:
        extensions = frozenset("." + value.lower().lstrip(".") for value in args.source_extension)

    run_id = uuid4().hex
    output_dir = (args.output_dir or workspace / ".mage" / "measurement" / "runs").resolve()
    path = output_dir / f"{run_id}.json"
    agent = {"session_id": UNKNOWN, "exit_code": UNKNOWN, "agent_wall_time_seconds": UNKNOWN,
             "input_tokens": UNKNOWN, "output_tokens": UNKNOWN,
             "source_file_read_calls": UNKNOWN, "distinct_source_files_read": UNKNOWN,
             "observed_source_files": [], "trace_complete": False}
    record = {"schema_version": 1, "run_id": run_id, "status": "running",
              "started_at": datetime.now(timezone.utc).isoformat(), "workspace": str(workspace),
              "harness": "opencode", "requested_model": args.model or UNKNOWN,
              "condition": args.condition or UNKNOWN,
              "prompt_sha256": hashlib.sha256(args.prompt.encode("utf-8")).hexdigest(),
              "source_extensions": sorted(extensions), "agent": agent,
              "tests_before": empty_test_result(), "tests_after": empty_test_result(),
              "regressions": UNKNOWN, "regression_test_ids": UNKNOWN,
              "previously_passing_tests_unverified": UNKNOWN}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_record(path, record)
    code = 2
    try:
        if test_command:
            record["tests_before"] = run_tests(test_command, workspace)
            write_record(path, record)
        command = [args.opencode, "run", "--format", "json", "--dir", str(workspace)]
        if args.model:
            command.extend(["--model", args.model])
        with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as prompt:
            prompt.write(args.prompt)
            prompt.seek(0)
            run_agent(command, prompt, workspace, extensions, agent)
        write_record(path, record)
        if test_command:
            record["tests_after"] = run_tests(test_command, workspace)
            record_regressions(record)
        verdict = record["tests_after"]["verdict"]
        if agent["trace_complete"] and (not test_command or verdict != UNKNOWN):
            record["status"] = "completed"
            code = 1 if verdict == "failed" else 0
        else:
            record["status"] = "incomplete"
    except OSError as exc:
        record["status"] = "incomplete"
        record["error"] = str(exc)
        print(f"Measurement incomplete: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        record["status"] = "interrupted"
        code = 130
    finally:
        record["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_record(path, record)
        print(f"Measurement saved to {path}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
