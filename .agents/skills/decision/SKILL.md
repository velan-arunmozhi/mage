---
name: decision
description: >-
  Apply the MAGE Decision Model to declare what a system may do: the alternatives and
  the rules that permit, require, or forbid them. Use for permission and policy
  questions — who may act on what, which call or path edges are sanctioned, which
  option combinations are valid — and when replacing a decision duplicated across
  implementation sites with an explicit decision table, access-control matrix, policy
  graph, feature model, or constraint system.
---

# Decision Model

Use this skill when the engineering question is normative:

> What may this system do, which alternatives are admissible, and which are forbidden?

The models before this one were descriptive: they say what the system *is* or *does*. A
decision model says what the system *may* do. It is distinct from:

- **Structural modeling:** what exists, how it connects, and the permissions its declared
  architecture sanctions — [`../structural/SKILL.md`](../structural/SKILL.md).
- **Behavioral modeling:** which states and transitions can occur; a transition being
  possible is not a permission to take it —
  [`../behavioral/SKILL.md`](../behavioral/SKILL.md).
- **Ownership:** whether an actor holds a valid current claim, beyond role permission —
  [`../ownership/SKILL.md`](../ownership/SKILL.md).
- **Provenance:** what actually happened — [`../provenance/SKILL.md`](../provenance/SKILL.md).
- **Measurement:** what quantity was observed against which declared bound —
  [`../measurement/SKILL.md`](../measurement/SKILL.md).
- **Alignment:** what turns a declared rule into a control —
  [`../../inactive/self-governance/alignment/repertoire.md`](../../inactive/self-governance/alignment/repertoire.md).

A structural edge and a decision edge draw identically and mean opposite kinds of thing:
`A → B` as a structural edge says "A calls B," a fact about what happens; the same
arrow as a decision edge says "A **may** call B," a rule about what is permitted.

**The absence carries the weight.** A missing structural edge means "no such call
happens." A missing decision edge means "no such call is allowed." That gap between
the two readings is the reason this model exists, and it is the test that keeps the
families apart: a structural slice may *cite* a sanctioned edge, but a permission the
code has to ask about is owned here.

The local repertoire carries declared architectural intent as one column of
*structure and boundaries*; this skill owns the case where the permission is the
engineering question itself — [`repertoire.md`](../../inactive/self-governance/modeling/repertoire.md),
moves in [`moves.md`](../../inactive/self-governance/modeling/moves.md).

## Core rule

Two obligations, and neither is optional.

1. **Enumerate; absence is a verdict.** Every alternative the system can present appears
   in the model with an explicit verdict — permitted, required, or prohibited. Derive the
   case space from the dimensions the verdict turns on — who acts, on what, doing what,
   under which conditions — and cover every combination the system can present. An
   unenumerated case is not undecided in effect: it is decided by whatever the
   implementation does. Declare what happens to a case the model does not cover, and
   justify any allow-by-default.
2. **Preserve every distinction the question requires.** List the facts the decision
   question depends on; the representation must carry each one through to the verdict.
   A reduction that drops a fact the code holds is a representation failure, not an
   information-availability failure, even when the conditional it feeds is locally
   correct.

## 1. Establish the question and scope

- State the question in the normative mood, naming the subject, the object, the action,
  and the conditions. "May this user submit this document, and under which authority?"
  is a decision question; "how is the user's authority computed?" is a structural one.
- Enumerate the decision sites: every place the decision is actually made — server,
  client, CLI, background job, cached preflight, migration, admin tool. A decision with
  no model is duplicated by definition, so this site list is the work list.
- Look for an existing authority before authoring one: a requirements or constraint
  provider, a policy document, a configuration file, a historical decision record. A
  repository is not automatically the model of intent; it tells you what implementation
  exists. See
  [`../../inactive/self-governance/system/model-access.md`](../../inactive/self-governance/system/model-access.md).
  When one exists, reuse and cite it rather than restating it — a second editable copy is
  a second source of disagreement.
- Where the policy is genuinely unsettled, do not invent it. Mark the model `proposed`
  and name the open decision. Permission recorded before it is settled becomes a gate
  over a guess.

