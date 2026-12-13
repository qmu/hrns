# Pipelines and child deployment

A Full parent can assign work to a child and pass its output to another child. For repeatable work, save a JSON pipeline specification so you can review the file handoffs, model choices and permissions before execution.

## Connect two steps

Create `notes.txt` in the workspace and save this specification beside it as `pipeline.json`. The first child receives the original notes. The second receives the summary published by the first.

```json
{
  "id": "digest",
  "output_prefix": "pipeline-runs",
  "steps": [
    {
      "id": "summarize",
      "objective": "Read notes.txt and write a short summary to summary.txt.",
      "inputs": [{"from": "notes.txt", "to": "notes.txt"}],
      "outputs": ["summary.txt"]
    },
    {
      "id": "title",
      "after": ["summarize"],
      "objective": "Read summary.txt and write one title to title.txt.",
      "inputs": [{"step": "summarize", "from": "summary.txt", "to": "summary.txt"}],
      "outputs": ["title.txt"]
    }
  ]
}
```

Start a Full TUI with a model connection and the pipeline extension enabled.

```sh
hrns --root /path/to/project --extensions +pipeline
```

```text
/pipeline --id digest-1 pipeline.json
/job digest-1
```

At submission, the parent saves a copy of the specification and records the size and SHA-256 of external inputs and Lua files. If a required file changes or disappears before execution, the job stops before launching a child. Open the report from the job details to inspect step status and the artifact paths in each step's `manifest`. The [Web interface](./web) can also display the specification and its recorded runs.

## Configure children and execution targets

Steps run in array order. An `after` dependency must refer to an earlier step. Every file passed from that step must appear in its `outputs`. A pipeline supports up to 16 steps, subject to the parent's `max_subagents` limit.

- The default `preset` is `standard`. If you specify a `model`, choose one granted by the parent. Use `limits` to set request or token budgets and other ceilings.
- Each step accepts up to four `plugins` totaling 16 KiB. Explicit text passed in a step's `memory` is limited to 4096 bytes.
- Steps run locally by default. To use Docker, select an `image` registered by the parent. Commands require the parent's execution and write permissions. To use SSH, set `remote` to a configured target. SSH steps support neither an image override nor command execution.

## Work with authenticated services

For S3 uploads, Drive uploads and authenticated HTTPS, the operator configures named actions and allowed destinations in `secret_broker`. Children request permitted actions by name. The parent handles signatures and tokens. The repository includes examples in `recipes/s3_upload.lua` and `recipes/drive_upload.lua`. For browser operations such as filling in forms or saving a PDF, edit the plan in the Browser plans view of the [Web interface](./web).

## Generate and test a child harness

The parent's `builder` extension generates a Lua plugin from a specification and runs fixed test cases for a bounded number of rounds. Save the specification in the workspace and enter `/harness [--id NAME] PATH` in the TUI. The repository's `examples/harness-training.json` shows how to declare inputs and expected outputs. Make sure each `inputs[].from` points to the actual test file.

To work with generation, deployment and repair from a parent conversation, start it with `--extensions +builder,+fleet,+pipeline`. The `build_harness` tool reports test results. The `deploy_harness` tool runs one child with the selected plugins. Check the artifacts against your requirements on inputs outside the training cases.

## Inspect a stopped pipeline

Open the saved `report.json` with `/pipeline --report PATH`. If a required output is missing or a child fails, later steps remain pending. A step interrupted with an uncertain outcome is marked `unknown`.

The `reconcile_pipeline` tool rechecks saved artifacts against their recorded hashes. Use `/pipeline --resume PATH` to run the pending tail when the parent policy, inputs and artifacts can be verified. Declared external writes to S3 or Drive require parent-side read-back. When a repair plan is available, inspect the plan and the stopped step's effects before using `/pipeline --repair JOB_ID` to submit a separate job.
