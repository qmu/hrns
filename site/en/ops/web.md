# Web interface

Full includes a browser interface for conversations and job results. The executable serves the interface without a Node.js or Python runtime. Set up a model connection, then point hrns at the workspace.

```sh
hrns --web --root /path/to/project
```

Open the private `#hrns=…` link printed in the terminal. A regular link works once within five minutes. The browser clears the key after opening it. Each server allows up to 16 sessions, each valid for 12 hours. Copy a new link to open a separate tab, or log out to revoke the current session. For non-interactive startup, pass a private output pipe with `--web-link-fd N`.

For a reusable bookmark, select a fixed port and `--web-keep-url`. To revoke a saved link, stop Web, remove the corresponding owner-only `web-entry-v2-local` or `web-entry-v2-external` state file, then restart. Replace old `?t=` bookmarks. Terminal recordings and bookmark sync can retain private links.

## Six views

| Menu | What you can do |
| --- | --- |
| Sessions | Open a saved conversation, a tool call and its result in sequence. Send instructions, resume a conversation or stop a run. |
| Queue | Submit jobs and inspect their status, usage and results. Open a recorded repair plan in its pipeline view. |
| Pipelines | Edit, save and submit a workspace pipeline specification. Select a recorded run to see results for individual steps. |
| Workflow | Edit agent states and transitions. Start hrns with `--extensions +flow` to use the definition during execution. |
| Browser plans | Edit a workspace `*.browser.json` plan. **Use in Session** prepares instructions in the composer. Running the plan requires the corresponding parent broker and browser action configuration. |
| コンピューター操作 (computer operations) | Open a recorded run, then inspect individual operations and screenshots. |

Selecting an item opens its details in the next column. Use the browser's Back and Forward buttons to navigate between columns.

| Command | Use |
| --- | --- |
| `/skills [PAGE]` | Open the [Agent Skills](../extend/skills) list and diagnostics. You can also open スキル (Skills) from the session menu. |
| `/skill NAME [REQUEST]` | Activate a skill. Complete its name after typing `/skill `. |

## Watch a desktop run on this Mac

In Full on macOS 14.2 or later, add `"desktop_live_view": true` to both the
Web and [terminal](../guide/tui) configurations. The default is off. Start
Web first with the same executable and workspace as the terminal.

```sh
hrns --web --root /path/to/project --config /operator/hrns.json
```

During a terminal `desktop_use` run, open the local link and choose
**画面操作の記録 → ライブを見る**. Up to two viewers can follow the current
window. No `computer_use` setup is required. By default only local sessions
can watch.

### Watch from another Mac on your tailnet

Keep `desktop_live_view` enabled on both processes. Add
`"desktop_live_view_tailnet": true` to the Web config (default off).

```sh
hrns --web --tailnet --root /path/to/project --config /operator/hrns.json
```

Open the private external HTTPS link on the other Mac and select the same
viewer button. hrns starts Tailscale Serve and never uses Funnel. A proxy
configured with `--web-origin` cannot access the feed, even at the same hostname.

Tailnet membership alone grants no access. Host and Origin checks and Web
authentication still apply. **The link grants a normal Web session with its
other capabilities.** Share it only with trusted operators. Local and tailnet
viewers share the two slots.

### What viewers can see

**Private documents may be visible.** Secure fields are masked. Uncertain
inspection or screen lock ends the feed. Live frames stay in memory.
The viewer has no recording or remote controls. **視聴を停止** clears the
view while the task continues. Logout or run end stops viewing. Each new
run requires a separate click.

## Worker and queue lifetimes

The server runs one conversation worker at a time. Closing the page leaves it running. Use Stop in the interface to cancel the worker, or Ctrl+C in the terminal to stop the server and its active worker.

The default queue is shared with the TUI for the same workspace. The first job submitted from a writable interface starts the queue parent, which can keep working after the Web server closes. If the job was saved but the parent failed to start, find the ID in Queue and choose **Start parent for saved jobs** to retry startup. Use `--web-queue DIR` to choose an explicit queue or `--no-queue-autostart` for an externally managed parent. Sessions started with `--read-only` or `--no-exec` can inspect the queue. [Queues and the daemon](./queue-daemon)

## Access from another device

To use an HTTPS reverse proxy you control, select a local port and tell hrns which address the proxy presents to the browser.

```sh
hrns --web --root /path/to/project --web-port 18311 \
  --web-origin https://docs-host.example:18311
```

Forward requests to `http://127.0.0.1:18311` and preserve Host and Authorization. Keep Authorization and authentication bodies out of logs. hrns checks the Host and Origin against the external address. Restrict access to the proxy and open the external URL printed by hrns.
