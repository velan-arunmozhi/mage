---
name: mage-maintain
description: >-
  Keep the repository's mage models (.mage/) built and true while you work. Use at the
  start and end of every task in a repo that has mage installed or an AGENTS.md section
  about .mage/: bootstrap missing models, repair stale claims before relying on them,
  repair the claims your own change invalidated, and file proposals for rule changes.
---

# Maintain the models

The models in `.mage/` are lists of **claims**. Each claim states one fact about the code and
carries **evidence anchors** (file, lines, fingerprint) that the `mage` CLI re-checks. You do
the reading and the writing; the CLI only tracks evidence. A stale model that nobody repaired
is worse than none, so a task is not done until the models are true again.

Two kinds of claim, which you treat differently:

- `observed`: describes what the code does. If the code changed or the claim was wrong, fix the claim.
- `intended`: states a rule the code should follow. Never edit an intended claim to match the code.
  If code and rule disagree, the code is the suspect; tell the engineer, or file a proposal if the rule looks outdated.

Every CLI command prints JSON, takes `--help`, and exits 0 (ok), 1 (findings) or 2 (malformed input).
If `mage` is not installed, say so and stop; do not hand-edit anchors or hashes.

## 1. At task start

Note the starting revision: `git rev-parse HEAD`. Call it `START`.

1. Run `mage status --json`. If `.mage/` does not exist, run `mage init` first.
2. **Bootstrap.** If `structural` or `ownership` is `pending` in `coverage`, build it now with
   [`../structural/SKILL.md`](../structural/SKILL.md) or [`../ownership/SKILL.md`](../ownership/SKILL.md).
   Build structural first, since ownership reuses its component ids. Done when both models are
   `built` or `partial` in `.mage/manifest.json`, `mage validate` exits 0, and `mage status` runs on them.
3. **Repair what the task touches.** Run `mage status --paths <files and directories the task involves> --json`.
   For every claim in `findings` (`stale`, `broken`, `conflict`), re-read the anchored code and then:
   - observed and stale: rewrite the claim body and re-anchor with `mage anchor <path>:<start>-<end>`; set `status` to `current`.
   - observed and broken: re-anchor to where the code went, or set `status` to `retired` if the fact no longer exists.
   - intended and conflict: do not change the claim. Decide whether the code violates the rule (report it) or the rule is outdated (file a proposal, see step 2).
   Done when `mage status --paths ...` lists no `stale`, `broken` or `conflict` claim that you have not
   either repaired or explicitly reported to the engineer.
4. **Build pending models the task needs.** If the task is about states and transitions (behavioral), rules
   and permissions (decision), what happened and why (provenance) or measured quantities (measurement)
   and that model is `pending`, build it with its skill. Leave other pending models alone.

## 2. During the task

- **Cite claim ids** (for example `structural.api--IMPORTS--db`) when you rely on a claim in your reasoning, plan or final answer.
- **A wrong observed claim:** fix it now, re-anchored, rather than working around it.
- **An intended claim you think is wrong or outdated:** leave it as is and file a proposal. Run `mage propose --help` for the forms:
  `mage propose --claim <id> --body '<new body JSON>' --rationale "<why>" --evidence <path>:<start>-<end>`
  (or `--retire`, or `--add '<claim JSON>'` for a new rule). The `--evidence` anchors become the claim's anchors if
  accepted, so point them at the code that justifies the new rule. A human resolves it with `mage accept <id>` or
  `mage reject <id> --reason ...`; you never run those yourself. `mage propose --list` shows open proposals.
  Editing an intended claim's JSON directly is a violation: `mage status` flags it as `unproposed_intended_changes`
  and exits 1. This detection compares against the last commit, so do not commit a direct edit to make it go away.
- **A missing fact you needed and had to discover:** add it as a new observed claim with an anchor, so the next agent does not rediscover it.
- Absence of a claim is unknown, not proof that no dependency exists.

## 3. At task end

1. Run `mage status --since START --json`. This lists claims anchored in files you changed (including uncommitted edits).
2. Repair every `stale`, `broken` or `conflict` claim as in 1.3. `moved` anchors are re-pointed automatically; no action. Add or retire claims for relationships your change created or removed.
3. Run `mage validate`. Done when it exits 0.
4. Run `mage render` so the Markdown views match the JSON.
5. Re-run `mage status --since START --json`; `unproposed_intended_changes` must be empty. Done when `findings` is empty or each remaining item is reported to the engineer in your final message.
6. Commit the `.mage/` changes in the same commit as the code change they describe.

## Spot checks

`mage audit --sample N` prints N random `current` claims with their code snippets and locations (add `--seed` to
repeat a pick). When the engineer asks for an audit, or at the end of a long task, re-read each sampled claim against its
code. Anchors only notice that text changed; this catches claims that were wrong from the start or whose meaning
drifted. Fix a wrong observed claim, and report a wrong intended claim or file a proposal.

## Writing claims

Follow the output contract in each model skill. In short: one relationship or fact per claim, a stable
`id`, `status: current`, `verified_rev` set to `git rev-parse HEAD`, and `evidence` produced by
`mage anchor`, never a hash you computed. Anchor the smallest lines that prove the claim (the import line, the
call site, the guard). Intended claims may have empty evidence; observed claims may not. Record `notes` for
rationale, and set the model's `coverage` in `.mage/manifest.json` to `built` or `partial`.
