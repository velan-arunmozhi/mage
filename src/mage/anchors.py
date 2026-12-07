"""Evidence anchors: fingerprint code and re-find it after it moves."""

import hashlib
from pathlib import Path
import subprocess

FRESH, MOVED, CHANGED, BROKEN = "fresh", "moved", "changed", "broken"
SEVERITY = {FRESH: 0, MOVED: 1, CHANGED: 2, BROKEN: 3}


def read_lines(path):
    try:
        return Path(path).read_text(errors="replace").splitlines()
    except (OSError, UnicodeError):
        return None


def snippet_hash(lines):
    """sha256 of the lines joined, with every whitespace run collapsed to one space."""
    text = " ".join(" ".join(lines).split())
    return hashlib.sha256(text.encode()).hexdigest()


def make_evidence(root, rel, start, end, symbol=None):
    lines = read_lines(Path(root) / rel)
    if lines is None:
        raise ValueError("Cannot read file: " + rel)
    if not (1 <= start <= end <= len(lines)):
        raise ValueError("Line range %d-%d is outside %s (%d lines)" % (start, end, rel, len(lines)))
    evidence = {"path": rel, "start_line": start, "end_line": end,
                "snippet_hash": snippet_hash(lines[start - 1:end])}
    if symbol:
        evidence["symbol"] = symbol
    return evidence


def git(root, *args):
    try:
        proc = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def head_rev(root):
    out = git(root, "rev-parse", "HEAD")
    return out.strip() if out else "unknown"


def renames(root):
    """Ordered (old, new) rename pairs from history, oldest first, plus working-tree renames."""
    pairs = []
    for args in (["log", "--reverse", "--diff-filter=R", "-M", "--name-status", "--format="],
                 ["diff", "HEAD", "-M", "--diff-filter=R", "--name-status"]):
        for line in (git(root, *args) or "").splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and parts[0].startswith("R"):
                pairs.append((parts[1], parts[2]))
    return pairs


def renamed_to(root, rel):
    """Follow rename chains from `rel` to its newest existing path, or None."""
    current = rel
    for old, new in renames(root):
        if old == current:
            current = new
    return current if current != rel and (Path(root) / current).exists() else None


def locate(lines, evidence):
    """Return (start, end) where the anchored text lives in `lines`, or None.

    Prefers the original position, then the nearest identical window."""
    start, end = evidence["start_line"], evidence["end_line"]
    size = end - start + 1
    windows = [i for i in range(len(lines) - size + 1)
               if snippet_hash(lines[i:i + size]) == evidence["snippet_hash"]]
    if not windows:
        return None
    best = min(windows, key=lambda i: abs(i + 1 - start))
    return best + 1, best + size


def check_anchor(root, evidence):
    """Check one anchor. Returns {"result", and for moved: "path", "start_line", "end_line"}."""
    rel = evidence["path"]
    path = rel
    lines = read_lines(Path(root) / rel)
    if lines is None:
        path = renamed_to(root, rel)
        lines = read_lines(Path(root) / path) if path else None
        if lines is None:
            return {"result": BROKEN, "reason": "file missing"}
    found = locate(lines, evidence)
    if found is None:
        if evidence["start_line"] > len(lines):  # also true of an empty file
            return {"result": BROKEN, "reason": "anchored lines no longer exist"}
        return {"result": CHANGED, "reason": "anchored text differs"}
    if path == rel and found == (evidence["start_line"], evidence["end_line"]):
        return {"result": FRESH}
    return {"result": MOVED, "path": path, "start_line": found[0], "end_line": found[1]}
