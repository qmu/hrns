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

## Ask for Mac actions in a conversation

Use Full on macOS 14.2 or later with a vision-capable model. Open Calculator,
then add these top-level settings to your operator configuration. Viewing and
operating each require permission. Both default to off.

```json
{
  "desktop_web_use": true,
  "desktop_live_view": true,
  "desktop_target_apps": ["com.apple.calculator"]
}
```

```sh
hrns --web --preset full --access full --extensions +desktop_use --root /path/to/project --config /operator/hrns.json
```

Open the private link and ask “Use Calculator to compute 123 × 45 + 678.”
When the model calls `operate_desktop`, the sending tab plays the target window
beside the conversation. On a phone use **ライブを見る** and **会話に戻る**.
The picture clears at the end and the conversation comes back into view.
The column stays available for the next run until you close it.

- Use `background` for actions. The default `dry-run` previews one step.
  Web excludes `drive` and `guide`.
- Actions requiring confirmation, such as sending, deleting or paying, stop
  before input. Web cannot approve them. Explicit `desktop_unattended: true`
  keeps the existing risk checks.
- **視聴を停止** and closing the column end viewing only. **操作を停止** stops
  the conversation worker. On the Mac, press Esc twice within one second
  to cancel desktop input. Already delivered actions cannot be undone.
- The initiating Web session logging out or expiring, or the Mac locking,
  ends the operation and the feed. For missing permissions, check the app
  named in the conversation in System Settings, grant access and ask again.

For managed Tailscale Serve, also enable `desktop_web_use_tailnet` and
`desktop_live_view_tailnet` and add `--tailnet`. Serve exit stops actions
started through it. A `--web-origin` proxy cannot watch or start actions.
**Full also grants shell access. Share the link only with trusted operators.**

## Watch a desktop run on this Mac

In Full on macOS 14.2 or later, add `"desktop_live_view": true` to both the
Web and [terminal](../guide/tui) configurations. The default is off. Start
Web first with the same executable and workspace as the terminal.

```sh
hrns --web --root /path/to/project --config /operator/hrns.json
```

During a terminal `desktop_use` run, open the local link and choose
**画面操作の記録 → ライブを見る**. Press the picture to fill the page, and
again (or Esc) to return. Up to two viewers can follow the current window. No `computer_use` setup is required. By default only local sessions
can watch.

### Show the whole display

The view follows only the controlled window by default. To see it in the
whole desktop, add `"desktop_live_view_screen": true` (default off).

**Other apps, notifications and file names are visible to viewers.** Use a
dedicated Mac or virtual machine. Background operation never raises the
window, so other windows can cover it.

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

**Private documents may be visible.** Secure fields are masked. Screen
lock ends the feed. When the window cannot be checked safely, the picture
stops and comes back by itself once it can. Live frames stay in memory.
The viewer has no recording or remote controls. **視聴を停止** clears the
view while the task continues. Logout or run end stops viewing. Each terminal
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