## 2. Check saved claims before extracting

The decision model lives in `.mage/decision.json` (a model card plus a list of claims; field
descriptions in `schemas/decision.schema.json` in the mage package, enforced by `mage validate`).
Skill instructions stay under `.agents/skills/<model>/`; the repository-specific model stays under `.mage/`.
Use a project's own location when it already has one.

1. Run `mage status --json`. It re-checks every anchor against the code, re-points anchors whose code only
   moved, and marks changed code `stale` or `broken` (or `conflict` for an `intended` rule). File existence,
   timestamps and a matching commit do not establish freshness; anchors do.
2. Reuse `current` claims. Repair `stale` and `broken` ones in the task's scope as
   [`../mage-maintain/SKILL.md`](../mage-maintain/SKILL.md) describes. Never rewrite an `intended` claim to match
   the code; a mismatch is a finding, and a rule that looks outdated goes through `mage propose`.
3. Reuse the identities the structural model already mints. A subject that is already a
   component in `.mage/structural.json` is the same subject here; a decision that joins two
   components is only queryable when both sides carry the same ID.
4. Expand coverage only where the question requires it, and bootstrap missing claims without
   overwriting unrelated or user-authored ones.

## 3. Choose the form, then close the case space

Permission has several familiar shapes. What unifies them is not their form but their
mood, so pick the smallest form that answers the question and do not stop there.

| The policy is a function of… | Use |
| --- | --- |
| A small set of conditions mapped to actions | a decision table |
| Which subject may act on which object | an access-control matrix |
| Which call, path, or service edges are permitted | a policy graph |
| Which combinations of options are valid | a feature model |
| Which assignments are admissible | a constraint system |

Whichever form you pick, every alternative carries a verdict and the enumerated case
space is closed. An open-ended case space is not a decision model.

Graph-shaped models get one rule of their own: an absent edge is a prohibition, so the
node set and the edge set are both part of the declaration. A completeness check can
then require every gated edge to be specified before anything is wired — and that check
governs the *declaration's* internal consistency, not the calls that follow from it.

## 4. Record each alternative with a verdict

Write `.mage/decision.json`: a model card plus one claim per fact. Adapt to an existing project
convention only if one exists, and keep the same fields. Do not add a claim you have not inspected.
Work one decision subject at a time and save after each.

```json
{
  "model": "decision",
  "card": {
    "question": "May a customer be refunded, and under which authority?",
    "scope": "src/billing/refund.py and its callers; excludes admin tooling",
    "exclusions": ["how the refund amount is computed"]
  },
  "claims": [
    {
      "id": "decision.refund--small-amount-permitted",
      "model": "decision",
      "kind": "RULE",
      "body": {"subject": "refund", "case": "amount <= 50", "verdict": "permit",
               "source": "docs/refund-policy.md section 2"},
      "authority": "intended",
      "status": "current",
      "evidence": [{"path": "docs/refund-policy.md", "start_line": 10, "end_line": 12, "snippet_hash": "<from mage anchor>"}],
      "verified_rev": "<git rev-parse HEAD>"
    }
  ]
}
```

- **Kinds.** `RULE`: one case of the policy and its verdict (`permit`, `forbid` or `require`), so the
  enumerated case space is one claim per case, and a case absent from the claims is a gap, not a pass.
  `DEFAULT`: the verdict for a case the model does not cover, with its source. `SITE`: a place where the
  decision is actually made, with `consumes_model` false when it duplicates the logic (a correspondence gap,
  recorded as a fact about the site rather than a defect). `PROPERTY`: a checkable safety or liveness rule
  (set `property_type`).
- **Authority.** A policy taken from a requirements or policy document is `intended`: name the document in
  `source` or `notes`, anchor the lines that state it, and leave `evidence` empty only when nothing in the
  repository states it. What an implementation actually does at a site is `observed` and needs an anchor. Where
  the policy is genuinely unsettled, do not invent it: record the open question in the card `scope` or `notes`
  and do not add a verdict.
- **Evidence.** Produce every anchor with `mage anchor <path>:<start>-<end>`; never hash by hand.
- **Ids.** Stable and unique across all models: `decision.<subject>--<case-slug>` works; use the structural
  component id for `subject` where one exists.
