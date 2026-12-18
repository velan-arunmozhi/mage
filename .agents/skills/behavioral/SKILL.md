---
name: behavioral
description: >-
  Apply the MAGE Behavioral Model to what may happen to a component and in what
  order. Use for execution order, state lifecycles, finite-state machines, crash
  recovery, race conditions, and whether a state transition is legal or forbidden.
  Extracts states, permitted and forbidden transitions with code anchors, and
  checkable safety and liveness invariants as claims in `.mage/behavioral.json`, so
  later questions reuse them instead of re-reading source.
---

# Behavioral Model

What may happen, and in what order?

## When to Use This Skill
Use this skill whenever a task asks about execution order, state lifecycles, crash recovery, race conditions, or whether a state transition is legal.

## Step 1: Check saved claims first (do not exhaust context)
1. Run `mage status --json`. It re-checks every anchor, re-points moved ones, and marks changed code `stale` or `broken`. Check `.mage/structural.json` to locate the relevant files and reuse its component ids.
2. **If `.mage/behavioral.json` has `current` claims for the component:** read them and answer from them. Do NOT grep or read raw source unless verifying a specific line.
3. Repair `stale` and `broken` claims in scope as [`../mage-maintain/SKILL.md`](../mage-maintain/SKILL.md) describes. Never rewrite an `intended` claim (for example a forbidden transition) to match the code; a mismatch is a finding, and an outdated rule goes through `mage propose`.
4. **If the component has no claims:** read ONLY its lifecycle/state files and add claims using Step 2 and Step 3.

## Step 2: How to Extract a Behavioral Model (Purposeful Reduction)
Ignore implementation noise (UI formatting, logging, helper utilities) and extract ONLY:
1. **Model Card:**
   - **Engineering Question:** What states may this component occupy, and in what order?
   - **Model:** Finite-state transition system over the component lifecycle.
   - **Property (Invariant):** What ordering rule must always hold?
   - **Quality Attribute:** (e.g., Crash-safety, lifecycle integrity, concurrency safety).
2. **States (Nodes):** every valid state/phase, anchored at its definition (`file.ts :: EnumOrVariable`).
3. **Permitted Transitions (Edges):** `from`, `to`, trigger or method, optional guard, anchored at the code that performs the move.
4. **Forbidden / Absent Transitions:** state skips or backward jumps that the system forbids (e.g., jumping from `Starting` to `Eventually` without `Ready`). A missing edge forbids a move only in a declared complete transition relation; otherwise say it is unknown.
5. **Checkable Invariants:** 1-3 safety ("bad state never reached") or liveness ("terminal state eventually reached") rules.

## Step 3: Save the model as JSON claims

Write `.mage/behavioral.json` (model card plus claims; every field is documented in `schemas/behavioral.schema.json` in the mage package and checked by `mage validate`).

```json
{
  "model": "behavioral",
  "card": {
    "question": "What states may the worker occupy, and in what order?",
    "scope": "src/worker/lifecycle.py",
    "exclusions": ["retry timing"]
  },
  "claims": [
    {
      "id": "behavioral.worker--Starting--Ready",
      "model": "behavioral",
      "kind": "TRANSITION",
      "body": {"component": "worker", "from": "Starting", "to": "Ready", "trigger": "Worker.init_done()"},
      "authority": "observed",
      "status": "current",
      "evidence": [{"path": "src/worker/lifecycle.py", "start_line": 31, "end_line": 33, "snippet_hash": "<from mage anchor>"}],
      "verified_rev": "<git rev-parse HEAD>"
    }
  ]
}
```

- **Kinds.** `STATE` (`component`, `state`), `TRANSITION` (`component`, `from`, `to`, `trigger`, optional `guard`), `FORBIDDEN_TRANSITION` (`component`, `from`, `to`), `INVARIANT` (`component`, `statement`, `property_type` of `safety` or `liveness`). One fact per claim.
- **Evidence.** Produce every anchor with `mage anchor <path>:<start>-<end> [--symbol NAME]`; never hash by hand. Anchor the smallest lines that prove the claim: the enum member, the assignment that moves the state.
- **Authority.** What the code does is `observed` and needs an anchor. A forbidden transition or invariant taken from a protocol or requirement document is `intended`: name the document in `notes`, and leave `evidence` empty only when nothing in the repository states it. Do not turn an extracted transition table into a rule the code never declared.
- **Ids.** Stable and unique across all models, for example `behavioral.<component>--<from>--<to>`; reuse structural component ids for `component`.
- **Coverage.** Set `models.behavioral.coverage` in `.mage/manifest.json` to `built`, or `partial` with the next unresolved component in the card `scope`. Run `mage validate`, then `mage render`.
