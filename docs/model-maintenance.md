# Keeping mage models true

This page explains how mage models are built and kept in step with the code. It assumes you have never seen mage. First draft: the commands `render`, `audit`, `propose`, `accept` and `reject`, and the CI check, are described here as they will work; they land in later phases.

## What is a model?

A **model** is a short, structured description of one aspect of your codebase, written down once so that nobody (human or coding agent) has to re-derive it from the source every time. Mage defines six:

| Model | Question it answers |
|---|---|
| Structural | What are the parts and how do they depend on each other? |
| Ownership | Who or what owns each part or resource? |
| Behavioral | What states can a component be in, and which transitions are allowed? |
| Decision | What rules and policies govern behavior? |
| Provenance | What caused a change, and who or what made it? |
| Measurement | What is measured about the system, and how? |

A model is a list of **claims**. A claim is one statement, such as "the `api` package imports the `services` package". Models live in the `.mage/` folder at the root of your repository.

## Why models go stale

Code changes every day and prose does not notice. A model that says "`api` imports `services`" stays on the page after someone rewrites that import. Nothing turns red. An agent or engineer who trusts the model now reasons from something false, which is worse than having no model at all.

Mage deals with this in two layers:

- **Anchors** catch change. Every claim points at the code that supports it, and the `mage` tool re-checks that code. This is mechanical and works in any programming language.
- **Re-checking** catches mistakes. Agents re-read the claims they rely on, and `mage audit` (later phase) samples current claims at random for re-verification. This finds claims that were wrong from the start or whose meaning changed while the text did not.

## Glossary

- **Claim.** One atomic statement in a model, with an id (for example `structural.api--IMPORTS--services`).
- **Evidence anchor.** A claim's pointer to its code: file, line range, and a fingerprint (hash) of those lines with whitespace ignored.
- **Authority.** `observed` claims describe the code; when the code changes, the claim is fixed. `intended` claims state a rule the code should follow; when the code diverges, the code is flagged and a person decides.
- **Status.** `current` (verified), `stale` (the anchored code changed), `broken` (the anchored code is gone), `conflict` (code changed under an intended claim), `proposed` (awaiting review), `retired` (kept for history).
- **Coverage.** Per model: `built`, `partial` or `pending` (not started). Recorded in `.mage/manifest.json`.
- **Proposal.** A suggested change to an intended claim, waiting for an engineer to accept or reject it.
- **Model card.** The header of a model file: its question, its scope, and what it leaves out.

## Life of a claim

1. **Bootstrap.** An agent reads `src/api/handlers.py` and records the claim "`api` IMPORTS `services`", anchored to the import line (line 3). `mage anchor src/api/handlers.py:3-3` produced the fingerprint. Status: `current`.
2. **The code moves.** Someone adds ten lines above the import. `mage status` finds the same text further down and re-points the anchor. The claim stays `current`; nobody has to do anything.
3. **The code changes.** The import now reads `import db`. The text differs, so `mage status` marks the claim `stale`. On its next task in that area, the agent re-reads the code and repairs the claim to "`api` IMPORTS `db`", re-anchored, back to `current`.
4. **A rule is involved.** Suppose the repository also has an intended claim "`api` must not import `db`". Step 3 would turn that claim into `conflict` instead. The agent does not edit the rule to match the code. It tells the engineer about the violation. If the rule is really outdated, the agent files a proposal.

## What an agent does

Every task in a mage-enabled repository follows the `mage-maintain` skill (the `AGENTS.md` snippet that `mage init` adds points agents at it):

1. **Start.** Run `mage status`. If `.mage/` has no models yet, build the structural and ownership models. Repair stale claims in the part of the code the task touches. Build any other model the task needs and that is still pending.
2. **During.** Cite claim ids when relying on a model. Fix observed claims found to be wrong. File proposals for intended claims instead of editing them.
3. **End.** Run `mage status --since <start revision>` to list the claims the change invalidated, repair them, run `mage validate` and `mage render`, and commit the model changes in the same commit as the code.

The agent does the reading and writing. The `mage` tool never parses code; it only fingerprints, tracks and validates.

## Reviewing proposals as an engineer

When an agent thinks a rule is wrong, it runs `mage propose` with its reasoning and evidence. Nothing changes in the model until you decide.

1. List the open proposals (they appear in `mage status` and under `.mage/proposals/`). Each shows the claim, the suggested change, the rationale and the supporting code.
2. Accept with `mage accept <id>` to apply the change, or reject with `mage reject <id>` to keep the rule. Either way the decision is recorded.
3. A rule that conflicts with the code is a finding for you, not for the agent: either fix the code or accept a proposal that changes the rule.

Never edit an `intended` claim by hand to silence a conflict; use a proposal so the history shows who decided.

## Reading the models

`mage render` writes a Markdown page next to each model (`.mage/structural.md`). Read those. The JSON files are the source of truth and the Markdown is overwritten on every render, so do not edit it.

## Enabling CI

A pre-commit hook or CI job (later phase) runs the same checks for commits that no agent was involved in:

```bash
mage status --strict    # fails on stale, broken or conflicting claims and pending models
mage validate           # fails on malformed model files
mage render --check     # fails if a committed page no longer matches its model
```

Exit codes: 0 ok, 1 findings, 2 malformed input. A failing check means a model needs repair; run the `mage-maintain` skill (or ask an agent to) and commit the result.

## Setting up

```bash
pip install mage     # or: uv tool install mage
cd your-repo
mage init
```

`mage init` is safe to run again; it never overwrites your edits. It creates `.mage/`, copies the skills into `.agents/skills/`, and appends a short section to `AGENTS.md` (creating it if needed). The next time an agent works in the repository it bootstraps the models.
