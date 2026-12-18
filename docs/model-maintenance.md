# Keeping mage models true

This page explains how mage models are built and kept in step with the code. It assumes you have never seen mage.

## What is a model?

A **model** is a short, structured description of one aspect of your codebase, written down once so that nobody (human or coding agent) has to re-derive it from the source every time. Mage defines six:

| Model | Question it answers | Claim kinds |
|---|---|---|
| Structural | What are the parts and how do they depend on each other? | `CONTAINS`, `IMPORTS`, `CALLS`, `IMPLEMENTS`, `READS`, `WRITES`, `DATA_FLOW`, `CONTROL_GATE`, `CROSS_SERVICE` |
| Ownership | Who or what owns each part or resource? | `RESOURCE`, `GRANT`, `OPERATION`, `PROPERTY`, `ENFORCEMENT` |
| Behavioral | What states can a component be in, and which transitions are allowed? | `STATE`, `TRANSITION`, `FORBIDDEN_TRANSITION`, `INVARIANT` |
| Decision | What rules and policies govern behavior? | `RULE`, `DEFAULT`, `SITE`, `PROPERTY` |
| Provenance | What caused a change, and who or what made it? | `TASK`, `DECISION`, `CHANGE`, `CHECK`, `ARTIFACT` |
| Measurement | What is measured about the system, and how? | `DEFINITION`, `REFERENCE`, `COMPARISON` |

A model is a list of **claims**. A claim is one statement, such as "the `api` package imports the `services` package". Models live in the `.mage/` folder at the root of your repository, one JSON file each (`.mage/structural.json`, `.mage/decision.json`, and so on). The JSON is the source of truth. Every field of every model file is described in the schemas under `schemas/` in the mage package (`claim.schema.json` for the shared shape, plus one `<model>.schema.json` per model), and `mage validate` enforces them.

Two models have a special relationship to the others:

- **Structural** is built first. Other models reuse its component ids, so a decision about `refund` and a behavioral claim about `refund` refer to the same thing.
- **Measurement** keeps a separate "bundle" file of run data and numbers (`.mage/measurement/<scope>/bundle.json`), checked by the measurement skill's own `measure.py`. Its claims index records in that bundle and anchor them there; they never copy the numbers.

## Why models go stale

Code changes every day and prose does not notice. A model that says "`api` imports `services`" stays on the page after someone rewrites that import. Nothing turns red. An agent or engineer who trusts the model now reasons from something false, which is worse than having no model at all.

Mage deals with this in two layers:

- **Anchors** catch change. Every claim points at the code that supports it, and the `mage` tool re-checks that code. This is mechanical and works in any programming language.
- **Re-checking** catches mistakes. Agents re-read the claims they rely on, and `mage audit` samples current claims at random for re-verification. This finds claims that were wrong from the start, or whose meaning changed while the text did not. An anchor only knows that text changed, not what it means.

## Glossary

- **Claim.** One atomic statement in a model, with an id (for example `structural.api--IMPORTS--services`).
- **Evidence anchor.** A claim's pointer to its code: file, line range, and a fingerprint (hash) of those lines with whitespace ignored.
- **Authority.** `observed` claims describe the code; when the code changes, the claim is fixed. `intended` claims state a rule the code should follow; when the code diverges, the code is flagged and a person decides.
- **Status.** `current` (verified), `stale` (the anchored code changed), `broken` (the anchored code is gone), `conflict` (code changed under an intended claim), `proposed` (awaiting review), `retired` (kept for history).
- **Coverage.** Per model: `built`, `partial` or `pending` (not started). Recorded in `.mage/manifest.json`.
- **Proposal.** A suggested change to an intended claim, waiting for an engineer to accept or reject it. Stored in `.mage/proposals/`.
- **View.** The readable Markdown page generated from a model, at `.mage/<model>/README.md`.
- **Model card.** The header of a model file: its question, its scope, and what it leaves out.

## Life of a claim

