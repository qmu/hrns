# Secrets from a command (1Password `op` and similar)

Status: implemented

## Goal

A secret named in the parent's HTTPS policy can come from a command the operator
configured, such as `op read op://Vault/Item/password`, instead of a file. The
value is fetched only when an action that grants it is first used, lives only in
the parent's memory, and is never written to disk by hrns.

This is the first step toward operating sites that need a login
([native-browser.md](native-browser.md), `login_steps` and `{{name}}`
placeholders). Saved sessions and a human login window are later steps.

## Before this change

`secrets` entries in the policy ([native-secrets.md](native-secrets.md)) accepted
only `{"file": "/absolute/path", "kind": "value" | "client_cert"}`. The broker
read every secret when it loaded the policy.

## Shape

A `secrets` entry takes either `file` or `command`:

```json
{
  "version": 1,
  "secrets": {
    "portal_user": {"command": ["/opt/homebrew/bin/op", "read", "op://Private/Portal/username"]},
    "portal_password": {"command": ["/opt/homebrew/bin/op", "read", "op://Private/Portal/password"],
                        "timeout_secs": 90, "env": ["OP_ACCOUNT"]}
  },
  "actions": {
    "portal": {"origins": ["https://portal.example"], "secrets": ["portal_user", "portal_password"]}
  }
}
```

- `command` is an argv list: 1 to 16 strings, each at most 1024 bytes. No shell.
- The program path is absolute. The file must be a regular file owned by the
  current user or root and not writable by group or others, and it must be
  outside the workspace, like the policy and secret files.
- `timeout_secs` defaults to 60 (a person may need to approve in 1Password) and
  is at most 300.
- `env` names up to 8 variables to pass through from the parent's environment.
  Otherwise the command gets only `HOME`, `USER`, `LOGNAME`, `TMPDIR` and
  `PATH=/usr/bin:/bin`.
- `kind` works as for files (`value` by default, or `client_cert`).

## Behaviour

- **Lazy**: a command runs the first time an action that grants its secret is
  used (HTTP action, browser run or `operate_browser`), not when hrns starts. All
  command secrets of that action are fetched together before the first request,
  so response redaction knows every value. A secret no action grants is never
  fetched.
- **Cached in memory** for the life of the parent process. Nothing is written to
  the workspace, the journal, the run directory or any log.
- **The command runs in the parent**, with stdin closed, in its own process
  group, with the working directory set to a directory outside the workspace.
  stdout is read up to the existing secret size limit; stderr is discarded. On
  timeout or cancel the process group is killed.
- **Result**: trailing newlines are trimmed. An empty value, invalid UTF-8 for
  `value`, a non-zero exit or a timeout fails the action with a fixed message
  that names the secret and the reason, never the output or the argv.
- **Failure is not cached**: the next use of the action tries again (the person
  may have dismissed the prompt).
- **Discovery** (`broker_actions`) keeps showing names only; argv is not exposed
  to the model, since it can contain vault and item names.
- **Children** never run secret commands; the broker stays in the parent.

## Security

- The policy file is the operator's, outside the workspace and private; a model
  cannot add or change a command.
- The model still never sees a secret: placeholders are expanded by the parent
  at submission, responses are redacted, and after `login_steps` the browser
  route refuses `{{`.
- A command source moves the secret out of a plaintext file. With 1Password's app
  integration each fetch can require the person's approval (Touch ID).
- A fetched value is as sensitive as a file secret: the same redaction, bounds
  and origin checks apply.

## Tests

- Policy parsing: `file` and `command` are exclusive; bounds on argv, timeout and
  env names; relative or unsafe program paths are refused; program inside the
  workspace is refused.
- With a fake command script: the value is fetched on first use only and once
  per process; an unused action's command never runs; trailing newline trimmed;
  empty output, non-zero exit, invalid UTF-8 and timeout each fail with the fixed
  message and leave no output in the error, journal or tool result; a failed
  fetch is retried on the next use; the process group is killed on timeout; the
  environment contains only the allowed names.
- Redaction: a response that echoes the fetched value is redacted.
- A browser `login_steps` run (existing browser fixture) fills `{{name}}` from a
  command secret.
- `tests/request_shape.rs` unchanged; no change for policies that use only files.

## Implementation details

- The queue daemon retains fetched values when it rebuilds the broker between
  jobs for the same workspace and policy fingerprint. Changing the policy
  invalidates that bounded in-memory cache.
- The existing HTTP or browser deadline also caps each fetch. The timeout
  accepts 1–300 seconds and remains subject to that outer deadline.
- The executable path and permissions are checked again just before launching
  the command. The parent also kills any remaining group members once the
  leader exits, so background descendants cannot retain stdout.
- Pass-through names use ASCII environment identifier syntax. `PATH` stays
  fixed, and `HRNS_*` and OTLP header variables cannot be passed through, to
  preserve the repository's credential isolation rules.
- Command sources apply to the action's `secrets` grant list, including the
  selected client certificate. Dedicated S3 signing and OAuth refresh bindings
  require file sources. Those bindings are separate from the action grant list,
  and OAuth's persistent refresh store can write its seed to disk.
- For command output, trailing newlines include CR/LF. Spaces remain part of
  the value. A command-sourced certificate bundle also participates in
  redaction, while existing file certificate handling stays unchanged.

## Not in this change

Saved browser sessions, a human login window, one-time codes, and confirmation
before irreversible actions.
