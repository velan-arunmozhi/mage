# Model handoffs and suite adapters

Read this when composing models, deciding whether to reuse a saved slice, or selecting
the behavioral or measurement file in the current suite.

## The handoff

Every model is stored as JSON claims under `.mage/<model>.json` (one shared claim schema
plus a schema per model; `mage validate` checks them). At the boundary between skills,
preserve these semantics by citing claim ids and their fields. Where a project keeps its own
format, carry the same meanings in it. Add fields only where the question needs them.

| Field | Meaning |
| --- | --- |
| Question and scope | The sub-question answered, repository/subsystem, and deliberate omissions |
| Identities | Canonical component, resource, actor, claim, artifact, operation, or run IDs needed for the join |
| Model reference | Path plus section/record ID and model version, where available |
| Claim status | Authority (`observed` or `intended`) and status (`current`, `stale`, `broken`, `conflict`, `proposed`, `retired`); inference and unknown go in `notes`, never in a claim presented as current |
| Authority source | Requirement, policy, maintainer decision, protocol, or source of an observation; unknown when absent |
| Freshness | The claim's `status`, `verified_rev` and evidence anchors (path, lines, `snippet_hash`), as `mage status` last resolved them |
| Evidence | Resolvable source/configuration anchors, observations, checks, and their versions or timestamps |
| Coverage | Inspected domain, exclusions, bounds, assumptions, and partial/complete-within-scope status |
| Findings | Conflicts, counterexamples, correspondence gaps, and unresolved questions |
| Enforcement | Actual mechanism and boundary, or proposed/advisory/absent/unknown |
| Next dependency | The question another skill must answer before the result can be used |

Claim status, freshness, and enforcement are separate axes. A fresh policy can be advisory;
a current derived graph can describe a policy violation; an old incident can be valid
history without describing current state. Preserve a record's temporal purpose: historical
intent is assessed against its historical revision, not automatically refreshed to HEAD.

## Join discipline

Reuse the same identity for the same entity. Match versions and time scopes where the
answer requires contemporaneous facts. If identity continuity is uncertain, record a
proposed mapping rather than silently merging entities. Preserve aliases through an
established rename.

Keep relation semantics intact: `CALLS` is an observation of structure, a policy verdict
is normative, a transition is possible behavior, and an operation record is realized
history. Do not substitute one for another because their diagrams use the same arrows.

Choose one owner for a reusable fact. Other models should link, query, or derive it. For
each model/implementation correspondence, declare one of three directions:

- **Derive:** implementation owns the represented fact; refresh the projection from source.
- **Generate:** a settled model owns the declaration; regenerate downstream artifacts.
- **Trace and check:** neither side determines the other; preserve resolvable anchors and
  inspect the decidable correspondences. State semantic questions that still need judgment.

These directions do not settle whether the governing obligation is correct. Do not
regenerate code from a descriptive model merely because it is structured.

## Freshness before cache reuse

Freshness is checked by the `mage` CLI, not by prose judgement. Before reusing any model:

1. Run `mage status --json` (add `--paths` for the files in play, or `--since <rev>` for what a change touched).
   For every claim it compares each evidence anchor (path, line range, whitespace-normalized
   `snippet_hash`) with the working tree, including uncommitted and untracked edits, so a matching
   HEAD is never mistaken for freshness. Results per anchor: `fresh`; `moved` (same text elsewhere
   or in a git-renamed file: re-pointed automatically, status unchanged); `changed` (text differs);
   `broken` (file or text gone).
2. Read each claim's status. `current` claims may be reused. `stale` (observed claim, anchored code changed) and
   `broken` (anchored code gone) claims are repaired by re-reading the code, re-anchoring with `mage anchor`, or
   retiring. `conflict` means the code changed under an `intended` claim: the code is the suspect, so report it;
   never edit the rule to match. `proposed` and `retired` claims are not current facts.
3. Respect authority. `observed` claims follow the code and agents fix them directly. `intended` claims prescribe
   rules and change only through `mage propose` and a human `mage accept`; `mage status` flags intended claims
   edited without an accepted proposal. An intended claim with no evidence is unverified by construction.
4. Check coverage in `.mage/manifest.json` (`built`, `partial`, `pending`). An absent claim outside the inspected
   coverage is unknown, not proof of absence. Anchors cannot see a newly added handler, file or registration, so
   check the discovery roots recorded in the model card `scope`.
