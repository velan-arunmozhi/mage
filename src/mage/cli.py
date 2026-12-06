"""Command-line entry point. Exit codes: 0 ok, 1 findings, 2 malformed input."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from mage import anchors, audit, init, render, status, store

EPILOG = """exit codes: 0 ok, 1 findings, 2 malformed input"""


def find_root(start=None):
    """Nearest ancestor of `start` holding a .mage directory, else `start` itself."""
    start = Path(start or Path.cwd()).resolve()
    for candidate in (start, *start.parents):
        if (candidate / ".mage").is_dir():
            return candidate
    return start


def emit(payload):
    print(json.dumps(payload, indent=2))


def cmd_anchor(args, root):
    spec = args.spec
    try:
        rel, _, span = spec.rpartition(":")
        start, _, end = span.partition("-")
        start, end = int(start), int(end or start)
    except ValueError:
        raise ValueError("Expected <path>:<start>-<end>, got: " + spec)
    if not rel:
        raise ValueError("Expected <path>:<start>-<end>, got: " + spec)
    absolute = (Path.cwd() / rel).resolve()
    try:
        rel = absolute.relative_to(root).as_posix()
    except ValueError:
        raise ValueError("Path is outside the repository: " + spec)
    emit(anchors.make_evidence(root, rel, start, end, args.symbol))
    return 0


def cmd_init(args, root):
    if not args.root and not (root / ".mage").is_dir():
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root, capture_output=True, text=True)
        if top.returncode == 0:
            root = Path(top.stdout.strip())
    emit(init.run(root))
    return 0


def cmd_validate(args, root):
    errors, _ = store.validate_all(root)
    emit({"status": "invalid" if errors else "valid", "errors": errors})
    return 2 if errors else 0


def cmd_status(args, root):
    report, code = status.run(root, since=args.since, paths=args.paths, strict=args.strict)
    if args.json:
        emit(report)
    else:
        print(status.render_text(report))
    return code


def cmd_render(args, root):
    report, code = render.run(root, check=args.check)
    emit(report)
    return code


def cmd_audit(args, root):
    emit(audit.run(root, args.sample, args.seed))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(prog="mage", description=__doc__, epilog=EPILOG)
    parser.add_argument("--root", type=Path, help="Repository root (default: nearest ancestor with .mage/)")
    sub = parser.add_subparsers(dest="command", required=True)
    initialize = sub.add_parser("init", help="Set up mage in this repository: .mage/, skills and agent instructions (safe to re-run)",
                                epilog="example: mage init")
    initialize.set_defaults(run=cmd_init)
    anchor = sub.add_parser("anchor", help="Emit an evidence object for a line range",
                            epilog="example: mage anchor src/api.py:10-14 --symbol handler")
    anchor.add_argument("spec", help="<path>:<start>-<end> (1-based, inclusive)")
    anchor.add_argument("--symbol", help="Optional symbol name the range covers")
    anchor.set_defaults(run=cmd_anchor)
    st = sub.add_parser("status", help="Check claim anchors against the code, re-point moved ones, mark stale ones",
                        epilog="example: mage status --since HEAD~1 --strict --json")
    st.add_argument("--since", metavar="REV", help="Only claims anchored in files changed since REV (includes uncommitted changes)")
    st.add_argument("--paths", nargs="+", metavar="PATH", help="Only claims anchored under these files or directories")
    st.add_argument("--strict", action="store_true", help="Also fail (exit 1) on pending models and anchors that had to be re-pointed")
    st.add_argument("--json", action="store_true", help="Machine-readable output")
    st.set_defaults(run=cmd_status)
    validate = sub.add_parser("validate", help="Check every model file against the schema and claim ids for uniqueness",
                              epilog="example: mage validate")
    validate.set_defaults(run=cmd_validate)
    rend = sub.add_parser("render", help="Regenerate each model's Markdown view (.mage/<model>/README.md) from its JSON",
                          epilog="example: mage render --check")
    rend.add_argument("--check", action="store_true", help="Write nothing; exit 1 if a committed view is missing or out of date")
    rend.set_defaults(run=cmd_render)
    aud = sub.add_parser("audit", help="Pick random current claims, with their code, for an agent to re-verify by reading",
                         epilog="example: mage audit --sample 5 --seed 42")
    aud.add_argument("--sample", type=int, required=True, metavar="N", help="How many current claims to pick")
    aud.add_argument("--seed", type=int, help="Seed for a reproducible pick (reported in the output either way)")
    aud.set_defaults(run=cmd_audit)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    root = Path(args.root).resolve() if args.root else find_root()
    try:
        return args.run(args, root)
    except (ValueError, OSError) as error:
        print(json.dumps({"status": "error", "error": str(error)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
