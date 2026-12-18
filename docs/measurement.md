With OpenCode configured and available on `PATH`, run a prompt and measure it
directly. The collector reads the OpenCode 1.19.3 headless JSON format and uses
Python's standard library. For example, on a workspace with pytest installed:

```bash
python3 scripts/measure_opencode.py --workspace /path/to/repo \
  --prompt 'Fix the failing test' --condition mage \
  -- python3 -m pytest --junitxml={report}
```

Use the workspace's test interpreter in the command after `--`. The collector
replaces `{report}` with a fresh JUnit XML path and runs the command before and
after the prompt. The test command should return 0 for success or 1 for test
failures. Omit the test command to capture agent telemetry alone. `--condition`
labels the run. Configure MAGE in OpenCode as usual to measure a MAGE session.

Each invocation writes a new JSON record under `.mage/measurement/runs/` in the
workspace, or in `--output-dir` if supplied. The record includes elapsed time for
the OpenCode process, input tokens including cache usage, and output tokens
including reasoning. It also reports `source_file_read_calls` and
`distinct_source_files_read` for successful `read` calls in the main session.
Reading the same source file twice yields two calls and one distinct file.
Repeated log events for the same call count once. Use `--source-extension` to set
the file types to count. Shell and subagent reads fall outside these metrics.

The record also contains both sets of test outcomes and the IDs of tests that
passed before the prompt and then failed or errored. Skipped or missing formerly
passing tests leave the regression count `unknown`. The file stores a digest of
the prompt plus normalized measurement data. The raw OpenCode transcript and
temporary JUnit XML are discarded by the collector. The exit code is 0 for a
completed run with passing tests or no test command, 1 for post-run test failures,
and 2 for an incomplete run or unavailable post-run verdict.
