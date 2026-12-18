# .mage/ : written-down models of this codebase

This directory is managed by [mage](https://github.com/velan-arunmozhi/mage). It holds short, checkable descriptions of how this codebase is built, so that coding agents (and you) can look things up instead of re-reading the code every time.

## What is in here

| File | What it is | Edit it by hand? |
|---|---|---|
| `manifest.json` | The mage version, which models are `built`, `partial` or `pending`, and the last revision at which everything was verified. | No. The `mage` commands update it. |
| `<model>.json` (for example `structural.json`) | The model itself: a list of claims. This is the source of truth. | Rarely. Agents edit it with the `mage-maintain` skill. Do not change a claim with authority `intended`; file a proposal. |
| `<model>/README.md` | A readable page generated from the JSON by `mage render`. | Never. It is overwritten. |
| `proposals/` | Suggested changes to rules (`intended` claims), waiting for an engineer to accept or reject them. | Use `mage accept <id>` or `mage reject <id> --reason ...`. |

## Key ideas

- **Claim.** One statement, such as "the api package imports the services package". Every claim has an id.
- **Evidence.** The file and lines that back a claim, plus a fingerprint of that text. When the text changes, mage notices.
- **Observed or intended.** An `observed` claim describes what the code does, and is fixed when the code changes. An `intended` claim states a rule the code should follow. If the code breaks it, the code is flagged and a person decides.
- **Status.** `current` (checked), `stale` (the code under it changed), `broken` (the code is gone), `conflict` (code changed under a rule), `proposed` (awaiting review), `retired` (kept for history).

## Everyday commands

```bash
mage status          # which claims are still true?
mage validate        # are the model files well formed?
mage anchor FILE:10-14   # print the evidence for a line range
mage render          # regenerate the readable pages (mage render --check in CI)
mage propose --list  # rule changes waiting for your decision
mage audit --sample 5   # pick claims to re-read against the code
```

Every command accepts `--help` and prints JSON that scripts can read. Exit code 0 means all is well, 1 means there are findings (stale, broken, conflicting or pending models, or unproposed edits to rules), 2 means a file is malformed.

Full explanation: `docs/model-maintenance.md` in the mage repository.
