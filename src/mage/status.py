"""Check every claim's evidence anchors against the working tree and record the outcome."""

from pathlib import Path

from mage import anchors, proposals, store

CHECKED = {"current", "stale", "broken", "conflict"}
FINDING_STATUSES = {"stale", "broken", "conflict"}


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
        if claim["authority"] == "intended":
            return "conflict"
        return "stale" if worst == anchors.CHANGED else "broken"
    if claim["status"] in FINDING_STATUSES:
        return "current"  # the anchored text matches again (code reverted, or only moved)
    return claim["status"]


def run(root, since=None, paths=None, strict=False):
    docs = store.load_models(root)
    manifest = store.load_manifest(root)
    rev = anchors.head_rev(root)
    changed = changed_paths(root, since) if since else None
    prefixes = [Path(p).as_posix().strip("/") for p in paths] if paths else None
    reports = []
    summary = {anchors.FRESH: 0, anchors.MOVED: 0, anchors.CHANGED: 0, anchors.BROKEN: 0}
    for name, doc in docs.items():
        dirty = False
        for claim in doc["claims"]:
            if claim["status"] not in CHECKED or not claim["evidence"]:
                continue
            if not in_scope(claim, prefixes, changed):
                continue
            checks = [anchors.check(root, e) for e in claim["evidence"]]
            worst = max((c["result"] for c in checks), key=anchors.SEVERITY.get)
            before = claim["status"]
            for evidence, check in zip(claim["evidence"], checks):
                if check["result"] == anchors.MOVED:
                    evidence.update(path=check["path"], start_line=check["start_line"],
                                    end_line=check["end_line"])
                    dirty = True
            claim["status"] = next_status(claim, worst)
            if claim["status"] == "current" and claim["verified_rev"] != rev:
                claim["verified_rev"] = rev
                dirty = True
            dirty = dirty or claim["status"] != before
            summary[worst] += 1
            reports.append({"id": claim["id"], "model": name, "authority": claim["authority"],
                            "result": worst, "previous_status": before, "status": claim["status"],
                            "anchors": [{"path": e["path"], **c} for e, c in zip(claim["evidence"], checks)]})
        if dirty:
            store.save_json(Path(root) / ".mage" / (name + ".json"), doc)
    findings = [r["id"] for r in reports if r["status"] in FINDING_STATUSES]
    pending = sorted(n for n, m in manifest["models"].items() if m.get("coverage") == "pending")
    unproposed = proposals.unproposed_changes(root, docs)
    failing = bool(findings) or bool(unproposed) or bool(pending) or (strict and summary[anchors.MOVED] > 0)
    if since is None and paths is None and not findings and not unproposed and Path(root, ".mage", "manifest.json").exists():
        if manifest.get("last_verified_rev") != rev:
            manifest["last_verified_rev"] = rev
            store.save_json(Path(root) / ".mage" / "manifest.json", manifest)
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
        if claim["result"] != anchors.FRESH or claim["status"] != "current":
            lines.append("  %s %s (%s -> %s)" % (claim["result"].upper(), claim["id"],
                                                 claim["previous_status"], claim["status"]))
    for cid in report["unproposed_intended_changes"]:
        lines.append("  UNPROPOSED CHANGE to intended claim %s (use mage propose)" % cid)
    if report["open_proposals"]:
        lines.append("  open proposals awaiting review: " + ", ".join(report["open_proposals"]))
    lines.append("  " + ", ".join("%s %d" % kv for kv in report["summary"].items()))
    return "\n".join(lines)
