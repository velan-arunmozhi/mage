"""Check every claim's evidence anchors against the working tree and record the outcome."""

from pathlib import Path

from mage import anchors, proposals, store
from mage.vocab import (BROKEN, CHECKED_STATUSES, CONFLICT, CURRENT, FINDING_STATUSES, INTENDED, STALE)

def changed_paths(root, since):
    """Paths (old and new names) differing between `since` and the working tree."""
    if anchors.git(root, "rev-parse", "--verify", "--quiet", since + "^{commit}") is None:
        raise ValueError("Unknown git revision: " + since)
    out = anchors.git(root, "diff", "--name-status", "-M", since)
    if out is None:
        raise ValueError("Cannot diff against revision: " + since)
    paths = set()
    for line in out.splitlines():
        paths.update(line.split("\t")[1:])
    return paths


def in_scope(claim, prefixes, changed):
    paths = [e["path"] for e in claim["evidence"]]
    if changed is not None and not any(p in changed for p in paths):
        return False
    if prefixes is not None and not any(p == x or p.startswith(x.rstrip("/") + "/")
                                        for p in paths for x in prefixes):
        return False
    return True


def next_status(claim, worst):
    if worst in (anchors.CHANGED, anchors.BROKEN):
        if claim["authority"] == INTENDED:
            return CONFLICT
        return STALE if worst == anchors.CHANGED else BROKEN
    if claim["status"] in FINDING_STATUSES:
        return CURRENT  # the anchored text matches again (code reverted, or only moved)
    return claim["status"]


def check_claim(root, name, claim, rev):
    """Check one claim's anchors, update the claim in place, and return (report entry, changed?)."""
    checks = [anchors.check_anchor(root, e) for e in claim["evidence"]]
    worst = max((c["result"] for c in checks), key=anchors.SEVERITY.get)
    before = claim["status"]
    dirty = False
    for evidence, check in zip(claim["evidence"], checks):
        if check["result"] == anchors.MOVED:
            evidence.update(path=check["path"], start_line=check["start_line"],
                            end_line=check["end_line"])
            dirty = True
    claim["status"] = next_status(claim, worst)
    if claim["status"] == CURRENT and claim["verified_rev"] != rev:
        claim["verified_rev"] = rev
        dirty = True
    entry = {"id": claim["id"], "model": name, "authority": claim["authority"],
             "result": worst, "previous_status": before, "status": claim["status"],
             "anchors": [{"path": e["path"], **c} for e, c in zip(claim["evidence"], checks)]}
    return entry, dirty or claim["status"] != before


def check_models(root, docs, rev, prefixes, changed):
    """Check every in-scope claim, saving models that changed. Returns the per-claim reports."""
    reports = []
    for name, doc in docs.items():
        dirty = False
        for claim in doc["claims"]:
            if claim["status"] not in CHECKED_STATUSES or not claim["evidence"]:
                continue
            if not in_scope(claim, prefixes, changed):
                continue
            entry, claim_dirty = check_claim(root, name, claim, rev)
            reports.append(entry)
            dirty = dirty or claim_dirty
        if dirty:
            store.save_json(store.model_path(root, name), doc)
    return reports


def record_verified_rev(root, manifest, rev):
    """A clean, unscoped run records the revision it verified in the manifest."""
    if manifest.get("last_verified_rev") != rev:
        manifest["last_verified_rev"] = rev
        store.save_json(store.manifest_path(root), manifest)


def is_failing(findings, unproposed, pending, moved, strict):
    """Findings are stale, broken or conflicting claims, unproposed edits and pending models.
    Strict also fails on moved anchors, since re-pointing them leaves the committed model out of date."""
    return bool(findings or unproposed or pending) or (strict and moved > 0)


def run(root, since=None, paths=None, strict=False):
    docs = store.load_models(root)
    manifest = store.load_manifest(root)
    rev = anchors.head_rev(root)
    changed = changed_paths(root, since) if since else None
    prefixes = [Path(p).as_posix().strip("/") for p in paths] if paths else None
    reports = check_models(root, docs, rev, prefixes, changed)
    summary = {anchors.FRESH: 0, anchors.MOVED: 0, anchors.CHANGED: 0, anchors.BROKEN: 0}
    for entry in reports:
        summary[entry["result"]] += 1
    findings = [r["id"] for r in reports if r["status"] in FINDING_STATUSES]
    pending = sorted(n for n, m in manifest["models"].items() if m.get("coverage") == "pending")
    unproposed = proposals.unproposed_changes(root, docs)
    failing = is_failing(findings, unproposed, pending, summary[anchors.MOVED], strict)
    if (since is None and paths is None and not findings and not unproposed
            and store.manifest_path(root).exists()):
        record_verified_rev(root, manifest, rev)
    report = {"status": "findings" if failing else "ok", "rev": rev,
              "scope": {"since": since, "paths": paths},
              "coverage": {n: m.get("coverage") for n, m in manifest["models"].items()},
              "pending": pending, "summary": summary, "findings": findings,
              "unproposed_intended_changes": unproposed, "open_proposals": proposals.open_ids(root),
              "claims": reports}
    return report, 1 if failing else 0


def render_text(report):
    lines = ["mage status @ %s: %s" % (report["rev"][:12], report["status"])]
    for name, coverage in report["coverage"].items():
        lines.append("  model %s: %s" % (name, coverage))
    for claim in report["claims"]:
        if claim["result"] != anchors.FRESH or claim["status"] != CURRENT:
            lines.append("  %s %s (%s -> %s)" % (claim["result"].upper(), claim["id"],
                                                 claim["previous_status"], claim["status"]))
    for cid in report["unproposed_intended_changes"]:
        lines.append("  UNPROPOSED CHANGE to intended claim %s (use mage propose)" % cid)
    if report["open_proposals"]:
        lines.append("  open proposals awaiting review: " + ", ".join(report["open_proposals"]))
    lines.append("  " + ", ".join("%s %d" % kv for kv in report["summary"].items()))
    return "\n".join(lines)
