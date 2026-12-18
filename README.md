MAGE argues that agent capability alone does not determine engineering progress. As codebases grow, agents must recover increasingly large amounts of architecture, business rules, constraints, and project-specific knowledge from low-level repository artifacts.

A bootstrapped MAGE environment would attempt to externalize some of this knowledge into reusable engineering representations so that agents do not need to reconstruct it repeatedly.

Our initial goal is to test whether this can be done efficiently on an existing codebase and whether the resulting representations improve agent performance.

## Using mage in your repo

Mage writes down what your agents keep re-deriving about your codebase (its structure, ownership, rules) as short claims in `.mage/`, and keeps those claims true as the code changes.

```bash
pip install mage        # or from a checkout: uv tool install .
cd your-repo
mage init
```

`mage init` is safe to re-run. It adds:

- `.mage/`: `manifest.json` (which models are built, last verified revision) and a `README.md` explaining the folder. Model files such as `structural.json` appear when an agent first builds them.
- `.agents/skills/`: the mage skills, including `mage-maintain`, the workflow agents follow.
- `AGENTS.md`: a short plain-language section that tells any coding agent to use that workflow (created if absent); the same section is added to `CLAUDE.md` if the repository already has one.

Six models are tracked: structural, ownership, behavioral, decision, provenance and measurement. Structural and ownership are built the first time an agent works in the repo; the others when a task needs them. Each is a JSON file (`.mage/<model>.json`) of claims, and each claim points at the lines of code that support it.

Day to day:

- `mage status` shows which claims still match the code (`--since REV` limits it to what a change touched, `--strict` is for CI).
- `mage anchor FILE:START-END` produces the evidence an agent attaches to a claim.
- `mage validate` checks the model files against their schemas.
- `mage render` regenerates a readable Markdown page per model at `.mage/<model>/README.md`; `mage render --check` fails if a committed page is out of date.
- `mage audit --sample 5` picks random current claims, with their code, for an agent to re-verify.
- `mage propose`, `mage accept ID` and `mage reject ID --reason ...` are how rules (claims with authority `intended`) change: agents propose, an engineer decides. Direct edits to a rule are flagged by `mage status`.

To catch commits that no agent was involved in, copy `templates/pre-commit.yaml` or `templates/mage-check.yml` into your repo; they run `mage validate`, `mage status --strict` and `mage render --check`. For the concepts, a glossary, the life of a claim, and how engineers review proposed rule changes, read [Keeping mage models true](docs/model-maintenance.md).

## Python environment

The project uses uv to manage a shared `.venv` and locked dependencies. From the
repository root:

```bash
uv sync
uv run python .agents/skills/measurement/scripts/measure.py .agents/skills/measurement/examples/four-chains.json
uv run python -m unittest discover -s .agents/skills/measurement/tests -v
```

`uv run` selects the project environment automatically. For an interactive shell,
run `source .venv/bin/activate`; select `.venv/bin/python` as the interpreter in
your editor. An absolute interpreter such as `/opt/homebrew/bin/python3` bypasses
the virtual environment even after activation.

The structural OCL pilot retains its separate environment because of the upstream
dependency conflict documented in its instructions.

For the working two-terminal OpenCode setup, follow the
[short Scholar setup guide](docs/scholar-opencode.md). The instructions below
also cover direct model use and benchmark setup.

The [structural OCL pilot](examples/ocl-structural/README.md) is a runnable first
example: extract Python imports, represent them with BESSER, and evaluate an OCL
boundary rule against conforming and violating code fixtures.

The [structural Alloy pilot](examples/alloy-structural/README.md) asks the same
boundary question, on the same model and fixtures, through the Alloy Analyzer
instead — and adds a transitive-closure check the matrix-lookup and OCL
approaches cannot express without separate graph code.

Codex: 

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh

echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc

source ~/.bashrc
```

Scholar serves the model. An AMD64 host grades it. The full procedure, profiles, CUDA fallback, and allocation modes are in [docs/scholar-opencode.md](docs/scholar-opencode.md).

`scripts/scholar-session` on the GPU node and `scripts/eval-host` on the AMD64 host share one config. CLI overrides environment, then the selected profile, then the default (`unsloth/Qwen3.5-2B-GGUF:Q4_K_M`, alias `qwen35-2b`, context 131072, `-fa on`, `--no-mmproj`). A benchmark needs at least 65536 tokens of context because of the task size and the MAGE skill files. `--model-profile qwen35-2b` is that same model. Qwen3-4B remains `smoke-4b`. `qwen36-35b` is the 35B-A3B profile and also uses `-fa on` and `--no-mmproj`. Earlier CUDA load crashes on larger GGUFs happened before `GGML_CUDA_ENABLE_UNIFIED_MEMORY=1` on GB10. That setting is a managed-memory workaround, not a driver patch. `qwen30b-diagnostic` can load and still emit repeated characters, so `eval-host` refuses it unless `--allow-not-ready` is set.

Store weights under scratch (`HF_HOME=$RCAC_SCRATCH/hf-cache`). `spark-interactive` is about 60 GB of RAM. Larger models use `spark-batch`. A new llama.cpp clone is pinned to commit `31288c9` and configured with `-DGGML_CUDA=ON` only.

Preview a run without a GPU, SSH, or download:

```bash
bash scripts/eval-host --dry-run \
  --model-profile qwen36-35b --context 131072 \
  --partition spark-batch --account scholar \
  --gpus 1 --cpus 20 --mem 100G --time 02:00:00
```

Managed batch from AMD64, which has no local `sbatch`:

```bash
bash scripts/eval-host \
  --model-profile qwen36-35b --context 131072 \
  --jump USER@scholar.rcac.purdue.edu \
  --partition spark-batch --account scholar \
  --gpus 1 --cpus 20 --mem 100G --time 02:00:00 \
  --condition both --dataset swebenchpro --n-tasks 1
```

An existing allocation:

```bash
bash scripts/eval-host \
  --model-ssh USER@GPU_NODE --no-remote-start \
  --model-profile qwen36-35b --context 131072 \
  --condition both --n-tasks 1
```

Harbor benchmark launches use a two-hour agent timeout, through `scripts/harbor-run`. That replaces the timeout in the task file. The verifier keeps the task file's timeout.

`--condition both` runs OpenCode alone, then OpenCode with `.agents/skills`, on the same model and task list. A skills-plus-representations condition is not implemented. One task is a smoke grade, not an aggregate SWE-bench Pro score. The same Harbor fingerprint resumes; a changed model or context does not.
