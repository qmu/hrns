# hrns Web UI (Full)

The Rust binary serves the embedded page and starts native workers and the inference
broker. No Python or Node runtime is needed.

```sh
cargo build --release --locked --features full --bin hrns
target/release/hrns --web --root /path/to/project
```

Open the private `http://127.0.0.1:<port>/#hrns=…` link from the startup terminal.
The ordinary startup output shows just the address. A normal link is usable once
within five minutes. The browser clears the fragment and uses a session for up to
12 hours. The server allows 16 concurrent sessions. Use **別タブ用リンクをコピー** to open
another tab and **ログアウト** to revoke the current session. If no usable link or
session remains, restart Web to get a fresh link. `--web-port N` selects a port.

For non-interactive startup, pass the writable end of a private pipe with
`--web-link-fd N` (N ≥ 3). Read one newline-terminated JSON object from the other
end. Its `local` and optional `external` fields are private links. Pass the links
directly to the client. Keep them out of logs, terminal recordings and test traces.
Ctrl-C stops the server, its active worker and its automatic broker.

### Ask for desktop work in a conversation

On Full for macOS 14.2+, follow [Start from Web](../docs/desktop-use.md#start-from-web).
Enable both `desktop_web_use` and `desktop_live_view` in the operator config,
restrict `desktop_target_apps` to the desired apps, and open those apps first.

```sh
hrns --web --preset full --access full --extensions +desktop_use --root /path/to/project --config /operator/hrns.json
```

The sending tab automatically watches the pinned window when the model calls
`operate_desktop`. **ライブを見る** and **会話に戻る** move between columns.
The image clears when the run ends. Closing the column or stopping viewing
leaves the work running. **操作を停止** stops the worker. No Web approval is
available. Only `background` and `dry-run` are supported.

Both switches default to false. Managed `--tailnet` additionally requires
`desktop_web_use_tailnet` and `desktop_live_view_tailnet` for operation.
A proxy cannot operate or watch. The initiating session's logout or expiry
stops the worker, as does Serve exit for an External initiator.
The Full link also grants shell access. Keep it private.

### Watch a desktop window on this Mac

On Full for macOS 14.2+, set `"desktop_live_view": true` in both configs
(default off). Run Web first, then a [desktop session](../docs/desktop-use.md#watch-a-local-run)
with the same executable and workspace. Use the local link and select
**画面操作の記録 → ライブを見る** during the run. This works without
`computer_use`. The view can show private documents. **視聴を停止** clears
the image without stopping the operation. No recording or remote input
is provided. The last viewer leaving stops capture.

Local Bearer sessions can use `GET /api/desktop/live` for the current state
and `GET /api/desktop/stream?id=RUN_ID` for no-store multipart JPEG.
Keep the bearer in the Authorization header. Two viewers can watch at once
(429 when full, 404 for an inactive ID). Logout and expiry close live
connections. A lock, unsafe AX inspection, lost window or run end stops
the feed.

To include authenticated tailnet viewers, also set
`"desktop_live_view_tailnet": true` in the Web config and use `--web --tailnet`
as below. By default the feed is local only. The same endpoints, session
checks and shared two-viewer limit apply. The private link grants a normal
Web session, so share it only with trusted operators. A `--web-origin` proxy
cannot view the feed, even with a tailnet hostname.

### Opening it from another device

The server never listens beyond loopback. On a machine in a tailnet, the short way is:

```sh
hrns --web --root /path/to/project --tailnet
```

hrns runs `tailscale serve` in the foreground as its child while Web runs and prints
a private `https://MACHINE.TAILNET.ts.net[:PORT]/#hrns=…` link. It uses 443 when
free, else the next free port from 8444 (`--tailnet-port N` picks one), never replaces
a port already served, and never uses Funnel. The serve entry goes away when hrns exits.
MagicDNS and HTTPS certificates must be enabled for the tailnet.

To use another proxy, run it in front of the loopback port and name the address it presents:

```sh
hrns --web --root /path/to/project --web-port 18311 \
  --web-origin https://my-host.example.ts.net:18311
tailscale serve --bg --https=18311 http://127.0.0.1:18311
```

`--web-origin https://HOST[:PORT]` adds exactly one HTTPS origin. Preserve Host
and Authorization at the proxy. Keep Authorization headers and authentication
request and response bodies out of proxy logs. State-changing requests require
a matching Origin. The local link and session apply only to loopback. Keep the
proxy private and use the separately issued external link.

`--web-keep-url` with a fixed port enables reusable bookmarks. It stores the
owner-only keys `web-entry-v2-local` and, when configured, `web-entry-v2-external`
in private state. Restarting invalidates sessions. To invalidate a kept link,
stop Web, remove the corresponding file and restart. Browser bookmark sync and
terminal recordings can retain the link. Replace old `?t=` bookmarks once.

The browser can submit a task, continue a saved session, stop a run, or edit the
workflow or a native pipeline specification. Workspace and authority ceilings are fixed at startup; pipeline steps select models, plugins and execution targets within those grants.
The same `--config`, `--model`, `--base-url`, `--plugin`, `--no-exec` and
`--read-only` options as the TUI apply. Hermetic access is the default;
there is no mandatory approval dialog. `recipes/approval_gate.lua` remains an
explicitly selected optional policy. Explicit endpoint/socket configuration uses that route;
otherwise the server lazily starts the same native broker as the TUI.

## Page development

Use Node.js 24. Run `npm ci --ignore-scripts`, `npm run tsc`, and `npm run build` from `ui/`.
Commit the generated `ui/index.html` with its sources. The build combines
`src/page.html`, the CSS generated by the pinned plggstrap package, and the
bundle from `src/main.ts`. After authenticating, the browser unpacks the gzip
payload and starts both scripts. Each script carries the nonce issued with
that response. Cargo embeds the generated page, which is capped at 256 KiB.

The Japanese interface uses plggstrap’s monochrome kit. It follows the browser’s
light or dark preference on the first visit and remembers the sidebar choice.
Below 1,024 px the top bar shows the menu control and hrns. The menu opens as
a drawer and the strip snaps to one column per swipe.

The current conversation opens at `?x=sessions.<name>`. The sidebar holds 新しい会話,
saved conversations and the collapsed 道具 group. The bottom bar shows the
resolved connection, model and effort, plus access, policy and worker state.
Web uses the startup access level (`hermetic`, `workspace` or `full`).

Press Enter to send. Shift+Enter or Ctrl+J inserts a newline. Esc stops the
worker. Sending a correction during a run stops that turn and submits the
correction to the same conversation. The pending correction can be cancelled.
Type `/` to filter commands, then use the arrow keys and Enter or Tab. Use
`/continue` to resume saved work and `/session NAME` to open a named conversation.
Approval questions appear over the conversation. Press 1 to allow once, 2 to
allow for the session when offered, or 3 or Esc to deny.

The transcript shows streaming text, activity, tool calls and the final
Markdown reply. Selecting a tool call opens its inputs and result to the right.
The 条件 disclosure shows the recorded invocation. See the
[command parity table](../docs/design-web-columns.md#purpose) for keyboard and browser equivalents. Turn on 内部の記録を表示 to read each event’s raw JSON fields and the final report’s Markdown source.
Short values appear inline. Arrays, objects and long strings show their size and open individually. The switch choice survives reload. The draft and log position survive
switching trails.
Model prose in conversations and queue results is rendered as Markdown with text-only HTML, images and link destinations.

キュー (Queue) puts 仕事を渡す above 常時稼働の親, 親の上限,
recorded usage, jobs and パイプラインの結果. The button opens `queue.new`
for the request, optional start time and editable ID under 詳細. At 1,100 px
of column width the parent and submission controls sit beside the two result lists. The form
shows the parent’s known model, command access and per-run ceilings. Unknown
values are shown as 不明. The parent budget covers all its jobs, and the per-run
ceilings apply to one execution.
A successful submission opens the new job. Under エージェントの生成・ID でジョブを開く, エージェントを生成する opens
`queue.build` to preview and submit a saved 生成の指示ファイル（JSON）. Find a
job by ID with ID でジョブを探す. Each job links to its result, any recorded
steps and any repair plan. A repair plan opens its graph in パイプライン.

ワークフロー (Workflow), パイプライン (Pipelines) and ブラウザ手順 (Browser
plans) expose their respective editors. At 1,280 px or wider a graph and its
direct detail editor appear side by side. At smaller widths 図に戻る takes
you from the detail to the graph. 一覧に戻る takes you from the graph to its library. Other details show a return button when
their parent column is out of view. Unsaved edits stay in the page when you
close a column or move to another trail. The file name and list row indicate
unsaved changes. Opening a field preserves any omitted defaults. 画面操作の記録 (Computer use)
opens a recorded run, step and screenshot. An `operate_browser` receipt
can link to its run. The browser plan and screen record roots explain which
built-in capabilities are unavailable at this startup.

The seven trails use `x` beside the capability `t`, for example
`?t=<capability>&x=sessions.main.c1.result`. Back and Forward restore the trail.
Invalid deeper steps fold to the last available column. An absent or stale root
opens `?x=home`.

## Trails

The conversation reads bounded, complete event-log lines and displays actual worker
exit status and diagnostics. One worker runs at a time; a second run or workflow
save while it is active returns a conflict. Cancellation is asynchronous and the
UI stays active until the worker and its output readers finish. Closing the browser page leaves work running. Stop or shutting down the server cancels it.

The ワークフロー trail draws states/transitions, allows dragging states and editing
conditions, tools, effort and notes, and saves the JSON used by the next run.
Validation shares `lua/flow.lua` with the worker. By default the definition lives
outside the workspace at `$HOME/.local/share/hrns-ui/<workspace-sha256>/flow.json`.
Writable Web with the flow extension creates an unrestricted Explore graph there
on first start, so its parent and later edits keep the same workflow path.
An explicit Lua plugin or module can still define the flow while only that
untouched initial graph exists; a subsequently saved operator graph takes
precedence. With the flow extension disabled, no initial graph is created.
`--flow FILE` selects another operator file outside the workspace (its parent
must already exist). Saves are atomic, limited to 32 KiB and rejected during a
run. Changed definitions reset flow progress at the next run while preserving
conversation history. A flow announced by a Lua plugin can be displayed and
saved from the UI when no edited operator definition exists.
With `--read-only`, the current graph remains visible, editing controls are
disabled, and the server rejects save requests. If no default graph exists,
read-only startup leaves its configuration directory uncreated.

The ブラウザ手順 trail visualizes and edits ordered native browser operations in a
workspace `*.browser.json` file. It uses the exact action/steps schema accepted
by `hrns-browser`, including bounded per-selector waits. Save is hash-guarded;
stale edits and files outside the workspace are rejected. Saving does not run
the plan. **会話で使う** places a task in the composer; running it requires
a parent-configured secret broker and browser image/action. Ordinary Full then
loads the bundled `browser_run` recipe automatically. It accepts `plan_path` and
the saved `plan_sha256` so the agent can execute the saved bytes without copying
steps into a prompt; a changed plan stops before browser execution. Browser
page contents remain untrusted, and external effects are never replayed solely
because a plan is saved or reopened.
**会話で使う** saves a new or edited plan before composing the task. An
unchanged saved plan uses its existing SHA-256 without rewriting the file, so
it can also be selected from a read-only Web session. The agent still checks
that hash before browser execution.

The パイプライン trail edits workspace JSON specifications: ordered steps, model,
preset, granted backend, plugin paths, dependencies, inputs/outputs, memory and
limits. Saves share runtime Lua validation, reject stale file hashes, and require
an idle writable workspace. 保存して実行 submits the task to the ordinary parent
agent, preserving explicitly selected Lua policy. Select a recorded run to show
its per-step checkpoints on the graph; the UI compares that run's original JSON
with the saved file and keeps unsaved edits separate. A running checkpoint is
unknown without independent liveness evidence. Reports without an original source
path remain in キュー and are not assigned to a graph by guessing from their IDs.

The キュー trail reads native `run_pipeline` reports from the workspace and shows
per-step status, preset, backend, request/token receipts and handoff. It does not
require a Python fleet ledger. Missing measurements appear as 未計測. A persisted `running` checkpoint without liveness evidence appears as 不明. Traversal
and reports are bounded (64 report candidates, 500 rows, 1 MiB per report), with
truncation and read errors reported. Edit pipeline specifications in パイプライン
and the Lua control-flow model in ワークフロー.

Offline checks use Python **only as a test driver**:

```sh
HRNS_WEB_BIN="$PWD/target/release/hrns" \
  python3 -m unittest discover -s eval -p test_native_web.py
# Optional real-browser test; Playwright is a test dependency, not a product dependency.
HRNS_WEB_BIN="$PWD/target/release/hrns" HRNS_WEB_BROWSER=/absolute/path/to/chromium \
  python3 -m unittest discover -s eval -p test_native_web_browser.py
```

Set `HRNS_WEB_BIN` to test another Full binary. Tests run the actual server/worker
with an empty PATH; scripted responses exercise execution without approval,
continuation, cancellation, workflow persistence and real native pipeline receipts.
These checks are not live-model quality evaluations. The browser suite also opens the six work trails
at 390×844 and checks the open column, including the composer in 会話.

Ordinary Full Web startup attaches to the same private per-workspace queue as
the TUI. It starts no parent while idle; the first queue submission starts one.
The Web and TUI validate and save a job before starting the parent. Invalid
submissions cannot start it. If parent startup fails after the queue commit,
the job stays queued and the interface reports both the saved job and the
startup error; inspect the job rather than resubmitting the same ID.
キュー offers **親を起動する** when a writable automatic queue has
unfinished jobs but no active parent. It retries only parent startup, never job
publication, and is hidden for read-only and externally managed queues. A
successful start lets the saved job run without changing its ID or prompt.
Full Web conversations can also use the same parent queue tools as the TUI.
When an agent queues a job, the Web server tracks its saved watch, reads the
terminal job result and starts a continuation in the originating session.
For a repair chain that produces a saved plan, this continuation includes the
exact pipeline and training report paths and a bounded stopped-browser receipt
when the failed pipeline has one. The receipt distinguishes a failed selector
preflight from browser operations that already completed; it never declares
those earlier effects absent or automatically replays them.
This continues while the browser page is closed and after a Web server restart.
The session's conversation shows a short continuation notice; Queue retains the detailed
job result. All bounded session logs are scanned for saved watches at Web
startup; a warning appears if restoration fails. The initial Workflow
path is included in the parent policy before its first edit, so saving the graph
does not remove queue tools. An existing parent started by an older build with
no workflow path can still have a different policy identity until restarted.
Automatic continuations stop after bounded repeated failures;
the saved job remains inspectable in Queue.
Reopening Web with unfinished jobs restarts a stopped matching parent. Use
`--web-queue /operator/queue` for an explicit queue; that form starts its parent
at Web startup. A read-only or `--no-exec` Web session only observes the queue;
`--no-queue-autostart` selects an externally managed parent. Submission requires
a writable idle workspace. If the default queue is unavailable or its record
is unreadable, Web sessions still open and Queue shows the queue error without
replaying work. An invalid explicit queue remains a startup error. Submission
captures the saved specification in
`pipeline-jobs/<job-id>.json`, then submits a hash-pinned typed job to the attached
daemon queue and opens its result in Queue. The daemon executes that specification
through embedded Lua without another parent-model decision. The native parent
can execute after the browser and Web server have closed;
reconnect the Web UI to the same queue to inspect the result. Input and plugin
files are SHA-256 pinned at Web queue submission and read again at execution.
If a pinned file changes or disappears, the job fails before child dispatch;
the original bytes are not copied into the queue. Snapshots are ordinary
workspace files; changing the original specification does not change the queued
copy, while changing the queued copy makes the job fail before child dispatch.
A queue-publication failure retains the snapshot for inspection and does not
automatically resubmit. The daemon enforces its own model/target grants.
When a returned job records a repair plan, Queue shows its path and SHA-256 and
opens that plan directly in the Pipelines graph. It also offers
**記録された修復をキューに渡す** on a writable queue. The Web API checks that
the source job's latest receipt still names the exact plan and hash before
snapshotting it; the daemon checks the repair origin again at enqueue. The new
job links back to its source, and the source lists recent follow-ups. Inspect
the failed step's effects before submitting a repair; Web does not replay the
original workflow or interpret an unknown outcome as safe.
キュー shows 取消 for queued jobs and 停止 for running jobs with a live local
owner. Stop requests worker interruption; キュー shows that a stop was requested until the owner
records a terminal result. Effects may already have occurred and are not undone.
The job rows and result view show each job's durable model requests and tokens.
Estimated tokens carry 約. Missing usage is labelled 未計測, including for queued and running jobs.
Queue can also preview a saved builder JSON and queue native Lua generation,
training and declared deployment. Preview displays the objective, rounds, case
count and deployment target. It runs the embedded builder's pre-generation
checks with the Web invocation's current grants, without a model request or
report write. Submission repeats those checks under the workspace lock and
requires the previewed SHA-256, so a
changed source is rejected before a job snapshot is created. The selected queue
result shows acceptance, deployment status and the downstream report path.
Submission also records SHA-256/byte receipts for declared training inputs,
revision files and deployment sources. The daemon checks them again before
generation; a missing or changed file fails the queued job without running a
child. The bytes are not copied into the queue. Preview does not certify their
later availability or the outcome.

## コマンドと列

送信欄のモデルと推論強度のボタンは `/model` と `/effort` と同じ一覧を開きます。
`/model NAME:effort` で両方を指定できます。`/exec off` は次の依頼から実行を無効にし、`/exec on` は新しい会話を開始します。
`/status`、`/usage`、`/cost` は状況、`/plan` は計画、`/tools` は操作履歴、`/memory` は記憶の列を開きます。
「変更」または `/diff` は Git の差分と未追跡ファイルを表示します。`/copy` は最後の報告をコピーし、`/export [PATH]` は作業場所に保存してダウンロードします。
`/jobs`、`/job ID`、`/queue --in 10m 依頼`、`/queue-note`、`/pipeline`、`/harness` は会話からキューを扱います。

`@` でファイル候補を開き、Tab または Enter でパスを挿入します。行頭側の ↑↓ または Ctrl+P/N で依頼を呼び戻せます。
下書きは会話ごとにタブ内に保存され、入力欄は内容に合わせて伸びます。
Esc は候補を閉じます。下書きがある状態で停止するときは Esc を 1 秒以内に 2 回押します。Ctrl+L で新しい会話を開きます。

`!command` は作業場所を起点とする運用者のシェルです。`--access full`、コマンド実行の許可、書き込みの許可が必要です。
出力の上限は 256 KiB、実行時間の上限は 60 秒です。停止は Esc または「停止」で行います。

## 接続とログイン

`/accounts` で保存した接続を選択し、`/logout` でログアウトします。
`/login` の ChatGPT は、hrns を動かしているホストのブラウザで開いてください。
`--web-origin` 経由で利用するときは、ホストの端末で `hrns control login` を実行します。
Claude Code は既存の認証を選択でき、新しく認証する場合は端末で `claude auth login` を実行します。
Anthropic API キーは端末で `hrns control login-anthropic` を使って登録します。