- **Coverage.** Set `models.decision.coverage` in `.mage/manifest.json` to `built`, or `partial` with the next
  unresolved subject in the card `scope`. On a read-only filesystem, return the JSON and say it was not saved.

A Mermaid diagram is worth adding to answers where the form is a graph or a wide table; `mage render` generates
the readable page from the JSON, so do not hand-write a second copy. Conventions:
[`../../inactive/self-communicate/drawing/diagrams.md`](../../inactive/self-communicate/drawing/diagrams.md).

## 5. Validate before relying on the model

Run `mage validate` (schema, verdict and kind values, unique ids) and then `mage status`. Done when
`validate` exits 0 and every claim you wrote is `current`. Then the semantic checks below, which the CLI
cannot do.

Once permission is declared, the claims a policy designer wants become checkable. Run
the checks the question warrants, and name the ones you did not.

- **Permitted or forbidden:** every enumerated case carries a verdict, and no case is
  silently absent.
- **Mutual exclusion:** no two alternatives are both fireable on the same case with
  contradictory verdicts.
- **Prerequisites:** a permitted alternative's required conditions are themselves
  satisfiable in the declared domain.
- **Internal consistency:** no contradiction, no unreachable rule, no case that decides
  nothing.
- **Completeness:** every case the system can present is covered; an uncovered case is
  reported, not passed by default.
- **Least privilege:** no alternative is permitted beyond what its case requires.
- **Correspondence:** each decision site reaches the model's verdict for the same case.
  This compares an observed fact with a declared rule; where they disagree, report the
  divergence rather than assuming which side is wrong.

**Correspondence is not correctness.** Agreement establishes that the implementation
matches the declared intent; it does not establish that the intent was the right rule.
A faithfully obeyed rule can still be the wrong rule, and no analysis of this model
decides that. Where a rendered status, a cached preflight, or a summary count is still
consulted as an authority for the decision, that is a finding regardless of what the
model says.

Separate the checks you executed from the checks you are suggesting. Report concrete
evidence and coverage for every result, and describe a rule as enforced only where a
mechanism actually rejects violations.

## 6. Answer from the model, and hand off the control

- Lead with the requested answer, then name the cases, the verdicts, the authority that
  declared them, and the consequential unknowns.
- State whether the model was created, reused, or refreshed. List the saved paths, the
  inspected scope, and the coverage left unfinished.
- Hand other skills stable IDs, model paths, evidence, findings, and freshness. Read
  [`../../inactive/self-governance/SKILL.md`](../../inactive/self-governance/SKILL.md),
  [`../../inactive/self-operations/SKILL.md`](../../inactive/self-operations/SKILL.md), and
  [`../../inactive/self-communicate/SKILL.md`](../../inactive/self-communicate/SKILL.md) before assuming their
  interfaces.
- Derive subjects, conditions, and verdicts from the target repository. Do not transfer
  a policy from another project, and do not import a plausible rule set because it is
  conventional.
- Do not claim token savings, lower latency, or benchmark improvement without measured
  evaluation; the measures and their required fields live in
  [`../measurement/SKILL.md`](../measurement/SKILL.md).
- Work one decision at a time. A model spanning every permission in the system is
  unreadable and unenforceable; save progress before expanding scope, and deliver a
  partial checkpoint rather than a claim of completion.

## MAGE alignment

The decision model states what is permitted. Alignment gives the declaration authority:

```text
MODEL: the declared alternatives and their verdicts, closed over the case space
ALIGN: an observed decision site must reach the model's verdict for the same case
CHECK: a validator or gate rejects a case the model prohibits
```

This skill produces a model and findings; it does not itself enforce the policy it
represents. Deciding which declared rule deserves a control is an Alignment decision —
[`../../inactive/self-governance/alignment/repertoire.md`](../../inactive/self-governance/alignment/repertoire.md).

A decision model is not a runtime firewall. Its internal checks hold the declaration,
not the system; whether real calls stay on the declared edges is the correspondence this
skill hands to Alignment.
