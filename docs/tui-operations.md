# hrns TUI: what you want to do, and how

Goal: for any basic operation a Codex or Claude Code user expects, this page has
an answer. "Checked" means driven in a real terminal (tmux) on 2026-11-04.

Web GUI のキーとコマンドの対応状況は [端末版との対応表](design-web-columns.md#purpose) を参照してください。

## Works

| I want to... | In hrns | Status |
|---|---|---|
| Start a new conversation | `hrns` (every start is new), `/new` or `/clear` | checked |
| Reopen the last conversation | `hrns --continue` | checked |
| Pick a past conversation | `/resume` (same as `/sessions`): newest first, each with its first request and how long ago, as in Claude Code | checked 2026-12-09 |
| Open a named conversation | `hrns --session NAME`, `/session NAME` | existing |
| Continue the conversation | Send a normal comment | Same retained conversation |
| See and change the model | `/model` (arrow keys: connection, then model, then effort; `Esc` goes back one step), `/model 2`, `/model NAME`; remembered for the next start | checked |
| Stop the model | `Esc`; `Ctrl+C` | existing |
| See what fills the context | The conversation states what remains after each answer and when it was compacted; `C:` on the status line | checked |
| Change the status line | `~/.config/hrns/statusline.lua`, based on `lua/statusline.lua`; a script may colour its segments; read at start, an error falls back to the default | checked |
| Discard a draft or quit | `Ctrl+C`, or `Ctrl+D` at the end of the text, clears the draft (`Ctrl+Y` restores it); on empty input either quits | checked |
| Add a comment while it runs | type and press `Enter`: the work keeps going and the note reaches the model with the next tool results; a note it never reached becomes the next request (TUI and Web) | checked |
| Send a note now | type, `Enter`, then `Enter` on the empty composer (Web: 今すぐ送る): it stops and the notes go as the next request | checked |
| Stop and rethink | `Esc` (Web: 停止): one quiet line, no error; notes not yet passed come back to the composer | checked |
| Run my own shell command | `!command` | checked |
| Write a long prompt in my editor | `Ctrl+G` (`$VISUAL`, `$EDITOR`, else `vi`) | checked |
| Mention a file | type `@part` then `Tab`; the path goes to the model as text, the file is not inlined | checked |
| Newline in the prompt | `Ctrl+J`, `Shift+Enter` | existing |
| Recall earlier prompts | `↑↓`, `Ctrl+P/N`; spans the previous conversation | existing |
| Scroll | `PgUp/PgDn`, wheel | existing |
| Select and copy text | Shift-drag (Option-drag in iTerm2/Terminal) | existing |
| Copy the last answer | `/copy` (macOS `pbcopy` only) | checked |
| Save the conversation | `/export [path]`; also printed to scrollback on exit | checked |
| See past tool calls | `/tools` | existing |
| Inspect MCP | `/mcp` or `/mcp status`. Use `/mcp tools [SERVER]` for tools and `Esc` to close | Full |
| Create project instructions | `/init` (asks the model to write AGENTS.md) | checked 2026-12-09: wrote an AGENTS.md fitted to the workspace |
| Review my changes | `/review` (asks the model; no edits requested) | checked 2026-12-09: read the diff and reported findings without editing |
| See usage and limits | `/status`, `/usage`, `/cost` | checked (tokens, no money) |
| Allow or forbid commands | `/exec on`, `/exec off` | existing |
| Log in / out | `/login`, `/logout`; choose ChatGPT, Claude Code or an Anthropic API key in `/login`. Use `/accounts` to switch or reconnect. For Claude Code, hrns switches only once the client confirms sign-in | logout checked on a temp store; `claude -p` route run live on short read/write tasks; API-key route run live 2026-12-09 (`--connection legacy --model claude-haiku-5-5`, one tool round trip) |
| Schedule work | `/queue [--in 10m] PROMPT`, `/jobs`, `/job ID` | existing |
| Quit | `/quit`, `/exit` | existing |
| Learn the commands | `/help`; unknown commands now say so instead of going to the model | checked |

### Works 一覧

| Works の操作 | core での扱い |
|---|---|
| 新しい会話 | そのまま動く（`hrns`、`/new`、`/clear`） |
| 最後の会話を再開 | そのまま動く（`--continue`） |
| 過去の会話を選ぶ | そのまま動く（`/resume`、`/sessions`） |
| 名前つきの会話を開く | そのまま動く（`--session`、`/session`） |
| 普通のコメントで続ける | そのまま動く |
| モデルを見る・変える | そのまま動く（`/model`）。`hrns control login-gemini` で Gemini の API キーを保存すると、Gemini も `/model` の接続の一つとして選べる（送信を受け持てる接続があるとき。そのキーで送る）。同じく `hrns control login-xai` で xAI の API キー（`xai-...`）を保存すると、Grok（`grok-*`）も選べ、xAI の Responses API へそのキーで送る（xAI 側には保存させない。推論の強さの指定は送らない） |
| モデルを止める | そのまま動く（`Esc`、`Ctrl+C`。Web は「停止」）。Claude Code の「Interrupted by user」と同じく、止めたことは「⎿ 止めました」の一行だけで、エラーや終了コードとして出さない |
| 文脈の残量を見る | そのまま動く（状態行の `C:`） |
| 状態行を変える | そのまま動く（`statusline.lua` に `profile` 値も渡す） |
| 下書きを捨てる・終了 | そのまま動く（`Ctrl+C`、`Ctrl+D`） |
| 実行中にコメントを足す | 止めずに次の区切りでモデルへ渡す（`Enter`）。表示は普通の依頼と同じ。終わるまでに渡せなかった分は次の依頼になる |
| 追記を今すぐ渡す | 空のまま `Enter`（Web は「今すぐ送る」）。止めて、追記を次の依頼として送る |
| 実行中に止めて考え直す | `Esc`（Web は「停止」）。まだ渡していない追記は入力欄に戻る（Claude Code と同じ） |
| 長いコマンドの途中経過 | 実行中の行に最新の一行だけ出し、履歴には流さない（Claude Code と同じ）。全部は `/tools` |
| 自分のシェルコマンド | そのまま動く（`!command`） |
| エディタで長文を書く | そのまま動く（`Ctrl+G`） |
| ファイルに言及する | そのまま動く（`@` と `Tab`） |
| 改行する | そのまま動く（`Ctrl+J`、`Shift+Enter`） |
| 以前の指示を呼び出す | そのまま動く（`↑↓`、`Ctrl+P/N`） |
| 以前の指示を探す | `Ctrl+R`（Claude Code と同じ）。入力中の文字を含む依頼を新しい順に。もう一度押すと前へ（TUI と Web） |
| スクロールする | そのまま動く |
| テキストを選んでコピー | そのまま動く |
| 最後の回答をコピー | そのまま動く（macOS の `/copy`） |
| 会話を保存 | そのまま動く（`/export`） |
| 過去のツール呼び出し | そのまま動く（`/tools`） |
| プロジェクト指示を作る | `--extensions +project` を指定して新しい会話から `/init` |
| 変更をレビュー | `--extensions +project` を指定して新しい会話から `/review` |
| 使用量と上限を見る | そのまま動く（`/status`、`/usage`、`/cost`） |
| コマンドを許可・禁止 | `/exec off` は次の指示から拒否。`/exec on` は新しい会話から有効 |
| ログイン・ログアウト | `/login` で接続先を選び、`/accounts` で切り替え・再認証、`/logout` でログアウトする |
| 作業を予約 | `--queue DIR` を指定して起動すると `/queue`、`/jobs`、`/job` が動く。未接続時は案内を表示 |
| 終了する | そのまま動く（`/quit`、`/exit`） |
| コマンドを調べる | そのまま動く（`/help`） |

## Web

| TUI の操作 | Web | 操作 |
| --- | --- | --- |
| 依頼・追記・停止・改行 | 動作 | Enter、実行中の送信は止めずに追記（ボタンは「追記」）、「今すぐ送る」、「停止」、Shift+Enter または Ctrl+J |
| `/help` | 代替 | 説明と引数を表示するコマンドパレット |
| `/new`、`/clear`、`/session NAME` | 動作 | 新規会話、名前付き会話へ切り替え。Ctrl+L でも新規会話 |
| `/sessions`、`/resume` | 代替 | サイドバーの会話一覧 |
| `/continue`、`/compact` | 動作 | 保存済みの仕事の再開、会話の圧縮 |
| `/init`、`/review`、Lua コマンド | 動作 | 起動時に登録したプロンプトコマンド |
| `/orchestrate` | 動作 | 対応拡張と `--access full`、書き込み・実行の許可が必要 |
| `/team` | 動作 | `+orchestrate` と `--access full`。動いているメンバーは入力欄の上に一人一行、Web は「カラムで並べる」 |
| `/approve CODE`、`/deny CODE`、`tui_ask` | 動作 | コードの送信、または承認ダイアログの 1・2・3 |
| `/status`、`/usage`、`/cost` | 動作 | 状況の列 |
| `/mcp` | 動作 | セッションメニューの「MCP」。モード、初回の送信量、サーバーと道具の取得状況を表示 |
| `/plan`、`/tools`、`/memory` | 動作 | 計画、操作履歴、記憶の列。記憶は `recoverable_compaction=true` が必要 |
| `/jobs`、`/job ID` | 動作 | キューの一覧とジョブの詳細 |
| `/queue`、`/queue-note` | 動作 | ジョブの予約と継続ジョブへの追記 |
| `/pipeline`、`/harness` | 動作 | パイプラインの投入・報告・再開・修復、ハーネス生成の投入 |
| `/model`、`/effort` | 動作 | 選択画面（`/model` は接続、モデル、エフォートの順）とコマンドの引数。送信欄にもボタン |
| `/accounts`、`/logout` | 動作 | 保存済み接続の選択、現在の接続のログアウト |
| `/login` | 代替 | ホストのブラウザで ChatGPT 認証。Claude Code の既存ログインを選択。Claude Code または API キーの新規認証に端末コマンドを表示 |
| `/exec on\|off` | 動作 | 送信欄の切り替えボタン。オンに戻すと新しい会話 |
| `/copy` | 代替 | ブラウザのクリップボード。報告にもコピーボタン |
| `/export [PATH]` | 動作 | 作業場所内に保存し、同じ内容をダウンロード |
| `/quit`、`/exit` | 代替 | 現在のブラウザタブを閉じる案内 |
| `!command` | 動作 | `--access full` とコマンド実行・書き込みの許可が必要。出力と終了コードを会話に表示 |
| `@` 補完 | 動作 | Tab または Enter で選択したパスを入力欄に挿入 |
| 入力履歴 | 動作 | 先頭行で ↑↓ または Ctrl+P/N。Ctrl+R で文字を含む依頼を探す |
| Ctrl+G の外部エディタ | 代替 | 入力欄が伸び、会話ごとの下書きをタブ内に保存 |
| 会話のスクロール、選択とコピー | 代替 | ブラウザのスクロールとテキスト選択。「最新へ」で末尾を表示 |
| `/diff` | Web 専用 | 変更の列。Git の差分と未追跡ファイル |

## MCP の確認

- `/mcp` は実行中にも開けます。↑↓ または PgUp/PgDn で移動し、Esc で閉じます。表示を開くと保存済みの情報を読み、サーバーへの接続は開始しません。
- `/mcp tools [SERVER]` では読み込んだ道具とキャッシュ内の道具を確認できます。会話には `mcp_search` の検索語と件数、`mcp_call` の呼び出し先を表示します。
- 初回の送信量はモデルの応答を確認してから表示します。認可記録を読み込めないときは読込件数と公開状態が不明になります。URI などを含む道具名は一覧と遅延呼び出しの表示で対象 ID に置き換えます。
- 待機中は `/mcp refresh` で一覧を再取得できます。`/mcp mode adaptive|eager|deferred` で開示方式を変更できます。メッセージがあるセッションで変更すると新しいセッションを開始します。操作には `--access full --extensions +mcp_servers` が必要です。Web の「再取得」と「自動」「即時」「遅延」も同じ操作です。

- ワークスペースの MCP サーバーを初めて探索・利用するときや、承認した設定が変わったときは、`hrns approvals show mcp NAME` と同じ設定概要と完全な SHA-256 を表示します。TUI では `1` でこのセッション中の許可、`2` で保存して許可、`3` または Esc で拒否します。Web の承認画面にも同じ選択肢があります。
- 確認中に設定が変わると、表示していた内容への回答は無効になります。開いている会話を切り替えると、その会話のセッション承認は失効します。ヘッドレス実行では永続承認済みのサーバーを使えます。
- TUI の `/approvals` と Web のセッションメニュー「承認」には、表示中のセッションの承認と、ワークスペースの永続承認が表示されます。書き込みが許可されている場合、TUI は `/approvals revoke RECORD_ID`、Web は各記録の「取り消す」で撤回できます。

### Skills over MCP

Full を `--access full --extensions +skills,+mcp_servers` で起動します。`/skills` でサーバー名、承認状態、名前の衝突を確認し、`/skill SERVER:NAME 依頼` または `/SERVER:NAME 依頼` で有効化します。TUI と Web の承認画面に全ファイルのパス、バイト数、SHA-256 が表示されます。`1` でセッション中の許可、`2` で保存、`3` または Esc で拒否します。承認画面が期限切れになった場合やセッションを切り替えた場合は、承認を開き直してください。

起動前に `/skills inspect SERVER:NAME` で全ファイルを確認し、`/skills approve SERVER:NAME` で承認できます。サーバーがディレクトリの探索に対応していれば、`/skills browse SERVER [URI]` で一覧にないスキルを探せます。

ヘッドレス実行の前に `hrns approvals inspect skill SERVER NAME` と `hrns approvals approve skill SERVER NAME --yes SHA256` で承認します。`hrns approvals revoke RECORD_ID` または UI の「承認」から撤回できます。ファイルが変わると再承認が必要です。

## Adding your own command

A Lua plugin can add a prompt command: `hrns.command{name="ship",description="...",prompt="..."}`,
then `hrns --plugin file.lua`. `/ship args` sends the prompt plus the arguments; it appears in `/help` and
Tab completion. `/init` and `/review` are defined this way in `lua/project.lua`. Commands that touch the terminal
(`/copy`, `!`, `Ctrl+G`) and the other built-ins stay in Rust.

## Checking

- `/compact`: checked 2026-12-09 on a short conversation; it compacts and says the size
  (a very short one can come out slightly larger, 4K → 5K).

## Claude Code's markdown commands

Files `.claude/commands/NAME.md` in the workspace or in the home directory, and Codex's
`~/.codex/prompts/NAME.md`, become `/NAME` in the TUI and the Web. The front matter's `description:` (or the first line) is the description;
`$ARGUMENTS` in the body takes what follows the command and `$1`..`$9` its words. A built-in or Lua command keeps its name.

## Being told when a run ends

Set `HRNS_NOTIFY` to a program (for example a script that calls `terminal-notifier` or posts to a chat).
When a run ends, hrns starts it detached with one JSON argument:
`{"type":"run-finished","session":"…","status":"…","reason_code":…,"summary":"…","cwd":"…"}`.

## Not available yet

| I want to... | Codex / Claude Code | Next step |
|---|---|---|
| Change reasoning effort | `/model` / `/effort` | `/effort VALUE` or `/model NAME:effort` (TUI and Web); kept for the next conversation |
| Paste an image | supported | write `@path.png` (also .jpg .gif .webp; `@"name with spaces.png"` for a name with spaces, which `@` completion inserts) in the request; the workspace file is attached when sent, and the model's own `read` of an image shows it the image. An image on the clipboard pastes with `Ctrl+V` in the TUI (macOS) and a normal paste in the Web: hrns keeps it in private state (not the workspace) and writes `@pasted-<16 hex>.png` into the request |
| Undo to an earlier message | `Esc Esc` | `/undo` (TUI and Web) or `hrns undo` (`hrns undo --list` shows what is recorded) puts back the files one run changed with write/edit, newest run first, up to ten runs; files a command changed, created or deleted are put back too when the workspace is small (about 5,000 entries, 4 MiB of text files up to 256 KiB each) and named otherwise; the conversation is not rewound. `Esc Esc` on an empty composer puts the previous request back to edit and resend |
| Take the last request off the conversation | `/rewind` (Claude Code) | `/rewind` (TUI and Web) cuts the saved conversation back to before the last request and hides it and what followed; the journal keeps it. Files stay as they are; `/undo` puts them back. |
| Expand a tool's output inline | `Ctrl+O` / `Ctrl+T` | `Ctrl+O` opens and closes finished tools' output (first 30 lines) in the conversation; `/tools` opens the full history |
| Manage settings in the TUI | `/config` | Config file |
| Drop a file | supported | dropping files on the TUI (the terminal pastes their paths) or on the Web composer attaches them: a workspace file is named as `@path`; from outside the workspace an image (PNG, JPEG, GIF, WebP up to 5 MiB) is kept privately as `@pasted-<16 hex>.<ext>` and a UTF-8 text file (up to 256 KiB) goes in as a fenced block under its name. Pasted prose stays prose: only text that is wholly paths of existing files counts as a drop |
| Collapse a long paste | `[Pasted text #N]` | a paste of 20 lines or more than 2,000 characters shows as `[貼り付け #N: L 行]` and is put back when sent (up to 128 KiB each) |


## Claude Code との差（2026-12-09 に比べた残り）

| Claude Code | hrns | 理由・次の手 |
|---|---|---|
| `Shift+Tab` で許可モード（確認・編集を自動承認・計画）を切り替える | `Shift+Tab` で読むだけのモード（`/exec off`）に入る（TUI と Web）。戻すのは `/exec on` か「実行」ボタンで、新しい会話になる | 広げる向きをキー 1 つにしないのは、実行中の会話の権限を広げないため |
| ToDo の一覧が会話の中で更新される | `--extensions +todo` で `todo` ツールが入り、一覧（☐ ▶ ☒）が会話の中で更新される（TUI と Web） | 核の要求には足さない（`tests/request_shape.rs` の予算のまま）。既定で入れるかは結果を見て決める |
| ツールの出力を `Ctrl+O` でその場に展開 | `Ctrl+O` で、終わったツールの出力（先頭 30 行）が会話の中で開き、もう一度押すと閉じる。全文は `/tools`。Web は操作ごとに開閉する | 同じ |
| 実行中の行に使ったトークン数 | 実行中の行は経過時間。使ったリクエストとトークンは、モデルが答えるたびに状態行の右端に出る | 置き場所が違うだけで、数字は見える |

## Opt-in memory map

With `recoverable_compaction=true`, idle `/memory [NODE_ID|-] [OFFSET] [GENERATION]` displays the active summary
hierarchy without calling a model. `/memory source SOURCE_ID [OFFSET]` opens a verified source page.
Use the shown continuation command for later pages and Esc to close. Node hashes/references are
validated independently of the original content, which is fully checked at source read time. Summary
text is historical data, not current proof. The view does not replay tools or write session state.
This is a read-only map, not decay, pinning, managed deletion or branch-memory selection.


With experimental `memory_decay=true` plus retention, `/memory` also shows the last saved prepared
projection stage, bytes, holds and exemptions. It is not a provider receipt. Idle `/memory summary NODE_ID
[BYTE_OFFSET]` reads the exact saved summary without a model call or conversation/journal mutation;
follow the displayed continuation offset. Node hash verification does not certify the summary's meaning.

継続goalには `/queue-note JOB 追加情報` で新しい情報を渡せます。元の目的と累積予算は維持され、待機中なら次の親ポーリングで実行対象になります。1件1024 UTF-8 bytes、goalあたり64件までです。終了・停止・実行結果不明のgoalには追加できません。実行中のTUIからも使用できます。

## 全体の判断（2026-12-10）

- 実行中の操作（追記・今すぐ送る・止める・止めたときの表示・長いコマンドの途中経過）、ToDo（`+todo`）、Ctrl+O、Ctrl+R、画像の貼り付け、Shift+Tab、`/resume`、`/init`、`/review`、`/compact`、Anthropic・Gemini・Antigravity の接続は、インストール済みの hrns で TUI と Web の両方を操作して確かめ、Claude Code と同じ答えが出ている。
- 残る差：Shift+Tab は読み取り専用への切り替えだけ（Claude Code の自動承認のモードはない）。ToDo は opt-in で、既定では入らない。
- 軽さ：バイナリは 10.3 MB で、+0.3% しか増えていない。`tests/request_shape.rs` は通っている。Pi Zero 2 W（rpi-zero2-01、メモリ 415 MB）で 2026-12-10 に実測した。aarch64-musl の Full（10,392,688 バイト）は `--help` が 9〜10 ms で返り、Full TUI は 1 秒以内に最初の画面を出し、待機中のメモリは 6.0 MB（VmHWM）だった。このとき、Linux だけで起きていたビルドエラー（`src/external_agents.rs` の `si_pid`）を見つけて直した。モデルとの往復は Pi では測っていない。認証情報を Pi に置かない決まりなので。

追記（2026-12-10）：利用者の判断で、Shift+Tab の自動承認と ToDo の既定化は入れない。これで、Claude Code との差として挙げていた行はすべて閉じた。Pi でのモデルとの往復は一度走らせたが、今の接続で gpt-6-luna が使えず、経路の失敗になった（`docs/replan-ledger.md`）。往復の時間は測れていない。

## 課題

- 並列実行のテスト：2026-12-10 に直した。全体の時間ではなく、4 本のコマンドの実行時間が重なっていたか（最後に始まったものが、最初に終わったものより前か）で判断するようにしたので、負荷が高くても結果は変わらない。
- Pi でのモデルとの往復（2026-12-10）：三回目で通った。3 回の要求に 48 秒、worker のメモリは最大 9.4 MiB、スワップは 0。ただ、課題は解けなかった（構造化した結果を出さずに終わった）。詳細は `docs/replan-ledger.md`。
- Linux の CI で `standalone_rust_checks_…` が落ちていた件：2026-12-10 に直した。テストの実行ファイルのハッシュを、ソースと同じ 1 MiB の上限で取ろうとしていた。Linux の rustc が作る実行ファイルは約 7.3 MB でこれを越え、macOS は 1,004,288 バイトで上限のわずかに内側だった。実行ファイルだけ 64 MiB まで取れるようにした。
