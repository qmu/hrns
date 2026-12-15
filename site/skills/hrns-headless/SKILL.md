---
name: hrns-headless
description: "Use when writing or debugging scripts and CI jobs that run hrns with -p, set permissions and budgets, or interpret JSON events."
---

# Run hrns from a script

For a one-shot inspection, start with `hrns --root . --read-only --json -p "Which tests cover login?"`.
To read a UTF-8 prompt from stdin, use `-p < task.txt`.

## Configure the run

1. A Full binary normally selects the Standard preset for `-p`. Use `--preset full` for Full settings.
   Command access defaults to `hermetic` independently of the preset.
2. Use `--no-exec` to disable commands while retaining edits. `--read-only` also disables workspace
   and memory writes. Both still save session records under `.hrns/`.
3. Check `--list-tools` with the same preset, permissions and extensions as the job.
   Direct Standard and Full headless runs need `--extensions +skills` to use Agent Skills.
4. Set limits in `--config FILE` (JSON). hrns checks `max_total_tokens` before the next request,
   so the last response can take usage over the threshold.

## Decide what happened

5. Parse `--json` stdout one event per line. Check the process exit code and the final `result` event's
   `status`. A `done` event reporting `answered` only establishes that the model replied.
   For a test run, verify the actual command and its exit code.
6. On a budget or policy stop, read `reason` in the preceding `agent_outcome`.
   With `ask_when_needed`, `approval_required` means the command was withheld. Headless runs never wait for approval.
7. Inspect the diff before retrying. Earlier edits can survive a nonzero exit.
   To resume without a new prompt, reuse the same `--root` and `--session` with `--continue -p`.

## Look up details in hrns Docs MCP

Use `list_collections` for schemas and `search_content` with `query` set to `agent_outcome`, `max_requests` or `--list-tools`.
Call `get_article` with `{"collection":"docs","path":"/en/guide/headless"}` for events and resumption.
Other English paths for the same collection include

- `/en/reference/cli` and `/en/reference/config` for flags, presets and budget defaults
- `/en/guide/security` and `/en/extend/ask-when-needed` for access and policy stops
- `/en/guide/tools` and `/en/extend/skills` for tool availability and skill activation