5. Anchors detect changed text, not changed meaning. A claim whose anchor still resolves can have been wrong from the start
   or mean something else now. Check semantics where the answer depends on them; `mage audit --sample N` hands
   random `current` claims to an agent for exactly this re-read.

When `mage` is unavailable, inspect the smallest relevant source slice, mark freshness unknown, and say what remains
unverified. Never upgrade file existence to verified freshness.

Current ownership, measured quantities, and live state require their own dated
observations. A freshly extracted protocol does not establish which claim is valid now.
A past acquisition record or cached dashboard cannot supply missing current evidence.
Historical claims (provenance, a past incident) are assessed against their historical revision; do not "refresh"
them to HEAD, and anchor them to the record of the event rather than to code that keeps changing.

## Current suite adapters

The table describes the entrypoints as last inspected. Reinspect the selected entrypoint if its
contents change; do not treat these notes as permanent facts about every installation. Every
model skill emits claims to `.mage/<model>.json` and relies on `mage status` for freshness.

| Model | Current entrypoint | Coordination adjustment |
| --- | --- | --- |
| Structural | [SKILL.md](../../structural/SKILL.md) | Apply its index/slice/manifest contract; share its existing entity IDs. |
| Behavioral | [SKILL.md](../../behavioral/SKILL.md) | Claims: `STATE`, `TRANSITION`, `FORBIDDEN_TRANSITION`, `INVARIANT`. Run the freshness check above before answering from saved claims. Separate transitions extracted from code (`observed`) from transitions declared legal or forbidden (`intended`). |
| Ownership | [SKILL.md](../../ownership/SKILL.md) | Use claim identity and validity; obtain current observations separately; link to behavioral transitions. |
| Decision | [SKILL.md](../../decision/SKILL.md) | Claims: `RULE`, `DEFAULT`, `SITE`, `PROPERTY`. Preserve a declared case domain and default. Outside an established policy's coverage, report unknown policy rather than inventing a verdict. |
| Measurement | [SKILL.md](../../measurement/SKILL.md) | The bundle (`bundle.json`, checked by `measure.py`) owns definitions, observations, references and comparisons. `.mage/measurement.json` holds `DEFINITION`, `REFERENCE` and `COMPARISON` claims that index bundle records and anchor them, so bundle edits show up as stale. Adapt its semantics to the actual quantitative question. |
| Provenance | [SKILL.md](../../provenance/SKILL.md) | Append-only claims (`TASK`, `DECISION`, `CHANGE`, `CHECK`, `ARTIFACT`). Capture consequential history once; carry its cause, actor/run, targets, results, and evidence. |

The behavioral claims carry the metadata a state machine needs: scope in the model card, anchors,
coverage, authority and status, with analysis limits in `notes`. Separate
transitions extracted from code from transitions independently declared legal. It is
useful to model a protocol with defects; extraction does not validate its intent. A
missing edge forbids a transition only in a declared complete transition relation.

The measurement adapter retains quantities, units, scope, aggregation, windows,
denominators, separately sourced references, margin, uncertainty, and explicit missingness.
Its baseline/treatment design and fixture priorities apply when the user is running that
experiment; they are not universal requirements for cost, latency, or capacity analysis.
The document's `agent-guidance-docs/` links are not present in this repository. Name that
missing authority if the task depends on it; do not treat those paths as available tools
or silently supply experiment thresholds. Unknown values remain unknown, never zero.

## Storage and checkpoints

Use established project locations first. Defaults (all created by the model skills, none by hand):

| Output | Default |
| --- | --- |
| Each model's claims | `.mage/<model>.json` (`structural`, `ownership`, `behavioral`, `decision`, `provenance`, `measurement`) |
| Readable view of each model | `.mage/<model>/README.md`, generated by `mage render`; never edit |
| Coverage and last verified revision | `.mage/manifest.json` |
| Pending changes to intended claims | `.mage/proposals/<id>.json`, resolved with `mage accept` / `mage reject` |
| Measurement bundles | The project's experiment store; otherwise `.mage/measurement/<scope-id>/bundle.json` |

Preserve skill-specific shapes without creating empty files for unused models. For a connected task, an optional
`.mage/index.md` is navigation across existing models. An optional `.mage/work/<task-id>.md` holds resumption state. These are
coordinator conventions, not additional model classes or copied sources of truth.

A checkpoint retains the question, model paths and versions, completed work, actual
evidence, partial coverage, conflicts, and exact next step. Save claims after each completed slice and
record `partial` coverage so a context reset resumes from the file. On read-only work, return the answer or
proposed claims and state that nothing was persisted.
