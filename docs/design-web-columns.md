# Web UI as a column strip (plggstrap)

Status: implemented. The build limits `ui/index.html` to 256 KiB.

Model prose in conversations and queue results is rendered as Markdown with text-only HTML, images and link destinations.

## Goal

Replace the six separate tabs of the Web UI with one workspace that opens
columns to the right. A person follows a session into a tool call, a browser
run, a step and its screenshot, and the address bar names that position.

## Desktop activity beside a conversation

`sessions.<session>.live` shares the player with the manual `computer` root.
Only an in-memory column resolves this step. Reloading a stale address folds
it back to the conversation. The initiating tab matches its input response's
`turn_started.turn` to `/api/live`'s owner-only `origin.session` and
`origin.turn`. The server joins the authenticated worker's PID and announced
run ID to the private socket publisher. No bearer or run ID goes in the trail.

The player subscribes in `waiting` because capture needs a viewer. It clears
the canvas on generation changes, abort or end. An unavailable stream leaves
the operation status independent. Each run gets at most one automatic start.
The column is reused across calls. Another tab can choose manual viewing.

Opening uses replacement history. The composer lives in a managed host,
and automatic opening waits for IME composition to finish. The strip can
show the conversation and the player together. On a phone **ライブを見る** and
**会話に戻る** reveal either column without removing it. Ending clears the
picture, keeps the outcome in the column and reveals the conversation.
Closing or navigating away aborts viewing. **操作を停止** uses the existing
worker stop route. See [Web desktop permissions](desktop-use.md#start-from-web).

## Before step 1

- `ui/index.html` is one hand-written file (86 KiB, one `<script>`, no
  library, no build step). The Rust binary embeds it; `src/web.rs` serves it
  with the `/api/...` routes on loopback.
- Six tabs, each a full-page view: Session, Workflow, Pipelines, Computer use,
  Browser, Fleet. Moving between related things (a queued job, its report, the
  pipeline it ran, the repair plan) means switching tabs and selecting again.
- The URL carries only the access capability (`?t=`). A position cannot be
  linked or restored.

## What plggstrap gives

- **Trail**: each column is opened from the one to its left. `resolveTrail`
  drops the tail a column does not offer, so a stale address folds to the
  deepest valid state. The address is `?x=<step>.<step>…`.
- **Workspace frame**: a pinned panel, a menu that folds to a rail, and a strip
  of columns with three widths (`fit`, `wide`, `read`). Below the small
  breakpoint the strip snaps one column per swipe.
- **Reveal**: a newly opened column glides into view and yields to the reader's
  first touch, wheel or key.
- **Scheme**: light and dark through `var(--pm-*)` and `html.dark`.
- Two sizes: the package root (whole framework, about 320 KiB before
  minification) and `plggstrap/columns` (trail, geometry, reveal and
  preference only, about 22 KiB, depends only on `plgg`).

## Purpose

Web は Full hrns の GUI です。日常の開発を、端末版と同じ会話で進めます。
会話を最初に開き、操作を選ぶと右に詳細を開きます。送信、途中出力、停止、訂正、承認を会話内で扱います。
各ターンは端末版と同じワーカープロセスで実行し、起動時の権限と予算を引き継ぎます。

| TUI の操作 | Web | 操作 |
| --- | --- | --- |
| 依頼・追記・停止・改行 | 動作 | Enter、実行中の送信は止めずに追記、停止、Shift+Enter または Ctrl+J |
| `/help` | 代替 | 説明と引数を表示するコマンドパレット |
| `/new`、`/clear`、`/session NAME` | 動作 | 新規会話、名前付き会話へ切り替え。Ctrl+L でも新規会話 |
| `/sessions`、`/resume` | 代替 | サイドバーの会話一覧 |
| `/continue`、`/compact` | 動作 | 保存済みの仕事の再開、会話の圧縮 |
| `/init`、`/review`、Lua コマンド | 動作 | 起動時に登録したプロンプトコマンド |
| `/orchestrate` | 動作 | 対応拡張と `--access full`、書き込み・実行の許可が必要 |
| `/approve CODE`、`/deny CODE`、`tui_ask` | 動作 | コードの送信、または承認ダイアログの 1・2・3 |
| `/status`、`/usage`、`/cost` | 動作 | 状況の列 |
| `/plan`、`/tools`、`/memory` | 動作 | 計画、操作履歴、記憶の列。記憶は `recoverable_compaction=true` が必要 |
| `/jobs`、`/job ID` | 動作 | キューの一覧とジョブの詳細 |
| `/queue`、`/queue-note` | 動作 | ジョブの予約と継続ジョブへの追記 |
| `/pipeline`、`/harness` | 動作 | パイプラインの投入・報告・再開・修復、ハーネス生成の投入 |
| `/model`、`/effort` | 動作 | 選択画面とコマンドの引数。送信欄にもボタン |
| `/accounts`、`/logout` | 動作 | 保存済み接続の選択、現在の接続のログアウト |
| `/login` | 代替 | ホストのブラウザで ChatGPT 認証。Claude Code の既存ログインを選択。Claude Code または API キーの新規認証に端末コマンドを表示 |
| `/exec on\|off` | 動作 | 送信欄の切り替えボタン。オンに戻すと新しい会話 |
| `/copy` | 代替 | ブラウザのクリップボード。報告にもコピーボタン |
| `/export [PATH]` | 動作 | 作業場所内に保存し、同じ内容をダウンロード |
| `/quit`、`/exit` | 代替 | 現在のブラウザタブを閉じる案内 |
| `!command` | 動作 | `--access full` とコマンド実行・書き込みの許可が必要。出力と終了コードを会話に表示 |
| `@` 補完 | 動作 | Tab または Enter で選択したパスを入力欄に挿入 |
| 入力履歴 | 動作 | 先頭行で ↑↓ または Ctrl+P/N |
| Ctrl+G の外部エディタ | 代替 | 入力欄が伸び、会話ごとの下書きをタブ内に保存 |
| 会話のスクロール、選択とコピー | 代替 | ブラウザのスクロールとテキスト選択。「最新へ」で末尾を表示 |
| `/diff` | Web 専用 | 変更の列。Git の差分と未追跡ファイル |

## 表示用語

| 対象 | 表示 |
| --- | --- |
| 入口と実行の記録 | 会話、依頼、操作、報告（hrns の申告）、実行、ターン |
| 起動時の条件 | 作業場所、モデル、推論の強さ、確認、ファイルの変更、コマンドの実行、コマンドの範囲 |
| 件数と資源 | リクエスト、トークン、秒、バイト、約、未計測、1 回の実行の上限、親の上限 |
| ワーカープロセス | 実行中の仕事なし、実行中: 会話名 |
| 会話の直近の結果 | まだ実行していません、実行中、完了 · 操作 N 件、終了 · 操作 N 件（失敗 M 件）、失敗、取消、不明、キューに引き継ぎました |
| ジョブの状態と印 | ○ 待機中、▶ 実行中、✓ 完了、× 失敗、? 不明、− 取消 |
| 記録 | この実行の条件、前の実行の続き、ハーネスの改訂、システムプロンプト、内部の記録を表示、元の値 |
| 作業を渡す | キュー、ジョブ、常時稼働の親、仕事を渡す、エージェントの生成・ID でジョブを開く |
| 進め方と記録の列 | パイプライン、ステップ、ワークフロー、状態、遷移、ブラウザ手順、画面操作の記録 |
| 操作ボタン | 送信、停止、保存、開く、新規、再読み込み、閉じる |

`不明` には、何を確認できなかったかと、次に確認する記録を添えます。最後の列は表示できる幅を使い、
本文は読みやすい幅に収めます。

## Layout

| Part | Content |
| --- | --- |
| Sidebar (folds to a rail or opens as a drawer below 1024px) | 新しい会話、会話一覧、道具（キュー、ワークフロー、パイプライン、ブラウザ手順、画面操作の記録）。 |
| Sidebar foot | Light and dark scheme toggle. |
| Screen foot | The full-width invocation bar shows 作業場所, モデル, 推論の強さ, コマンドの範囲, 確認 接続、文脈の使用量、実行状態 on every screen. |
| Narrow bar | The menu control and hrns. |
| Strip (opens rightward) | The trail from the chosen menu entry. Column heads show the title and carry a short note where space permits. |

### Trails

| Root | Steps (each opens the next column) |
| --- | --- |
| 会話 | Conversation → operation with inputs and result (`read`) → linked evidence where available. A team run's board lays its members out as sibling columns (`a{run}-{index}`, one per member: status, elapsed time, newest output line, verdict, tokens and answer) |
| キュー | 常時稼働の親とジョブ一覧 → ジョブ → 結果 → ステップの記録 → 修復計画 → パイプラインの図。ルートから仕事を渡す（`new`）、エージェントを生成する（`build`）、パイプラインの結果の各列も開く |
| ワークフロー | Graph (`wide`) → state → transition |
| パイプライン | Specification list → graph (`wide`) → step → recorded run checkpoint |
| ブラウザ手順 | Plan list → plan → step |
| 画面操作の記録 | Run list → run → step → screenshot (`read`) |

An absent or stale root opens the current conversation at `?x=sessions.<name>`.
The transcript groups requests, operations and reports by run. Each operation
row opens its own column. The fixed 条件 summary opens the latest run’s
conditions. Earlier runs whose conditions differ offer この実行の条件 in the log.
Both views nest システムプロンプト in a separate disclosure. Older records show
記録なし for facts they did not capture. 内部の記録を表示 groups the raw
record into events, shows short scalar values inline, and marks the size of
expandable values. The browser remembers the switch choice.

Steps are short product-defined strings, for example
`?x=computer.r-20261125-1650.s-1.shot`. A step that is a file name keeps its
percent-encoding once, with `.` reserved for the separator:
`?x=pipelines.pipelines%2Fdemo%2Ejson`. Step codes never contain a path, a
prompt or a secret: lists are addressed by the identifiers the API already
returns. The browser exchanges the private `#hrns=` link and removes the
fragment. Only the trail remains in the address.

Cross-links become steps instead of tab switches: a tool call that ran
`operate_browser` opens that run's column; a queue result that records a repair
plan opens the plan and then the pipeline graph.

## Build and embedding

- Source moves to `ui/src/*.ts`. `plgg-bundle` produces one self-contained
  `ui/index.html` (script and CSS inlined), which is committed.
- `cargo build` keeps embedding `ui/index.html` and needs no Node. Node is a
  development tool for the UI only, as Python is a test driver only.
- A check fails when the committed `ui/index.html` does not match a fresh build
  of `ui/src` (run where Node is available; skipped with a stated reason
  otherwise).
- The plggstrap design system uses the `^0.7.0` dependency range. The
  `plgg` and `plgg-view` dependencies are pinned to exact versions.

## Which part of plggstrap

hrns draws columns with `plgg-view` and takes trail, geometry, reveal and
preference from `plggstrap/columns`. The build generates the workspace
stylesheet from the root package. The declarative scheduler (`schedule`, `declare`) is not used in the
first step: the Workflow and Pipelines graph editors and the live event stream
are not lists and details, and they would need escape hatches.

The build caps `ui/index.html` at 256 KiB.

## Server

- `GET /api/about` exposes startup facts under the same capability, Host and
  Origin checks as the other routes. The conversation strip uses existing routes for
  run status, queue counts and recorded screen runs. Web starts workers with
  the `--access` level given at startup (`hermetic` by default; `workspace` and `full` are accepted since 2026-11-27 by the owner's decision, as in the terminal UI).
  File changes, command execution, command scope and interaction policy are
  independent startup facts. Auto-started queue parents use `hermetic`.
  The handover form reads the active parent's reported model, access and
  startup ceilings, or the planned auto-start conditions when known.
  The parent budget covers all jobs. Each ordinary run also has its own
  request and token ceilings.
- Capability notices use startup configuration for the built-in browser
  requirements and use the workspace's latest recorded run to compare its tools with a workflow state.
  Facts that require a run stay unknown until recorded.
- The session index keeps its array of names and includes modification times.
  The Web and terminal lists use the same conversation-journal check.
- `/api/computer/screenshot` and the other read routes already bound size and
  confine paths; the trail adds no new way to name a file.
- Read-only and `--no-exec` sessions show the same columns with editing
  controls disabled, as today.

## Steps

1. Frame, menu, pinned session panel, trail address, and the Computer use
   trail (smallest, read-only). Old tabs stay reachable for the rest.
2. Sessions and Queue trails, with the cross-links.
3. Pipelines, Workflow and Browser plans (the editors move into `wide`
   columns unchanged in behaviour).
4. Remove the old tab views.

After step 4 (2026-11-26):

5. The page took plggmatic's monochrome look (see Appearance).
6. The pinned session panel was removed. It stayed between the sidebar and the
   strip whatever was open, and beside Pipelines, Workflow or Queue it meant
   nothing. The conversation is now the second column of the Sessions trail.
7. `--web-origin https://HOST[:PORT]` lets a proxy the person runs (for example
   `tailscale serve`) present the page from another address. The server still
   listens on loopback only. See [ui/README.md](../ui/README.md).
   `--tailnet` runs that `tailscale serve` itself, in the foreground as a
   child, for as long as Web runs: 443 if free, else the next free port from
   8444 (`--tailnet-port N` picks one); a served port is never replaced and
   Funnel is never used. The capability URL is still required. This is the
   first step toward hrns users and processes reaching each other on a tailnet.
8. Use plggmatic 0.4.1's standard screen and build-time kit CSS.
9. Add the Japanese 概要 landing page, grouped navigation and invocation
   facts. Present each conversation as requests, operations and reports, with
   a switch for the raw event records.
10. Localize the five work trails. Put parent state, usage and recorded results
    first in キュー and move job handover and generation to `queue.new` and
    `queue.build`. Both addresses fold to キュー if submission is unavailable.
    Open saved パイプライン and ブラウザ手順 from rows. Use shared outcome labels
    for jobs, checkpoints and screen records. Use the full overview width and
    split its content at 900 px of available width.

## Tests

- `eval/test_native_web*.py` (77 tests when the work began, 85 now) address elements by id. Each step keeps
  the ids of the views it has not moved and migrates the tests of the views it
  has, in the same commit. No test is deleted without a replacement that checks
  the same behaviour.
- New: a stale `?x=` folds to the deepest valid column; a trail step never
  reaches a file outside the workspace; the capability is required with any
  trail; the phone width shows one column; the committed page matches the
  source.
- `tests/request_shape.rs` is unaffected (no model-facing change).

## Implementation

- hrns draws the columns with `plgg-view` and uses logic from `plggstrap/columns`.
- Node builds the TypeScript into one committed HTML file. The original budget
  described an inlined script. The shipped page meets the same 256 KiB cap
  with one gzip payload containing the classic page script and the TypeScript
  bundle. The loader uses DecompressionStream, executes the page script first
  and then appends the module. The appearance initializer runs inline before
  the styles, and the generated kit and workspace styles stay inline.
- The strip measures the columns' base widths before reveal and gives the
  last column the remaining width. At 1,280 px or wider a graph and its direct
  editor fit together. Below that width the editor can return to its graph
  with 図に戻る. A detail column provides a return control when the parent
  scrolls out of the viewport. Below 640 px each trail shares the menu bar with its current column title
  and close or return controls. The current conversation stays mounted in 会話 or in hidden storage so its draft,
  log and scroll position survive navigation.
- Tool calls use their order in the session log. Queue step codes use the
  job's report order and the recorded step ID. Queue repair plan paths stay out of the Queue address. The plan column opens
  the Pipelines trail at its graph.
- Pipelines and Browser plans check saved names against their server lists
  before restoring document columns. Explicit opens outside the list and new
  drafts use page-local codes until a saved name is listed.
- Closing a column keeps its editor mounted. Switching documents keeps dirty
  form values in memory. Viewing a field leaves its stored value and the
  absence of optional keys intact. The file and list indicate unsaved edits.

## Not done

- The declarative scheduler (`schedule`, `declare`) is unused.

## Appearance

The build inlines `kitCss(pragmaticTheme)` from the plggstrap design system
ahead of hrns's stylesheet. The kit styles the frame, navigation, drawer and
controls in both schemes. hrns keeps its `fit`, `wide` and `read` widths and
reveal glide, so the strip omits the kit's equal-sharing `pm-share` class.
