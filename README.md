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

### Grid runs

`scripts/eval-grid` runs several model and context settings from one manifest, `scripts/eval-grid.json`. It is a bash wrapper that runs `scripts/eval_grid.py` as a module from the repo root. Each cell is a profile, a context, and a `parallel` count. `eval-host --setup-only` starts one server per cell, and Harbor grades baseline, then mage, against that same server. Conditions never get separate allocations. `parallel` is both llama.cpp `-np` and Harbor `--n-concurrent`. This llama.cpp build divides `-c` by `-np`, so the launcher passes `context × parallel` and each slot gets the full cell context.

```bash
bash scripts/eval-grid --dry-run          # print commands only
bash scripts/eval-grid --stage probe      # default: one task per condition
bash scripts/eval-grid --stage confirm    # twelve tasks per condition
```

Probe never continues into confirm on its own. A cell stops when the GPU node's cgroup memory reaches `memory_stop_gib` (90 for a 100G request). Lower `parallel` and run it again; there is no automatic retry. Run `scripts/prefetch-opencode` once to cache Node 22.21.0 and `opencode-ai` 1.19.3 under `~/.cache/mage-opencode`. Without that cache, Harbor installs OpenCode in every trial. Details are in [docs/scholar-opencode.md](docs/scholar-opencode.md#grid).

## Evaluation results so far

The GB10 measurements are in [gb10-inference-bench/](gb10-inference-bench/README.md). The full write-up is [FINAL_REPORT.md](gb10-inference-bench/FINAL_REPORT.md), with a summary in [leaderboard.md](gb10-inference-bench/leaderboard.md). Every figure was measured on Scholar `spark-batch` GB10 nodes in October 2026.

**Serving.** The fastest Qwen setup measured is Qwen3.6-35B-A3B NVFP4 on vLLM 0.28.0: CUDA graphs on, Marlin for the target MoE, Triton for the MTP draft, 3 draft tokens, FlashInfer, FP8 KV, and context 131072.

- Short prompts (~1k in, 512 out): 581 tok/s aggregate at 24 clients. Thirty-two clients was slower, 465 tok/s.
- 8k prompts: 411 tok/s at 16 clients. Do not go past 16.
- One 118k prompt decodes at 110 tok/s with MTP 3 and 53 tok/s with MTP off. Four ~118k contexts held at once run at 22.8 tok/s each.
- `--enforce-eager` drops decode to about 11 tok/s per stream, so CUDA graphs are required.
- The existing llama.cpp build cannot load the Qwen3.6 UD-Q4_K_M GGUF on driver 595.71.05.
- GPT-OSS-20B MXFP4 is faster on raw tokens: 1,184 tok/s at 96 clients on short prompts.
- Nemotron 3.5 Lightning, LFM2.5-24B-A2B, and Ornith 1.5 were all slower than Qwen3.6.
- Qwen3.5-2B Q4_K_M under llama.cpp is the speed reference (up to 895 tok/s), not a coding model.

**SWE-bench Pro, 12 tasks (Harbor 0.24.0, OpenCode 1.19.5, baseline condition only).** These are the first 12 tasks in Harbor's default order.

| Model | Reasoning | Passed | Wall time | Passes per GPU-hour |
|---|---|---:|---:|---:|
| Qwen3.6-35B-A3B NVFP4, MTP 3 | thinking off | 5/12 | 115 min | 2.60 |
| GPT-OSS-20B MXFP4 | medium | 0/12 | 65 min | 0 |

GPT-OSS sometimes emits a doubled Harmony header, and vLLM 0.28 then parses a broken tool name such as `read<|channel|>commentary`. A patch fixed the names. A three-task rerun still scored 0.

Two Qwen trials failed with a context error. In each, a 99,073-token prompt plus OpenCode's default 32,000-token output reservation was one token over 131,072. OpenCode compacted the context and continued. The cause is that the 12-task script never told OpenCode the context window. `scripts/eval-host` already sets the limits through `scripts/lib/mage_scholar.py`, which gives `qwen36-35b` an 8192-token output budget. `gb10-inference-bench/scripts/run-harbor-12.sh` now sets `limit.context` 131072 and `limit.output` 8192 as well. Nobody has rerun Harbor with that setting. See [OPENCODE_HARBOR_CONTEXT_AUDIT.md](gb10-inference-bench/OPENCODE_HARBOR_CONTEXT_AUDIT.md).

**Not measured yet.** MAGE was not passed into the Harbor container in these runs, so there is no baseline-versus-mage result. Getting that comparison is what `scripts/eval-grid` is for.
