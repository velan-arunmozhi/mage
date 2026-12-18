"""Pick random current claims and hand them, with their code, to an agent for re-verification.

Anchors only notice that text changed. A claim can be wrong from the start, or mean something
else now while its text is untouched; a human-like re-read of a random sample catches those.
"""

from pathlib import Path
import random

from mage import anchors, store
from mage.vocab import CURRENT


def snippet(root, evidence):
    lines = anchors.read_lines(Path(root) / evidence["path"])
    if lines is None:
        return None
    return "\n".join(lines[evidence["start_line"] - 1:evidence["end_line"]])


def run(root, sample, seed=None):
    if sample < 0:
        raise ValueError("--sample must be zero or more")
    docs = store.load_models(root)
    current = sorted((c for c in store.all_claims(docs) if c["status"] == CURRENT),
                     key=lambda c: c["id"])
    if seed is None:
        seed = random.SystemRandom().randrange(2 ** 31)
    picked = random.Random(seed).sample(current, min(sample, len(current)))
    items = [{"claim": claim,
              "evidence": [{"path": e["path"], "start_line": e["start_line"], "end_line": e["end_line"],
                            "snippet": snippet(root, e)} for e in claim["evidence"]]}
             for claim in picked]
    return {"status": "ok", "seed": seed, "requested": sample, "available": len(current), "sample": items}