1. **Bootstrap.** An agent reads `src/api/handlers.py` and records the claim "`api` IMPORTS `services`", anchored to the import line (line 3). `mage anchor src/api/handlers.py:3-3` produced the fingerprint. Status: `current`.
2. **The code moves.** Someone adds ten lines above the import. `mage status` finds the same text further down and re-points the anchor. The claim stays `current`; nobody has to do anything.
3. **The code changes.** The import now reads `import db`. The text differs, so `mage status` marks the claim `stale`. On its next task in that area, the agent re-reads the code and repairs the claim to "`api` IMPORTS `db`", re-anchored, back to `current`.
4. **A rule is involved.** Suppose the repository also has an intended claim "`api` must not import `db`". Step 3 would turn that claim into `conflict` instead. The agent does not edit the rule to match the code. It tells the engineer about the violation. If the rule is really outdated, the agent files a proposal (next sections).

## What an agent does

Every task in a mage-enabled repository follows the `mage-maintain` skill (the `AGENTS.md` snippet that `mage init` adds points agents at it):

1. **Start.** Run `mage status`. If `.mage/` has no models yet, build the structural and ownership models. Repair stale claims in the part of the code the task touches. Build any other model the task needs and that is still pending (for example the decision model when the task is about permissions).
2. **During.** Cite claim ids when relying on a model. Fix observed claims found to be wrong. File proposals for intended claims instead of editing them.
3. **End.** Run `mage status --since <start revision>` to list the claims the change invalidated, repair them, run `mage validate` and `mage render`, and commit the model changes in the same commit as the code.

The agent does the reading and writing. The `mage` tool never parses code; it only fingerprints, tracks and validates.

## Reviewing proposals as an engineer

When an agent thinks a rule (an `intended` claim) is wrong or outdated, it files a proposal. Nothing changes in the model until you decide. An agent files, for example:

```bash
mage propose --claim structural.api--MUST-NOT--db \
  --retire --rationale "db was merged into services in #412; the boundary no longer exists" \
  --evidence src/services/__init__.py:1-6
```

and mage records it as `.mage/proposals/P0001.json`: the claim concerned, the exact change, the rationale, the code anchors the agent gathered, and the revision it was filed at. You review it like this:

1. **List what is open.** `mage propose --list` prints every open proposal (add `--all` to include resolved ones). `mage status` also names them under `open_proposals`.
2. **Read it.** Open `.mage/proposals/P0001.json`. Check the rationale, then look at the evidence lines it points to, and decide whether the rule really is outdated or the code is wrong.
3. **Decide.**
   - `mage accept P0001 --reason "agreed, boundary removed"` applies the change to the model (a changed body and its new anchors, a retirement, or a new intended claim), checks that the model is still valid before saving anything, regenerates that model's Markdown view (the same output as `mage render`), and marks the proposal `accepted` with your reason, the revision and the time.
   - `mage reject P0001 --reason "the rule still holds; fix the import instead"` leaves the model untouched and records why. A reason is required so the next agent that proposes the same thing can see why it was refused.
4. **Commit** the resulting changes under `.mage/` (the model and the proposal record) so the history shows who decided what.

Only proposals about intended claims exist: an agent that finds an `observed` claim wrong just fixes it. Agents are told never to edit an intended claim directly, and mage enforces that as far as the files allow. `mage status` compares each intended claim with the version committed at `HEAD`; if its body, kind or authority differs, or it was retired, and no accepted proposal explains the new state, status lists it under `unproposed_intended_changes` and exits 1. Two limits to know about: the check compares against the last commit, so it catches uncommitted direct edits, not a directly edited claim that someone already committed (review changes under `.mage/` in pull requests); and adding a brand-new intended claim is not flagged, because bootstrapping records rules found in project documents that way.

A rule that conflicts with the code is a finding for you, not for the agent: either fix the code, or accept a proposal that changes the rule.

## Spot-checking with audit

Anchors cannot tell that a claim was wrong from the start. `mage audit --sample 5` prints five random `current` claims as JSON: the claim, the lines it is anchored to, and the text on those lines. An agent (or you) reads each claim against its code. Use `--seed 42` to repeat the same pick; the output always reports the seed that was used. Fix wrong observed claims; report wrong intended ones or propose a change.

## Reading the models

