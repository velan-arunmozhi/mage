"""Scaffold mage into a target repository. Safe to run again: never overwrites existing work."""

import json
from pathlib import Path
import shutil

from mage import __version__, store

MODELS = ["structural", "ownership", "behavioral", "decision", "provenance", "measurement"]
SKILLS = ["mage-maintain", *MODELS]
SNIPPET_MARKER = "<!-- mage:begin"
IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc", "tests")


def template(name):
    return store.resource_path("templates/" + name, "templates/" + name).read_text()


def write_if_missing(path, text, root, created):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        created.append(path.relative_to(root).as_posix())


def copy_missing(source, target, root, created):
    """Copy files under `source` that do not yet exist under `target`."""
    for item in sorted(source.iterdir()):
        if IGNORED(str(source), [item.name]):
            continue
        destination = target / item.name
        if item.is_dir():
            copy_missing(item, destination, root, created)
        elif not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, destination)
            created.append(destination.relative_to(root).as_posix())


def run(root):
    root = Path(root)
    created = []
    manifest = {"mage_version": __version__, "last_verified_rev": None,
                "models": {name: {"coverage": "pending"} for name in MODELS}}
    mage_dir = root / ".mage"
    write_if_missing(mage_dir / "manifest.json", json.dumps(manifest, indent=2) + "\n", root, created)
    write_if_missing(mage_dir / "README.md", template("mage-readme.md"), root, created)

    skills_source = store.resource_path("skills", ".agents/skills")
    for skill in SKILLS:
        copy_missing(skills_source / skill, root / ".agents" / "skills" / skill, root, created)

    agents = root / "AGENTS.md"
    snippet = template("agents-snippet.md")
    if not agents.exists():
        agents.write_text(snippet)
        created.append("AGENTS.md")
    elif SNIPPET_MARKER not in agents.read_text():
        existing = agents.read_text()
        agents.write_text(existing + ("" if existing.endswith("\n\n") else "\n" if existing.endswith("\n") else "\n\n") + snippet)
        created.append("AGENTS.md")
    return {"status": "ok", "root": str(root), "created": created}
