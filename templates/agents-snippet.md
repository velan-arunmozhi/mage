<!-- mage:begin (managed by `mage init`; edit freely, it will not be overwritten) -->
## Architecture models (mage)

This repository keeps written-down models of its architecture in `.mage/`: what the parts are, who owns what, and the rules that apply. Each model is a list of short claims, and each claim points at the code that supports it. Read them before exploring the code from scratch, and keep them true when you change the code.

Follow the `mage-maintain` skill (`.agents/skills/mage-maintain/SKILL.md`) on every task:

1. Before you start, run `mage status --json`. If it reports stale or broken claims in the area you will work on, repair them first. If `.mage/` has no models yet, build the structural and ownership models as the skill describes.
2. While you work, cite claim ids when you rely on a model. If a claim about the code is wrong, fix it. If a claim states a rule (authority `intended`), do not edit it to match the code; if the rule looks outdated, file a proposal for an engineer to review.
3. Before you finish, run `mage status --since <the revision you started from> --json`, repair what your change invalidated, run `mage validate`, run `mage render`, and commit the model changes in the same commit as the code.

If the `mage` command is not installed, say so instead of editing `.mage/` by hand. Details: `.mage/README.md`.
<!-- mage:end -->
