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

OpenCode:

Get OpenCode installed on the Spark nodes:

```bash
npm install -g opencode-ai
```

If the skills in Opencode do not match what currently in the .agents/skills directory, run:

```bash
opencode debug skill
```

Start interactive slurm jobs:

```bash
sinteractive -A scholar -p spark-interactive \
  --gres=gpu:1 --cpus-per-task=10 --time=0-2:00:00
```

One-time install/build for llama:

```bash
module load modtree/spark
module load conda cuda cmake

git clone https://github.com/ggml-org/llama.cpp.git
cmake -S llama.cpp -B llama.cpp/build -DGGML_CUDA=ON -DLLAMA_CURL=ON
cmake --build llama.cpp/build -j 10
```

Running a model:

```bash
module load modtree/spark
module load cuda
export HF_HOME="$RCAC_SCRATCH/hf-cache"
cd ~/llama.cpp
```

Running Qwen3 (known working):

```bash
build/bin/llama-cli \
  -hf Qwen/Qwen3-4B-GGUF:Q4_K_M \
  -ngl 999 -c 8192 -fa on
```

Notes:

- Store model downloads in `$RCAC_SCRATCH`.
- `spark-interactive` is capped at ~60 GB RAM. Use `spark-batch` with `salloc` for larger models.
- Both Q4 and Q6 downloaded but crashed during CUDA model loading, even in a 100 GB exclusive batch allocation.

Two machines:

- On the Spark GPU node, follow [docs/scholar-opencode.md](docs/scholar-opencode.md). Leave `llama-server` running in `tmux`. The checkout used there is `~/dev/mage`. Benchmark repositories are not checked out on Scholar.
- On an amd64 host, install Docker and a personal SSH key whose public half is in the Scholar `authorized_keys`. Accept the host keys once with `ssh billin19@scholar-k003` through a `ProxyJump` to `scholar.rcac.purdue.edu`. Then attach to the server that is already running:

```bash
bash scripts/eval-host \
  --model-ssh billin19@scholar-k003 \
  --remote-repo ~/dev/mage \
  --no-remote-start \
  --setup-only
```

`--setup-only` is done when a container can call `qwen3-4b`. Stop that process and run the same command without `--setup-only`. The default grades one SWE-bench Pro task twice: OpenCode alone, then OpenCode with `.agents/skills`. Repeat the command to resume an interrupted Harbor job.
