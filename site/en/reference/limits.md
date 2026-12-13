# Limitations

## Files and commands

`--read-only` disables workspace edits and command execution by the model. hrns still writes conversation and audit records under `.hrns/`. When working with confidential source, consider what the selected model receives and who can read the saved session.

With `--access full`, local commands have the operator's file and network access. Lua plugins share a VM. Running untrusted code requires separate OS or container isolation. [Security](/guide/security)

## Models and context

Availability of a model in the picker depends on the selected provider and account. The Claude Code CLI route uses one external process per conversation and does not support streaming output in the UI. [Connecting a model](/guide/models)

Compaction summarizes older messages and can omit details. Read the current file before applying an edit that depends on those details. The ordinary cumulative token threshold determines whether another request may start. Consult your provider's usage records for actual charges. [Configuration](/reference/config)

## Interruptions and retries

`hrns fan --resume` supports static job lists. It skips settled jobs and restarts unfinished jobs from the beginning. If a worker sends data to an external system, make repeated execution of the same job safe. [hrns fan](/ops/fan)

A model's answer, the process exit status and verification of the requested work each tell you something different. In automation, check the exit status and the acceptance condition for your task, such as a passing test, an expected artifact or a response from an external service. [Headless runs](/guide/headless)
