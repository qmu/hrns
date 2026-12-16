# macOS desktop use

Full can inspect one visible window of a running app on macOS 14.2 or later. Give the
launching program Accessibility and Screen Recording access. For background actions
it also needs Input Monitoring and a working Esc listener. The tool never requests
permissions or launches the target. Other operating systems return `unavailable`.

For the Cloudflare broker, store the credential with `hrns control login-cloudflare`.
Add the following decision grant to the parent configuration, alongside the usual
main model settings.

```json
{"elastic":{"decision":{"models":{"clef-2":"cloudflare"},"max_calls":20}}}
```

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +desktop_use
```

Ask the parent to call `operate_desktop` with the exact app name or bundle ID.
For example, open a test document in TextEdit and request a preview.

```json
{"target_app":"com.apple.TextEdit","goal":"Focus the document text area","mode":"dry-run","max_steps":1}
```

- `dry-run` is the default. It returns a proposed action without changing the app.
- `background` can press, focus or set the value of a nonsecure text control.
  Press Esc twice within one second to cancel. An outstanding model request may
  finish before cancellation is reported. The tool stops if the target changes,
  the listener fails, or confirmation is required. There is no approval prompt.
- Clef-2 receives the goal, window JPEG, control labels and proposed actions. The
  main model may receive text and control labels to propose one command. Only use
  windows you are willing to share with these providers. Secure controls are
  excluded from AX actions, but visible personal information can appear in images.
- An action that changes the window normally costs two decisions. A text proposal needs an extra
  decision to check risk and one main-model request. The existing `computer_max_steps`
  and `computer_timeout_secs` limits apply (defaults 30 steps and 300 seconds).
  Use `max_steps` to lower the step limit. No call can increase the parent grant.
- Read `status`, `stop_reason`, `answer`, call counts and `usage`. Model judgments
  remain `verified: false`. Each run keeps timing and numeric evidence in
  `.hrns/desktop-use/<run>/steps.jsonl` without screenshots or typed values.
  The workspace holds up to 64 runs. Preserve or archive logs before removing them.

The extension requires a writable local parent with execution enabled. It is
unavailable in child tasks, the daemon and the Web UI. Terminals, hrns itself,
system authorization windows and known password managers are denied.