`mage render` writes a Markdown page for each model at `.mage/<model>/README.md` (for example `.mage/structural/README.md`): the model card, then a table of claims grouped by kind with status, authority and the code each one points at. Read those. The JSON files are the source of truth and the pages start with a "generated, do not edit" notice, because they are overwritten on every render. Rendering twice in a row changes nothing, so the pages are safe to commit.

## How anchors are classified

For each anchored range, `mage status` looks for the anchored text (whitespace-insensitive) in the file, nearest to the recorded lines first:

- **fresh**: the text is at the recorded lines.
- **moved**: the text is elsewhere in the same file, or in the file's renamed path. The anchor is re-pointed.
- **broken**: the file is missing (and no rename is found), the file is empty, or the text cannot be found anywhere and the recorded range lies wholly beyond the end of the shortened file (its first line is past the last line).
- **changed**: the file exists and the text cannot be found, but the recorded range still starts inside the file. This includes a range that now only partly lies past the end.

A claim takes the worst result of its anchors. `changed` makes an observed claim `stale` and an intended claim `conflict`; `broken` makes an observed claim `broken` and an intended claim `conflict`. When every anchor of a `stale`, `broken` or `conflict` claim matches again (the code was reverted or restored, or the text only moved), the next `mage status` returns the claim to `current`. Claims that are `proposed`, `retired` or have no evidence are never checked.

## Checking a run (story 37)

There is no tooling for comparing a model before and after an agent run. Do it by hand: save the output of `mage status --json` before the run and again after it, and compare the `summary`, `findings` and per-claim `status` fields. Stale or broken claims in the area the agent worked on should be repaired, and nothing outside it should have changed.

## Enabling CI

A pre-commit hook or CI job runs the same checks for commits that no agent was involved in. `templates/pre-commit.yaml` and `templates/mage-check.yml` in the mage package hold ready-made versions with step-by-step "How to enable" notes at the top. They run:

```bash
mage validate           # fails on malformed model files (exit 2)
mage status --strict    # fails on stale, broken or conflicting claims, unproposed edits to rules, pending models, and anchors that moved
mage render --check     # fails if a committed view is missing or no longer matches its model
```

Exit codes: 0 ok, 1 findings, 2 malformed input. Findings for plain `mage status` are stale, broken or conflicting claims, unproposed edits to intended claims, and models listed as `pending` in the manifest. `--strict` additionally fails when an anchor merely moved (a line shift or a rename). That is deliberate: `mage status` re-points moved anchors by rewriting `.mage/*.json`, so a moved anchor in CI means the committed model is out of date and the re-pointed file should be committed. A failing check means a model needs repair; run the `mage-maintain` skill (or ask an agent to) and commit the result. If only `render --check` fails, run `mage render` and commit the pages.

## Setting up

```bash
pip install mage     # or: uv tool install mage
cd your-repo
mage init
```

`mage init` is safe to run again; it never overwrites your edits. It creates `.mage/`, copies the skills into `.agents/skills/`, and appends a short section to `AGENTS.md` (creating it if needed) and, if the repository already has a `CLAUDE.md`, to that file too (it never creates `CLAUDE.md`). The section carries a marker, so running `mage init` again does not add it twice. The next time an agent works in the repository it bootstraps the models.

## Command summary

| Command | What it does |
|---|---|
| `mage init` | Scaffold `.mage/`, install the skills, add the agent instructions. |
| `mage status [--since REV] [--paths P...] [--strict] [--json]` | Check anchors, re-point moved ones, mark stale or broken ones, list open proposals and unproposed rule edits. |
| `mage anchor PATH:START-END` | Print the evidence object for a line range. |
| `mage validate` | Check every model file against its schemas. |
| `mage render [--check]` | Regenerate the Markdown views, or verify them without writing. |
| `mage audit --sample N [--seed S]` | Pick random current claims, with code, to re-verify. |
| `mage propose ...`, `mage accept ID`, `mage reject ID --reason R` | File, accept or reject a change to an intended claim. |

Every command prints JSON (except `status` without `--json`), accepts `--help` with an example, and exits 0 (ok), 1 (findings) or 2 (malformed input).
