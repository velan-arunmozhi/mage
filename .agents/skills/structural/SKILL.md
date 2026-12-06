---
name: structural
description: >-
  Apply the MAGE Structural Model to build, reuse, and incrementally refresh an
  evidence-backed account of a codebase: what parts exist, how they connect, and which
  dependencies are permitted. Use for repository architecture questions, component and
  dependency mapping, architectural boundaries, structural change impact, and
  bootstrapping persistent structural knowledge for coding agents.
---

# Structural Model

Use this skill when the engineering question is about what exists:

> What are the parts of this system, how do they connect, and which connections are sanctioned?

Structural modeling represents parts and permitted relationships. It is distinct from:

- **Behavioral modeling:** which states and transitions may occur.
- **Decision modeling:** what is permitted, required, or prohibited —
  [`../decision/SKILL.md`](../decision/SKILL.md).
- **Provenance:** what actually happened — [`../provenance/SKILL.md`](../provenance/SKILL.md).
- **Measurement:** what quantity was observed against which declared bound —
  [`../measurement/SKILL.md`](../measurement/SKILL.md).
- **Search and reading:** the raw repository facts a structural model is extracted from.

The model family this skill instantiates is *structure and boundaries*, described in
[`../../inactive/self-governance/modeling/repertoire.md`](../../inactive/self-governance/modeling/repertoire.md).
Two engineering moves apply most often: **make dependencies queryable** and **check
correspondence** ([`../../inactive/self-governance/modeling/moves.md`](../../inactive/self-governance/modeling/moves.md)).

## Core rule

Preserve only the structure needed to answer an engineering question. Exclude execution
histories, state transitions, timings, and retry sequences; those belong to other models.
Do not build the whole picture because the question happens to span it.

## 1. Establish the question and scope

- Identify the repository root and follow its applicable agent instructions.
- Use the structural question to select a subsystem. When asked to bootstrap a repository
  with no specific question, start with: "What are the major components, their
  responsibilities, and the boundaries between them?"
- Read file listings, package and workspace manifests, entry points, registrations,
  architecture documents, and existing model indexes before reading implementation bodies.
  Prefer `rg --files` and targeted searches; use equivalent tools where unavailable.
- Reuse existing component identities and authoritative declarations. Do not infer an
  architectural role from a folder name.
- Model services, packages, modules, interfaces, stores, and external systems at one
  consistent granularity. Descend to classes and functions only when the question requires it.
- Do not modify application code, add enforcement gates, or redesign the architecture during
  extraction unless that work was separately requested.

## 2. Check saved claims before extracting

The structural model lives in `.mage/structural.json` (a model card plus a list of claims; field descriptions in
`schemas/structural.schema.json` in the mage package, enforced by `mage validate`).
Skill instructions stay under `.agents/skills/<model>/`; the repository-specific model stays under `.mage/`.
Use a project's own location only when it already has one.

1. Run `mage status --json`. It re-checks every anchor against the code, re-points anchors whose
   code only moved, and marks changed code `stale` or `broken`. File existence, timestamps and a
   matching commit do not establish freshness; anchors do.
2. Reuse `current` claims. Repair `stale` and `broken` ones in the task's scope as
   [`../mage-maintain/SKILL.md`](../mage-maintain/SKILL.md) describes. Expand coverage only where the question requires it,
   and never overwrite unrelated or authored claims.
3. Treat an absent relationship outside inspected coverage as unknown, never as proof that no
   dependency exists. Check the recorded discovery roots (in the model card `scope`) for new or
   deleted files, manifests and registrations, which can introduce components and relations.

## 3. Extract components, relationships, and boundaries

- Derive observed structure from source, imports, build references, routes, dependency
  injection registrations, schemas, or explicit composition declarations. Use existing parsers
  and extractors where they exist. A text search yields candidates that require inspection, not
  a language-aware dependency analysis.
- Give each entity a stable ID, preferably an existing canonical identifier; otherwise a
  documented qualified component name. Preserve IDs through renames once continuity is
  established, and record aliases.
- Attach an evidence anchor to every observed relationship: repository-relative path, line range,
  fingerprint, and the symbol or configuration key where one exists (all produced by `mage anchor`).
  `mage status` re-resolves anchors against current source, so line numbers may shift safely.
- Distinguish observed implementation, declared intent, and inference. Record unresolved
  dynamic imports, reflection, generated code, and indirect calls explicitly. Do not invent an
  edge to make a diagram look complete.
- Type the relations rather than flattening everything into "depends on": `CONTAINS`,
  `IMPORTS`, `CALLS`, `IMPLEMENTS`, `READS`, `WRITES`, `DATA_FLOW`, `CONTROL_GATE`,
  `CROSS_SERVICE`. Define any additional type locally.
- State direction. `CONTAINS` runs parent to child. Imports, calls, implements, reads, and
  writes run actor to target. Data flow runs producer to consumer. A control gate runs from the
  signal producer to the gated computation. A cross-service edge runs from payload sender to
  receiver. An import is not proof of a call or of a payload transfer.
- Where computations declare produced and consumed facets, derive payload edges from the
  produces-consumes intersection and control edges from the produces-consumes-for-control
  intersection. Inspect evidence for inferred read and write composition when no declarations
  exist.
- For mutation-focused questions, classify effects as typed or bounded patch, direct edit,
  read-only, or unknown — and only where the evidence supports the classification. A direct
  editor is not automatically a defect.
- Keep observed edges separate from permitted ones. Record sanctioned interfaces, forbidden
  bypasses, and exceptions only from authoritative project intent, with citations. Where intent
  is missing, say it is unspecified and label any recommendation as proposed.

