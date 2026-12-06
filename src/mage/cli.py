"""Command-line entry point. Exit codes: 0 ok, 1 findings, 2 malformed input."""

import argparse
import json
from pathlib import Path
import sys

from mage import anchors, audit, init, proposals, render, status, store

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


def evidence_from_spec(spec, root, symbol=None):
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
    return anchors.make_evidence(root, rel, start, end, symbol)


def cmd_anchor(args, root):
    emit(evidence_from_spec(args.spec, root, args.symbol))
    return 0


def cmd_propose(args, root):
    if args.list:
        emit(proposals.listing(root, args.all))
        return 0
    evidence = [evidence_from_spec(spec, root) for spec in args.evidence or []]
    emit(proposals.propose(root, args.rationale, evidence, claim_id=args.claim, add=args.add,
                           body=args.body, retire=args.retire))
    return 0


def cmd_accept(args, root):
    emit(proposals.accept(root, args.id, args.reason))
    return 0


def cmd_reject(args, root):
    emit(proposals.reject(root, args.id, args.reason))
    return 0


def cmd_init(args, root):
    if not args.root and not (root / ".mage").is_dir():
        top = anchors.git(root, "rev-parse", "--show-toplevel")
        if top:
            root = Path(top.strip())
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
    init_parser = sub.add_parser("init", help="Set up mage in this repository: .mage/, skills and agent instructions (safe to re-run)",
                                epilog="example: mage init")
    init_parser.set_defaults(run=cmd_init)
    anchor_parser = sub.add_parser("anchor", help="Emit an evidence object for a line range",
                            epilog="example: mage anchor src/api.py:10-14 --symbol handler")
    anchor_parser.add_argument("spec", help="<path>:<start>-<end> (1-based, inclusive)")
    anchor_parser.add_argument("--symbol", help="Optional symbol name the range covers")
    anchor_parser.set_defaults(run=cmd_anchor)
    status_parser = sub.add_parser("status", help="Check claim anchors against the code, re-point moved ones, mark stale ones",
                        epilog="example: mage status --since HEAD~1 --strict --json")
    status_parser.add_argument("--since", metavar="REV", help="Only claims anchored in files changed since REV (includes uncommitted changes)")
    status_parser.add_argument("--paths", nargs="+", metavar="PATH", help="Only claims anchored under these files or directories")
    status_parser.add_argument("--strict", action="store_true", help="Also fail (exit 1) when an anchor had to be re-pointed (it moved), because the committed model is then out of date; plain status exits 1 for stale, broken, conflicting or pending")
    status_parser.add_argument("--json", action="store_true", help="Machine-readable output")
    status_parser.set_defaults(run=cmd_status)
    validate_parser = sub.add_parser("validate", help="Check every model file against the schema and claim ids for uniqueness",
                              epilog="example: mage validate")
    validate_parser.set_defaults(run=cmd_validate)
    render_parser = sub.add_parser("render", help="Regenerate each model's Markdown view (.mage/<model>/README.md) from its JSON",
                          epilog="example: mage render --check")
    render_parser.add_argument("--check", action="store_true", help="Write nothing; exit 1 if a committed view is missing or out of date")
    render_parser.set_defaults(run=cmd_render)
    audit_parser = sub.add_parser("audit", help="Pick random current claims, with their code, for an agent to re-verify by reading",
                         epilog="example: mage audit --sample 5 --seed 42")
    audit_parser.add_argument("--sample", type=int, required=True, metavar="N", help="How many current claims to pick")
    audit_parser.add_argument("--seed", type=int, help="Seed for a reproducible pick (reported in the output either way)")
    audit_parser.set_defaults(run=cmd_audit)
    propose_parser = sub.add_parser("propose", help="File a proposal to change an intended claim (rules change only through proposals), or list them",
                          epilog="examples:\n"
                                 "  mage propose --claim structural.api--IMPORTS--db --rationale 'db was split' "
                                 "--body '{\"source\":\"api\",\"target\":\"db-core\"}' --evidence src/api.py:3-3\n"
                                 "  mage propose --claim decision.refund-limit --retire --rationale 'policy withdrawn'\n"
                                 "  mage propose --list",
                          formatter_class=argparse.RawDescriptionHelpFormatter)
    propose_parser.add_argument("--claim", metavar="ID", help="Id of the existing intended claim to change")
    propose_parser.add_argument("--body", metavar="JSON", help="With --claim: the new body, as JSON")
    propose_parser.add_argument("--retire", action="store_true", help="With --claim: propose retiring the claim")
    propose_parser.add_argument("--add", metavar="JSON", help="Propose a new intended claim: JSON with id, model, kind, body (and optional notes)")
    propose_parser.add_argument("--rationale", help="Why the rule should change (required when filing)")
    propose_parser.add_argument("--evidence", nargs="+", metavar="PATH:START-END", help="Code the proposal rests on; becomes the claim's anchors if accepted")
    propose_parser.add_argument("--list", action="store_true", help="List open proposals instead of filing one")
    propose_parser.add_argument("--all", action="store_true", help="With --list: include accepted and rejected proposals")
    propose_parser.set_defaults(run=cmd_propose)
    accept_parser = sub.add_parser("accept", help="Accept a proposal: apply its change to the model and record the outcome",
                         epilog="example: mage accept P0001 --reason 'agreed in review'")
    accept_parser.add_argument("id", help="Proposal id, for example P0001")
    accept_parser.add_argument("--reason", help="Optional note recorded with the decision")
    accept_parser.set_defaults(run=cmd_accept)
    reject_parser = sub.add_parser("reject", help="Reject a proposal and record why; the model is left unchanged",
                         epilog="example: mage reject P0001 --reason 'the rule still holds'")
    reject_parser.add_argument("id", help="Proposal id, for example P0001")
    reject_parser.add_argument("--reason", help="Why it was rejected (required)")
    reject_parser.set_defaults(run=cmd_reject)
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
