"""Proposals: the only sanctioned way to change an intended claim.

An agent that thinks a rule is wrong files a proposal (.mage/proposals/<id>.json) with a
rationale and evidence. A person accepts it, which applies the change to the model and records
the outcome, or rejects it with a reason. Nothing else edits an intended claim: `mage status`
flags intended claims that differ from the committed version without an accepted proposal.
"""

import datetime
import hashlib
import json
from pathlib import Path
import re

from mage import anchors, render, store

OPEN, ACCEPTED, REJECTED = "open", "accepted", "rejected"


def proposals_dir(root):
    return Path(root) / ".mage" / "proposals"


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def all_proposals(root):
    directory = proposals_dir(root)
    if not directory.is_dir():
        return []
    return [store.load_json(p) for p in sorted(directory.glob("P*.json"))]


def load(root, pid):
    path = proposals_dir(root) / (pid + ".json")
    if not re.fullmatch(r"P\d+", pid) or not path.exists():
        raise ValueError("Unknown proposal: " + pid)
    return store.load_json(path)


def save(root, record):
    proposals_dir(root).mkdir(parents=True, exist_ok=True)
    store.save_json(proposals_dir(root) / (record["id"] + ".json"), record)


def fingerprint(claim):
    """What makes an intended claim 'the same rule': kind, body, authority, and whether retired."""
    basis = {"kind": claim["kind"], "body": claim["body"], "authority": claim["authority"],
             "retired": claim["status"] == "retired"}
    return hashlib.sha256(json.dumps(basis, sort_keys=True).encode()).hexdigest()


def find_claim(docs, claim_id):
    for doc in docs.values():
        for claim in doc["claims"]:
            if claim["id"] == claim_id:
                return doc, claim
    return None, None


def parse_json(text, what):
    try:
        return json.loads(text)
    except ValueError as error:
        raise ValueError("%s is not valid JSON: %s" % (what, error))


def propose(root, rationale, evidence, claim_id=None, add=None, body=None, retire=False):
    if not rationale or not rationale.strip():
        raise ValueError("--rationale is required")
    docs = store.load_models(root)
    record = {"rationale": rationale, "evidence": evidence, "status": OPEN,
              "created_rev": anchors.head_rev(root), "created_at": now()}
    if (claim_id is None) == (add is None):
        raise ValueError("Give exactly one of --claim or --add")
    if add is not None:
        claim = parse_json(add, "--add")
        if not isinstance(claim, dict) or not {"id", "model", "kind", "body"} <= set(claim):
            raise ValueError("--add needs a JSON object with id, model, kind and body")
        if find_claim(docs, claim["id"])[1] is not None:
            raise ValueError("Claim id already exists: " + claim["id"])
        if claim["model"] not in docs:
            raise ValueError("No model file for " + claim["model"])
        record.update(action="add", claim_id=claim["id"], change={"claim": claim})
    else:
        _, claim = find_claim(docs, claim_id)
        if claim is None:
            raise ValueError("Unknown claim: " + claim_id)
        if claim["authority"] != "intended":
            raise ValueError("Claim %s is observed: fix it directly, proposals are for intended claims" % claim_id)
        if (body is None) == (not retire):
            raise ValueError("Give exactly one of --body or --retire")
        change = {"retire": True} if retire else {"body": parse_json(body, "--body")}
        record.update(action="retire" if retire else "update", claim_id=claim_id, change=change,
                      before={"kind": claim["kind"], "body": claim["body"], "status": claim["status"]})
    numbers = [int(p["id"][1:]) for p in all_proposals(root)]
    record["id"] = "P%04d" % (max(numbers, default=0) + 1)
    record = {"id": record.pop("id"), **record}
    save(root, record)
    return {"status": "ok", "proposal": record}


def apply_change(record, docs, rev):
    """Mutate `docs` per the proposal; return the affected claim."""
    if record["action"] == "add":
        claim = {**record["change"]["claim"], "authority": "intended", "status": "current",
                 "evidence": record["evidence"], "verified_rev": rev}
        docs[claim["model"]]["claims"].append(claim)
        return claim
    _, claim = find_claim(docs, record["claim_id"])
    if claim is None:
        raise ValueError("Claim no longer exists: " + record["claim_id"])
    if record["action"] == "retire":
        claim["status"] = "retired"
        return claim
    claim["body"] = record["change"]["body"]
    if record["evidence"]:
        claim["evidence"] = record["evidence"]
        claim["status"] = "current"
        claim["verified_rev"] = rev
    return claim


def resolve(root, pid, decision, reason):
    record = load(root, pid)
    if record["status"] != OPEN:
        raise ValueError("Proposal %s is already %s" % (pid, record["status"]))
    rev = anchors.head_rev(root)
    if decision == ACCEPTED:
        docs = store.load_models(root)
        claim = apply_change(record, docs, rev)
        problems = []
        for name, doc in docs.items():
            problems += store.schema_errors(doc, name + ".json", name) or store.semantic_errors(doc, name + ".json", name)
        ids = [c["id"] for doc in docs.values() for c in doc["claims"]]
        if len(ids) != len(set(ids)):
            problems.append("duplicate claim id")
        if problems:
            raise ValueError("Accepting %s would make the model invalid: %s" % (pid, "; ".join(problems[:3])))
        record["applied_hash"] = fingerprint(claim)
        for name, doc in docs.items():
            store.save_json(Path(root) / ".mage" / (name + ".json"), doc)
        render.write_view(root, claim["model"], docs[claim["model"]])
    record["status"] = decision
    record["resolution"] = {"decision": decision, "reason": reason or "", "rev": rev, "at": now()}
    save(root, record)
    return {"status": "ok", "proposal": record}


def accept(root, pid, reason=None):
    return resolve(root, pid, ACCEPTED, reason)


def reject(root, pid, reason):
    if not reason or not reason.strip():
        raise ValueError("--reason is required to reject a proposal")
    return resolve(root, pid, REJECTED, reason)


def listing(root, everything=False):
    records = [r for r in all_proposals(root) if everything or r["status"] == OPEN]
    return {"status": "ok", "proposals": records}


def open_ids(root):
    return [r["id"] for r in all_proposals(root) if r["status"] == OPEN]


def unproposed_changes(root, docs):
    """Ids of intended claims that differ from the committed (HEAD) version and are not
    explained by an accepted proposal. Additions are not flagged: bootstrapping records rules
    found in project documents as new intended claims."""
    applied = {}
    for record in all_proposals(root):
        if record["status"] == ACCEPTED and "applied_hash" in record:
            applied.setdefault(record["claim_id"], set()).add(record["applied_hash"])
    flagged = []
    for name, doc in docs.items():
        text = anchors.git(root, "show", "HEAD:.mage/%s.json" % name)
        if text is None:
            continue
        try:
            committed = {c["id"]: c for c in json.loads(text)["claims"]}
        except (ValueError, KeyError, TypeError):
            continue
        now_claims = {c["id"]: c for c in doc["claims"]}
        for cid, old in committed.items():
            if old.get("authority") != "intended":
                continue
            new = now_claims.get(cid)
            if new is None or (new["authority"] != "intended") or fingerprint(new) != fingerprint(old):
                if new is not None and new["authority"] == "intended" and fingerprint(new) in applied.get(cid, ()):
                    continue
                flagged.append(cid)
    return sorted(flagged)