## 4. Save the model as JSON claims

Write `.mage/structural.json`. Adapt it to an existing project convention only if one exists, and
keep the same fields. Do not add a claim you have not inspected.

```json
{
  "model": "structural",
  "card": {
    "question": "What are the major components, their responsibilities, and the boundaries between them?",
    "scope": "src/ (backend); excludes tests and vendored code",
    "exclusions": ["runtime behavior", "state transitions"]
  },
  "claims": [
    {
      "id": "structural.api--IMPORTS--services",
      "model": "structural",
      "kind": "IMPORTS",
      "body": {"source": "api", "target": "services", "meaning": "handlers delegate business logic"},
      "authority": "observed",
      "status": "current",
      "evidence": [{"path": "src/api/handlers.py", "start_line": 3, "end_line": 3, "snippet_hash": "<from mage anchor>"}],
      "verified_rev": "<git rev-parse HEAD>"
    }
  ]
}
```

- **One relationship per claim.** `kind` is one of the relation types in section 3; `body` has
  `source` and `target` component ids and optional `meaning` and `facet`. Declare a component by its
  `CONTAINS` claim from its parent and put its responsibility in `meaning`.
- **Claim ids** are stable and unique across all models: `structural.<source>--<KIND>--<target>`
  works. Keep an id through a rename and record the old name in `notes`.
- **Evidence from the CLI.** Run `mage anchor <path>:<start>-<end> [--symbol NAME]` and paste its
  output. Anchor the smallest lines that prove the claim: the import line, the call site, the
  registration. Never compute a hash by hand.
- **Authority.** Observed implementation is `observed` and needs at least one anchor. A sanctioned
  interface, forbidden bypass or exception from authoritative project intent is an `intended` claim:
  cite the document in `notes`, anchor it if a file states it, and leave `evidence` empty only when
  nothing in the repository does. Where intent is missing, say it is unspecified; do not invent a rule.
- **Inference.** Record dynamic imports, reflection and generated code as `notes` on the nearest
  claim. Do not make an edge out of them.
- **Coverage.** Set `models.structural.coverage` in `.mage/manifest.json` to `built`, or `partial`
  with the next unresolved region in the model card `scope`. Save after each completed slice so a
  context reset resumes from the file. On a read-only filesystem, return the JSON and say it was not saved.

A small Mermaid diagram is worth adding to answers where it clarifies a boundary; `mage render`
generates the readable pages from the JSON, so do not hand-write a second copy. Diagram conventions
live in [`../../inactive/self-communicate/drawing/diagrams.md`](../../inactive/self-communicate/drawing/diagrams.md).
Do not copy whole source files into the model.

## 5. Validate before relying on the model

- Run `mage validate` (schema, relation types, unique ids) and then `mage status`. Done when
  `validate` exits 0 and every claim you wrote is `current`.
- Check that every `source` and `target` id appears in a `CONTAINS` claim or is a declared external
  system, and that each claim's anchors resolve to the code that shows the relationship.
- Reconcile derived declarations with their source inside the inspected domain. A disconnected
  node or an unexpectedly sparse edge set is a possible coverage gap, not automatically a defect.
- Compare observed dependencies against `intended` claims. Report confirmed violations,
  conflicting intent, and unresolved cases separately.
- Inspect cycles only where they are relevant, and call one a violation only when an
  authoritative rule forbids it.
- Separate the checks you executed from the checks you are suggesting. Report concrete evidence
  and coverage for every result.
- Structural correspondence is narrower than architectural correctness. An anchor can resolve
  and still support a mistaken interpretation; inspect semantics when the task depends on them.

## 6. Answer from the smallest verified slice

- Lead with the requested answer, then name the relevant components, relationships, source
  evidence, and consequential unknowns.
- For a change-impact question, traverse the relevant incoming and outgoing relation types,
  separate direct impact from possible transitive impact, and name the traversal limits. Do not
  claim that every dependent is affected at runtime.
- State whether the model was created, reused, or refreshed. List the saved paths (`.mage/structural.json`), the
  inspected scope, and the coverage left unfinished.
- In a large repository, use a shallow component index and targeted slices rather than loading
  the entire model or codebase. Save progress before expanding scope. When a requested full map
  exceeds the available work budget, deliver a clearly partial checkpoint — not a claim of
  completion.
- Hand other skills stable IDs, model paths, evidence, findings, and freshness. Read
  [`../../inactive/self-governance/SKILL.md`](../../inactive/self-governance/SKILL.md),
  [`../../inactive/self-operations/SKILL.md`](../../inactive/self-operations/SKILL.md), and
  [`../../inactive/self-communicate/SKILL.md`](../../inactive/self-communicate/SKILL.md) before assuming their
  interfaces.
- Derive component names, counts, and architecture from the target repository. Do not transfer
  assumptions from another project.
- Do not claim token savings, lower latency, or benchmark improvement without measured
  evaluation; the measures and their required fields live in
  [`../measurement/SKILL.md`](../measurement/SKILL.md).

## MAGE alignment

The structural model states what the architecture is. Alignment gives a declared boundary
authority:

```text
MODEL: declared components, their seams, and the permitted dependencies across them
ALIGN: an observed edge must correspond to a permitted one
CHECK: a boundary lint or admission gate rejects a crossing with no sanctioning rule
```

Describe an architectural rule as enforced only where a mechanism actually rejects violations.
This skill produces a model and findings; it does not itself enforce the architecture it
represents. Deciding which declared boundary deserves a control is an Alignment decision —
[`../../inactive/self-governance/alignment/repertoire.md`](../../inactive/self-governance/alignment/repertoire.md).
