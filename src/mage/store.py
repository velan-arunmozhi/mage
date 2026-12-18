"""Read and write the .mage/ directory, and validate model files."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from mage import anchors

NON_MODEL_FILES = {"manifest.json"}


def resource_path(packaged_name, checkout_name):
    """A bundled resource: inside the installed package, else in a source checkout."""
    packaged = Path(__file__).parent / packaged_name
    return packaged if packaged.exists() else Path(__file__).resolve().parents[2] / checkout_name


def schema_path(model="claim"):
    return resource_path("schemas/%s.schema.json" % model, "schemas/%s.schema.json" % model)


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def load_json(path):
    try:
        return json.loads(Path(path).read_text(), object_pairs_hook=reject_duplicates)
    except ValueError as error:
        raise ValueError("%s: %s" % (path, error))


def save_json(path, doc):
    Path(path).write_text(json.dumps(doc, indent=2) + "\n")


def mage_dir(root):
    return Path(root) / ".mage"


def model_path(root, name):
    return mage_dir(root) / (name + ".json")


def manifest_path(root):
    return mage_dir(root) / "manifest.json"


def all_claims(docs):
    """Every claim of every model in `docs` (model name -> document)."""
    return [claim for doc in docs.values() for claim in doc["claims"]]


def model_files(root):
    directory = mage_dir(root)
    if not directory.is_dir():
        raise ValueError("No .mage/ directory found at " + str(root))
    return sorted(p for p in directory.glob("*.json") if p.name not in NON_MODEL_FILES)


def schema_errors(doc, label, model=None):
    """Errors against the shared claim schema, plus the model's own schema if it has one."""
    schemas = [schema_path()]
    if model and schema_path(model).exists():
        schemas.append(schema_path(model))
    errors = []
    for path in schemas:
        validator = Draft202012Validator(json.loads(path.read_text()))
        for error in sorted(validator.iter_errors(doc), key=lambda e: list(map(str, e.path))):
            where = "/".join(map(str, error.path)) or "(root)"
            errors.append("%s: %s: %s" % (label, where, error.message[:200]))
    return errors


def semantic_errors(doc, label, expected_model):
    errors = []
    if doc.get("model") != expected_model:
        errors.append("%s: model %r must equal file name %r" % (label, doc.get("model"), expected_model))
    for claim in doc.get("claims", []):
        if claim.get("model") != expected_model:
            errors.append("%s: claim %s has model %r, expected %r" % (label, claim.get("id"), claim.get("model"), expected_model))
        for evidence in claim.get("evidence", []):
            if evidence["start_line"] > evidence["end_line"]:
                errors.append("%s: claim %s evidence %s has start_line > end_line" % (label, claim.get("id"), evidence["path"]))
    return errors


def document_errors(doc, name):
    """Schema errors for one model document, else its semantic errors."""
    label = name + ".json"
    return schema_errors(doc, label, name) or semantic_errors(doc, label, name)


def duplicate_id_errors(docs):
    errors, seen = [], {}
    for name, doc in docs.items():
        for claim in doc["claims"]:
            if claim["id"] in seen:
                errors.append("Duplicate claim id %s in %s and %s" % (claim["id"], seen[claim["id"]] + ".json", name + ".json"))
            seen[claim["id"]] = name
    return errors


def docs_errors(docs):
    """All errors for already-loaded models (model name -> document), as `mage validate` finds them."""
    errors = []
    for name, doc in docs.items():
        errors += document_errors(doc, name)
    return errors + duplicate_id_errors(docs)


def validate_all(root):
    """Return (errors, docs) where docs maps model name -> parsed document."""
    errors, docs = [], {}
    for path in model_files(root):
        try:
            doc = load_json(path)
        except ValueError as error:
            errors.append(str(error))
            continue
        problems = document_errors(doc, path.stem)
        errors.extend(problems)
        if not problems:
            docs[path.stem] = doc
    return errors + duplicate_id_errors(docs), docs


def load_models(root):
    """Load all model files for a command that needs them; malformed input raises ValueError."""
    errors, docs = validate_all(root)
    if errors:
        raise ValueError("Malformed models (run mage validate): " + "; ".join(errors[:5]))
    return docs


def load_manifest(root):
    path = manifest_path(root)
    if not path.exists():
        return {"models": {}}
    doc = load_json(path)
    if not isinstance(doc, dict) or not isinstance(doc.get("models", {}), dict):
        raise ValueError("%s: manifest must be an object with a models object" % path)
    return doc


def committed_claims(root, name):
    """The model's claims as committed at HEAD (id -> claim), or None if not committed or unreadable."""
    text = anchors.git(root, "show", "HEAD:.mage/%s.json" % name)
    if text is None:
        return None
    try:
        return {c["id"]: c for c in json.loads(text)["claims"]}
    except (ValueError, KeyError, TypeError):
        return None
