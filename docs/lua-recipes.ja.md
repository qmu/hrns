# hrns Full: Lua API とレシピブック

hrns は Rust の中核を小さく保ち、エージェントの方針を Lua に置きます。**Full**
プリセット（`--features full`、`--preset full`）は Standard の上に 2 つの Lua
モジュールを足します。**実行時に伸縮するリソース**（`h.resources`）と
**意思決定モデルへの問い合わせ**（`h.decide`）です。`recipes/` のレシピは、
公開 API だけで作ったプラグインで、`--plugin` で読み込めます。下の各レシピは、
そのまま Full の機能説明にもなっています。

英語版: [lua-recipes.md](lua-recipes.md)

## ほかのハーネスと何が違うか

多くのハーネスは、モデル、reasoning effort、出力の大きさを起動時に固定します。
hrns では親が**上限**を渡し、エージェント自身の Lua がその内側でリクエストごとに
動かします。失敗した直後だけ深く考える、探索は安く済ませる、応答が切れたときだけ
出力上限を広げる、高くつく一手の前に小さな意思決定モデルに聞く、といった具合です。
Rust がすべてのリクエストを上限と照らし直すので、プラグインが工夫しても権限は
増えません。

## 上限の渡し方（親の側）

```json
{
  "model": "@cf/deepseek-ai/deepseek-v4.1-flash-1017",
  "max_output_tokens": 2048,
  "model_options": { "reasoning_effort": "low" },
  "elastic": {
    "max_output_tokens": 8192,
    "efforts": ["none", "high"],
    "models": ["@cf/qwen/qwen3-4b-decider"]
  }
}
```

- `max_output_tokens`: Lua が 1 リクエストに選べる出力上限の最大値です。
- `efforts`: 既定に加えて Lua が選べる reasoning effort です。
- `models`: Lua が呼べる追加のモデル（意思決定モデル）です。主モデルは常に使えます。
- 仲介つきの経路（OAuth のコントローラ、親の supervisor）ではモデルと effort が
  コントローラの方針に固定されるので、伸縮しません。`h.resources.ceilings()` は
  これを `brokered = true` で示します。
- どの呼び出しも、worker のリクエスト数とトークンの予算を共有します。

## API 一覧

### 中核（全プリセット）

| API | 役割 |
| --- | --- |
| `h.tool{name, description, parameters, run}` | モデルが呼べるツールを登録する |
| `h.on(event, fn)` | イベントを観察する（`assistant`、`tool_start`、`tool_end`、`compaction`、`resources` など） |
| `h.hooks.before_request(request, state)` | 各リクエストを整える（messages、tools、`options`） |
| `h.hooks.after_response(state, response)` | 受け取った各応答に反応する |
| `h.hooks.on_length(state, response)` | 応答が出力上限で切れた。true を返すと再試行する |
| `h.hooks.before_tool`、`h.hooks.before_finish(state, text)` | ツール呼び出しを止める。文字列を返すと完了を保留する |
| `h.model(state, request)` | 圧縮と再試行の規則つきの 1 回のモデル呼び出し |
| `h.emit(state, event)` | セッション記録と `h.on` の観察者にイベントを書く |
| `h.fit`、`h.preview`、`h.truncate`、`h.utf8_prefix` | 長さに上限のある文字列の道具 |
| `host.budget_status()` | 残りのリクエスト数、トークン停止閾値、直前に計測できた場合の`last_measured_input_tokens`。トークン閾値は厳密な支出上限ではなく、完了した1リクエスト分だけ超えることがあります。 |

Standard は、圧縮（`h.compact`）、サブエージェント（`h.delegate`）、ワークフロー
計画、記憶、live モジュールを足します。

### Full のソース閲覧

Full 専用の `find_paths` は、テストの配置を推測せずにファイル名やパスの一部を
ASCII の大文字小文字を区別せず探します。例: `{"query":"test_native_terminal"}`、
`{"query":"test_","path":"eval"}`。最大 64 パスを返し、結果の打ち切り
`truncated` と元の一覧の打ち切り `listing_truncated` を別々に示します。
どちらかが真ならパスや検索語を絞ってください。ファイル内容は読みません。

組み込み `search_many` は、独立したリテラル検索を 1〜4 件まとめて実行します。
例: `{"queries":[{"query":"fn read_lines","path":"src"},{"query":"read_many","path":"lua"}]}`。
結果ごとに一致箇所、スキップ数、`truncated` を返し、一件が途中で切れても後の
検索結果は残ります。Full 専用で、ツール出力枠が 4096 バイト以上のときに使えます。
Workflow のツール許可リストでは、必要な場合に `search_many` を明記します。

`lua_syntax` は同梱 Lua で作業領域の Lua ファイルを実行せずに構文確認し、
確認したバイト数と SHA-256 を返します。変更した Lua ファイルをすべて
確認すると、Full の編集後チェック条件を満たせます。構文が通っても動作の
検証にはならないため、必要な動作確認は別に実行します。

### Full のソースパッチ

`apply_patch` は既存の UTF-8 ファイル 1 件に、行番号と文脈が一致する unified
diff のハンクを適用します。`path` と、`@@ -旧行,行数 +新行,行数 @@` から
始まる `patch` を渡します。全ハンクを検査してから、ファイル全体のハッシュを
確認し、1 回の原子的な書き込みを行います。曖昧な文脈一致、改名、削除には
対応しません。作業領域のロックを使わない別の書き手とは、ハッシュ確認後に
競合する可能性があります。Python、Git、シェルは呼びません。任意で承認プラグインを
入れた場合は、このツールも承認対象になります。

### Full のコマンド実行時のファイル観測

`exec` には既知の作業ファイルを最大 8 件指定する `observe_paths` を渡せます。
例: `{"argv":["cargo","check"],"observe_paths":["src/main.rs"]}`。
Full はコマンド前後に指定パスを確認し、通常の終了状態とともに
`created_bytes`、`removed_bytes`、`changed_bytes`、`same_bytes`、
`same_absence`、`unverified` を返します。ファイル不在を確定するのは
ファイル未発見のエラーだけです。読めないパスや安全でないパスは `unverified` です。
同じ観測結果でも一時的な副作用がなかった証明にはなりません。
観測対象は指定したパスだけです。コマンドでソースを編集する場合に使えます。
Minimum と Standard の `exec` は従来どおりです。

### Full: `h.resources`

| API | 役割 |
| --- | --- |
| `h.resources.ceilings()` | 渡された上限: `max_output_tokens`、`efforts`、`models`、既定値、`brokered` |
| `h.resources.get()` | 次のリクエストで使う値 |
| `h.resources.set(options, reason)` | 以降のすべてのリクエストを変える。キーは `max_output_tokens`、`reasoning_effort`、`model`、`context_bytes`（作業文脈。8192 から親の値まで。圧縮がこれに従う） |
| `h.resources.once(options)` | 次の 1 リクエストだけを変える |
| `h.resources.reset()` | 親の既定値に戻す |
| `h.resources.budget()` | `host.budget_status()` と同じ |
| `h.resources.policy` | 組み込みの方針: `expand_on_length`、`pace_effort`（どちらも既定で有効） |

組み込みの方針は 2 つです。出力上限で切れた応答は、上限を倍にして（最大で天井まで）
再試行します。これは最大 3 回までです。トークン予算の残りが 4 分の 1 を切ったら、
上げていた effort を既定に戻します。

### Full: `h.decide`

```lua
local choice, record = h.decide{
  question = "次の一手は探索か、変更か?",
  evidence = "...",
  options = { { id = "explore", text = "もっと読む" }, { id = "change", text = "ファイルを直す" } },
  model = "@cf/qwen/qwen3-4b-decider",   -- 省略時は h.decision.default_model
  effort = "none",                         -- 省略可
  fallback = "change",                     -- 応答が選択肢を名指さなかったときの値
}
```

選択肢の id だけで答えさせる、小さな 1 回のリクエストです。記録は
`h.decision.log` に残ります。速くて安く答えるモデルなら、どれでも意思決定モデルの
席に置けます。意思決定専用のモデルは、この席によく合います。

### Full: `h.clef`（確率を返す意思決定モデル）

```lua
hrns.decision.clef_model = "clef-flash"
local answers = h.clef(state_view, {
  done = { type = "noul", instructions = "要件はすべて満たしたか?" },
  next = { type = "choice", instructions = "次は?", criteria = { finish = "報告", verify = "テスト" } },
  difficulty = { type = "score", instructions = "次の一手の難しさは?", criteria = { "定型", "中くらい", "難しい" } },
})
-- answers.done.noul = 0.83、answers.next.choice と .probabilities と .confidence、answers.difficulty.score
```

Cloudflare Workers AI の **Clef**（`@cf/cloudflare/clef`、`clef-omni`、`clef-flash`）の
ような意思決定モデルは、状態と型付きの質問を受け取り、選択肢ごとの確率を返します。
Lua は文章を読み解かずに、確信度で判断できます。Rust の `host.decide` は、親が許した
宛先に JSON を送るだけで、主モデルとは別の枠を使います。

```json
"elastic": { "decision": { "max_calls": 16,
  "models": { "clef-flash": "https://api.cloudflare.com/client/v4/accounts/<id>/ai/run/%40cf/cloudflare/clef-flash" } } }
```

パスの `@` は `%40` と書きます（URL の検査が `@` を拒むため）。意思決定の呼び出しは
主モデルのリクエスト枠を使いません。`host.budget_status()` が `decision_calls`、
`decision_tokens`、`decision_calls_remaining` を返します。意思決定モデルの
報告済み総トークンは、ワーカー共通のトークン閾値を消費します。
入力のみ、または使用量が返らない場合は推定扱いとし、常駐親の予約枠を返還しません。
`hrns.decision.clef_model` を
設定すると、`h.decide` は Clef の `choice` 質問として問い合わせ、選ばれた id を確率と
確信度つきで返します（`min_confidence` を下回ると fallback）。ほかの意思決定サービス
（例: Jev）も同じ形でつなげます。宛先を許可し、送る中身を Lua で組み立てるだけです。

### Full: `h.flow`（見えるワークフロー）

ビジュアルプログラミングではなく、制御フローだけをモデル化します。ワークフローは小さな
JSON のグラフで、**状態**（使えるツール、reasoning effort、その状態での指示）と、条件を
1 つずつ持つ**遷移**からできています。それ以外の振る舞いは Lua のままです。モデルが
決まった小さな形なので、どのワークフローも常に絵にでき、確かめられ、編集できます。

```json
{ "version": 1, "start": "explore",
  "states": {
    "explore":   { "label": "Explore", "tools": ["read","list","search"], "effort": "low",
                   "note": "変更の前に README.md とそこから参照される文書をすべて読む。" },
    "implement": { "label": "Implement", "tools": ["read","list","search","write","edit","append","exec"] },
    "verify":    { "label": "Verify", "tools": ["read","list","search","exec"] } },
  "transitions": [
    { "from": "explore",   "to": "implement", "when": { "after_turns": 2 } },
    { "from": "implement", "to": "verify",    "when": { "used": "write" } },
    { "from": "verify",    "to": "implement", "when": { "exec_failed": true } },
    { "from": "verify",    "to": "review",    "when": { "decision": { "question": "レビューに進めるか?", "threshold": 0.6 } } } ] }
```

状態は `context_bytes` で、その状態の間だけ作業文脈を小さく保てます。

条件は 6 種類です。`after_turns`、`used`（その状態でツールが成功した）、`exec_ok`、
`exec_failed`、`decision`（Clef のはい/いいえの確率が `threshold` 以上）、`always`。
遷移は毎回のリクエストの前に、並び順に確かめます。状態にないツールは、モデルに見せる
一覧から外したうえで、実行の直前にも拒否します。`finish`、`plan`、`result_read` は常に
使えます。親の上限の外の effort は無視し、`flow_warning` イベントを出します。worker は
最初に `flow_definition` を、移るたびに `flow_state` を出すので、UI はセッションだけから
グラフを描いて今いる状態を光らせられます。

- Lua から: `hrns.flow.define(table)`（または `load(json_text)`）。同じ検査がかかります。
- UI から: `hrns --web` で起動し、作業フォルダ外に JSON を保存します。
  別の保存先には `--flow FILE` を指定します。
  **Workflow** タブでグラフを描き（状態はドラッグで動かせます）、今いる状態を光らせ、
  状態はラベル付きのフォーム（表示名、開始、ツール、effort、指示）で、遷移は表で編集して
  保存します。次の実行は、保存したファイルを JSON として直接読み込みます。
  部品にはすべてラベルと id があるので、ブラウザを操作する AI も人と同じように編集できます。
- 例: `recipes/flows/explore_implement_verify.json`。

## レシピ

| レシピ | ファイル | 示している Full の機能 |
| --- | --- | --- |
| 大きなファイルを分けて書く | `recipes/append_writer.lua` | Lua からのツール追加。応答上限超えへの対策 |
| 失敗した直後だけ深く考える | `recipes/effort_escalation.lua` | `h.resources.once` とイベント |
| 探索は安く | `recipes/step_router.lua` | Full の一括調査ツールも含む手番ごとの effort 振り分け |
| 意思決定モデルで完了を確認 | `recipes/finish_gate.lua` | `h.decide` と完了の関門 |
| 元ファイルと要件による完了レビュー | 親の設定プラグインの後に `recipes/evidence_finish_gate.lua` | Fullの任意機能。親が指定した要件と最大4ファイルの変更前後を、自己申告を含めず別のモデル呼び出しで確認する。元の証拠・判定対象・回数は再開後も保持し、同じ変更や中断済み呼び出しを再判定しない。証拠不足を完了にせず、追加呼び出しは親の予算を消費する。設定の `max_output_tokens` は親の出力上限以内で指定でき、省略時は64と親上限の小さい方。出力枠も保存スコープの識別に含む。モデルの同意は独立した正しさの証明ではない |
| 人の承認 | `recipes/approval_gate.lua` | UI での承認、`before_tool`、保存される状態 |
| 秘密を使う Web 操作 | `recipes/broker_http.lua` | 親の秘密の仲介、ネットワークのない子。ネイティブの `broker_actions` で値を見ずに設定済み操作を把握（[設定](native-secrets.md)）。GET が受信済み 502/503/504 なら記録つきで一度再試行。結果不明の通信と POST/PUT は自動再実行しない。 |
| Google DriveへのPDF保存 | `recipes/drive_upload.lua` | 親がOAuth更新とバイナリを扱い、フォルダID・ファイル名付きで送信。[設定と制限](native-secrets.md#google-drive-uploads) |
| S3への署名付き保存 | `recipes/s3_upload.lua` | 親がSigV4署名と一時認証情報を扱い、子には鍵を渡さない。[設定と制限](native-secrets.md#s3-signed-uploads-and-read-back) |
| PDFのテキスト化 | `recipes/pdf_text.lua` | 任意の隔離Poppler画像を使い、PythonなしでUTF-8テキストを保存 |
| 請求書JSONからCSV | `recipes/invoice_csv.lua` | 六項目を検査して、Luaで番号順のCSVを作成 |
| CSVからDuckDB | `recipes/csv_duckdb.lua` | 任意の隔離DuckDB CLI画像を使い、パスと表名を検査。Python不要 |
| 親の定期巡回 | `recipes/daemon_checkin.lua` | `--daemon-policy`で選択。予約・前回結果の引き継ぎ・終了記録のアーカイブ。`--plugin`用ではありません（[設定](native-daemon.md)） |
| セッション切れで再ログイン | `recipes/session_keeper.lua` | `tool_end` の観察、その回だけの注記 |
| 予算が尽きる前に完了 | `recipes/budget_finisher.lua` | その回だけの注記、`host.budget_status` |
| 完了前の確率チェック | `recipes/clef_finish_gate.lua`（＋`clef_state.lua`） | `h.clef` のはい/いいえ質問、意思決定の枠 |
| 意思決定モデルが effort を決める | `recipes/clef_effort_router.lua`（＋`clef_state.lua`） | `h.clef` の点数質問、`h.resources.once` |
| Lua で組むワークフロー | `recipes/flow_with_review.lua` | `hrns.flow.define`、意思決定の遷移、UI で描ける |
| 切れたときだけ出力を広げる | 組み込み（`resources`） | `on_length` フック |
| 予算に合わせて抑える | 組み込み（`resources`） | `h.resources.budget` |

Fullの親に秘密ブローカーが設定され、コマンド実行が許可されている場合は、
`broker_actions`、`broker_authenticate`、`broker_http`、
`verify_remote_sha256`を標準で使えます。最初の三つは同梱Luaで登録され、
`--plugin recipes/broker_http.lua`の明示指定も引き続き可能です。
照合では登録済み操作、HTTPS URL、小文字64桁の期待SHA-256を渡すと、
親がGETで最大16 MiBまで読み戻し、実際のハッシュと
`verified`を返します。本文は返さず、作業領域にも保存しません。
OAuth操作では先に明示的に`broker_authenticate`を呼びます。読み戻しの失敗や
結果不明は、先行する書き込みの失敗を意味しません。

`make_invoice_csv` は `records`（1～16個の `json/INV-<数字>.json`）と相対
`.csv` の `output` を受けます。請求書番号・日付・整数の税抜額/税額/合計・加算を
確認し、CSVの引用符を処理して番号順に保存します。出力先のディレクトリは
事前に作成してください。`csv_to_duckdb` は相対 `.csv` 入力、相対
`.duckdb` 出力とASCIIの表名を受け、親が選んだ隔離画像の `duckdb` CLIを
実行します。終了状態・タイムアウト・出力切断・コンテナ削除を確認してから
成功を返します。両方とも選択式のプラグインです。保持した実モデル生成の
Poppler抽出Luaと組み合わせた六段階の固定応答試験、およびDBアップロード後の
同一ホスト親復旧試験は通過しました。CSV/DBの実モデル生成や実クラウドでの
動作を示すものではありません。

### 大きなファイルを分けて書く

強いモデルは 1 回の応答でファイル全体を書こうとして、応答上限（文脈の半分）や
出力上限に当たります。このレシピは `append` ツールを足します。モデルは最初の部分を
`write` で書き、残りを `append` で 1 応答 1 部分ずつ足します。

### 失敗した直後だけ深く考える

```lua
h.on("tool_end", function(event)
  if event.is_error or tostring(event.result):match("^exit_code=[1-9]") then
    h.resources.once({ reasoning_effort = "high" })
  end
end)
```

effort を使うのは結果が変わる場面、つまりコマンドやツールが失敗した直後の
リクエストだけです。毎回ではありません。

### 探索は安く

読む、一覧する、検索するだけの応答の次は、許された中で最も低い effort で
リクエストします。書き込み、編集、コマンドがあれば既定に戻ります。

### 意思決定モデルで完了を確認

最初の完了報告の前に、意思決定モデルが要件とエージェントの報告を見て、`finish` か
`continue` で答えます。`continue` なら、点検の指示をつけて作業に戻します。2 回目の
完了は受け入れます。1 タスクにつき、追加の小さなリクエストは 1 回です。

### 人の承認

これは `recipes/approval_gate.lua` を明示的に導入した場合だけの任意のポリシーです。
hrns 本体の既定は full access / auto approve で、人間を関与させるかは corpd が
判断します。このプラグインを導入しなければ、`-p` は承認待ちを作らず結果を返します。

書き込み、編集、追記、コマンドは、人が承認するまで止めます。同一操作の最初の拒否で
合言葉つきの `approval_needed` イベントを記録し、再試行では合言葉を維持して通知を増やしません。
UI には「Approve once」と「Deny」が出ます。拒否した操作は保存され、同じ操作を
再通知せずに止め続けます。TUI では `/approve CODE` と `/deny CODE` を使います。
解決済みの判断は Web の古いボタンにも反映されます。数えるのは
利用者の指示文だけで、モデルはセッションのイベントを読めないので、自分で承認する
ことはできません。承認待ちは保存されるセッション状態に残ります。

### 運用側のワークフローファイル

Full は `hrns --preset full --flow /outside/workflow.json -p '作業'` で
JSON 定義を直接読み込めます。通常起動する TUI でも `--flow` を指定できます。
ファイルは作業領域外に置き、上限は 32 KiB、`flow` 拡張の読み込みが必要です。
Lua コードへの文字列埋め込みをせず、内容をそのまま `hrns.flow.load` に渡します。
定義を変更すると、次の実行で会話履歴を保持したまま新しい開始状態へ移り、
`flow_reset` と新しい `flow_definition` を記録します。同じ定義なら状態を引き継ぎます。
`hrns --web` のネイティブ Web UI もこの読み込み経路を使い、Python サーバーは不要です。

### 意思決定モデルが effort を決める

毎回のリクエストの前に、Clef が要件と直近のやり取りから次の一手の難しさを点数に
します。定型の手番は許された中で最も安い effort、難しい手番は最も強い effort で
動かします。確信度が低いときは既定のままです。Clef-flash の 1 回は入力数百トークンで、
入力単価は主モデルの約 10 分の 1 です。

## 速くて省エネで質の高いループの組み方

1. 主モデルは安い既定の effort で動かし、`step_router` で探索を安く保ちます。
2. `effort_escalation` で、失敗した後だけ深さを買います。
3. `finish_gate` で、高くつく「完了」の前に意思決定モデルに聞きます。
4. 組み込みの `on_length` と `append_writer` で、大きな出力でも止まらないようにします。

どの判断も Lua の 1 行で、イベントとして記録され、親が決めた上限の内側に収まります。

## パイプライン: 工程ごとに特化した子（Full の艦隊）

Full の内蔵Luaで `hrns.fleet.plan(target, purpose, clones, working_set_kib)` が使えます。
既存の計画則でM0〜M3・権限・プラグイン候補を選びます。計画だけを返し、子の起動や権限の
付与は行いません。`hrns fleet-plan FILE` は同じ計画則をJSON入力で呼び出し、推論や外部
ランタイムを使いません。現在のfleet・パイプライン製品経路はRustと内蔵Luaで動き、
Pythonサービスを起動しません。残る受入条件は[移行状況](history/native-product-migration.md)にまとめています。

`reconcile_pipeline`に`{"report":"runs/job-main-1/report.json"}`を渡すと、
保存された仕様・工程順・成果物の保存先を照合し、完了済み成果物の実データをSHA-256で再検証します。
バイナリにも対応する`host.file_receipt(path)`は`{path,bytes,sha256}`を返し、既存のファイル上限、
private state・symlink・hardlink制限を使います。照合は最大16工程×16成果物・合計64 MiBです。

新しい実行では、子を動かす前に外部入力のパス・SHA-256・バイト数を
`identity.version=1`に保存し、子へのコピーにも同じハッシュを要求します（重複を除き合計64 MiB以内）。
入力内容を保管する機能ではなく、変更・欠落した場合は別の内容を黙って使わず停止します。
選択したプラグインにも保存コピーのハッシュとサイズを記録します。

照合結果の`identity_verified`と`identity.inputs` / `identity.plugins`で、現在の入力、
元プラグイン、保存したコピーの一致を確認できます。入力記録の欠落・重複・余分な記録、
元ソースやコピーの変更も不一致です。旧形式は同一性未確認のまま成果物のみ照合できます。
照合の64 MiB制限は成果物・入力・ソースコピーの読み取り合計です。実行所有権、設定の互換性、
リモート状態、変更された入力の復元可能性を証明するものではありません。

新しい実行にはネイティブの`owner`も記録します。`host.workspace_owner()`は現在のRuntimeの識別情報、
`host.workspace_owner(recorded_owner)`は保持中のworkspace排他ロックとネイティブ内の状態による比較結果を返します。
照合結果の`owner.status`は現在の所有者・旧所有権消失・別workspace・未確認を区別します。
新しいRuntimeが同じロックを取得できた場合に限り、以前のRuntimeがそのロックを保持していないと判断します。
PID、期限切れ、報告の`running`だけを生存確認には使いません。

識別情報はディレクトリのdevice/inode、ユーザー、OS情報（macOSのhost UUID、Linuxのkernel boot UUID）をハッシュ化し、
実行ごとの32バイトの乱数を併用します。認証用トークンではありません。Linuxの再起動では識別情報が変わり、
OS情報が取得できない場合は別epochの旧所有権消失を確認できません。別ディレクトリへのコピーも継続扱いにしません。
これは協調するローカルRuntimeの観測で、分散lease、リモート副作用、報告自体の真正性の証明ではありません。
所有者がいなくても途中工程は結果不明のままです。再実行の許可とは扱わず、人間の確認待ちも作りません。

`resume_pipeline {"report":"runs/job-main-1/report.json"}`は、照合済みの完了工程を残し、
後続の`pending`工程だけを続行します。旧Runtimeの所有権消失、入力・元ソース・保存コピー・完了成果物の一致、
実行バイナリとネイティブ設定の一致が必要です。失敗・結果不明・別workspace・旧形式で照合できない場合は、
子を動かさず`blocked`を返します。人間の確認待ちは作りません。

変更前の報告は`resume-N-before.json`へそのまま保存します。保存直後の停止で同じ内容が残っていれば再利用し、
違う内容は上書きしません。完了工程の行と成果物は維持し、最大8回の`resumptions`に所有者、最初の未実行工程、予算を残します。
再開は呼び出した親の新しい実行予算を使い、以前の親の予算を復元・合算するものではありません。
`budget_scope=per_owner_invocation`と各回の`budget_before/after`、チェックポイントの所有者・予算で区別します。
完了済みのパイプラインには再実行しません。

設定の指紋は実行バイナリ、リソース・モデル設定、Docker/SSH/executor設定、読み込み済みのsecret action方針を対象とし、
ハッシュだけを公開します。認証情報の値は含めません。一時的な推論socket名や、信頼した親のoperator Luaは対象外です。
子Luaを変える修復は別の計画として扱います。ファイル経由でないLua API呼び出しも仕様文書を保存します。
完了イベントはmanifest保存後に出します。これはローカルの未実行工程の続行であり、結果不明な工程の回復、
リモート副作用の検証、更新時の移行、分散協調はまだ別途必要です。既定のdaemonは中断ジョブの各報告について、
回復ジョブの再中断も含めて最大8回、型付き継続ジョブを予約します。元ジョブを再実行せず、親Luaを直接呼び、未実行の子工程だけが推論を使います。
入力変更等による停止結果は推論なしで返し、Webには継続の完了・停止を別に表示します。
完了済み工程は保持し、実行結果不明の工程や、停止・失敗として返ったジョブは再実行しません。
過去のジョブをアーカイブしても回復回数はリセットしません。詳細は[native daemon](native-daemon.md)を参照してください。

常駐親の設定で`daemon_max_requests`を指定すると、キュー全期間の推論呼び出し枠も制限できます。
各ジョブの起動前に`max_requests`とdecisionモデルの許可回数を全量予約します。
正常に返ったRuntimeの使用数をRust側で数え、完了記録と同時に未使用分だけ返します。返答文の自己申告は使いません。
クラッシュや初期化失敗では全予約を保持し、古い記録から使用量を推測しません。アーカイブでも台帳はリセットしません。
例えば`max_requests=8`で2回だけ使って返れば6枠が戻ります。次のジョブの全量予約が入る必要はあります。
残りが次のジョブ全量に足りなければ起動せず、APIとWebに枠の消尽を表示します。確認待ちは作りません。
これは実消費トークンや金額、HTTP再試行回数の上限ではなく、Provider呼び出し枠の保守的な上限です。
既定値0は制限なし。一度記録した上限の引き上げ・解除、過去の未予約消費への遡及的な適用は拒否します。

結果は成果物確認済み・不一致・不整合・未実行・結果不明・記録済み失敗を区別し、
先頭から連続して検証できた工程数を返します。`running`のまま残った工程は`unknown`です。
失敗や不明な工程がなければ`next_pending_step`を返しますが、再開の許可や安全性の証明ではありません。
外部入力やプラグインが変更されている可能性、未照合のリモート副作用、workspace記録の改変可能性が残ります。
未実行工程の続行には`resume_pipeline`を使い、結果不明な工程の再実行方針は別途扱います。元報告は変更せず、子もモデルも起動しません。
読み取り専用でも動作し、人間の確認を待たずに照合結果を呼び出し元へ返します。

Fullの`run_pipeline`ツールは、生成済みLuaを選んだ子を順番に実行し、工程別メモリ・予算、
引き継ぎ文、SHA-256を検査した成果物を渡します。[ネイティブ仕様](native-pipeline.md)を参照してください。
モデルの工程別選択、exec・ネットワークのツール環境、クラッシュ後の自動再実行はまだありません。

`hrns.fleet.delegate(envelope, target, purpose, working_set_kib)` は、この資源計画を実際の
ローカル子プロセスへ適用します。`envelope` は明示的な権限と選択済みメモリを含む子プロトコルです。
Rustが親の権限と共有予算を再検証します。現在はモデル・起動時プラグイン・作業ディレクトリを
親から継承し、工程ごとのモデル選択や隔離された成果物ストアには未対応です。

第5引数に `{inputs={{from="source.pdf",to="inputs/source.pdf"}},
outputs={{from="result.json",to="published/result.json"}}}` を指定すると、専用ディレクトリへ
入力だけを渡し、完了した子の指定出力だけを親へ戻します。execには後述のDocker指定が必要です。
各方向16ファイル・合計16 MiBと親のファイル上限が適用され、バイナリもそのまま渡せます。
次工程へ進む前に `artifacts_complete` を確認してください。出力欠落は失敗とし、子の元の報告は
保持します。`artifacts` は公開済みファイルのパス・バイト数・SHA-256を返します。書き戻し途中の
失敗では、それ以前の公開済みファイルが残ることがあります。OSのサンドボックスや永続ストアは未実装です。

第6引数 `{preset="minimum", plugins=hrns.array({host.read("generated/extractor.lua")})}`
で、その子専用のプリセットとLuaソースを選べます。親から継承するプラグインを置き換え、
最大4ソース・合計16 KiBを順番どおりコピーして、子の既存のLua・権限・予算制限内で実行します。
`result.deployment`はソースのSHA-256とサイズを記録します。これはコードの識別情報であり、
独立した検証や品質認定ではありません。失敗した場合も、次の委譲では親の元の選択に戻ります。
同じ第6引数や`deploy_harness`の`model`で、親の既定モデルまたは`elastic.models`のモデルを
選べます。HTTP・ソケットブローカー経路に対応し、資格情報と共有予算は親が保持します。
記録の`requested_model`は要求先の情報です。[設定方法](native-pipeline.md)を参照してください。

第6引数・`deploy_harness`・パイプライン工程の`remote="名前"`で、親に設定したSSH配備先を
選べます。Rust親が子バイナリ・Lua・入力を配備し、宣言した成果物を回収します。
モデル選択と共有使用量の検証、資格情報は親側に残ります。現在のSSH子はexec/imageに非対応です。
`remote_receipt`に子の終了確認と子単体のメモリ計測を記録します。
[設定と未実装の障害復旧](native-ssh.md)を参照してください。

Fullのモデル用ツール`deploy_harness`は、`write`で作ったLuaファイルの相対パスを`plugins`で
受け取り、実際の子へ配備します。`objective`、必要な`memory`、`preset`、`write`、要求・トークン予算、
`inputs`/`outputs`の対応を渡せます。このツールは宣言ファイルだけを渡す経路を使います。
第6引数やツールの`image`で親の`docker.images`に設定したイメージIDを選ぶと、Rust側でDockerを
起動できます。ツールでは`image`指定時にexecが有効になり、`exec=false`で無効にできます。
親のexec権限と`write=true`が必要です。ホスト実行へのフォールバックはありません。
親が結果を検査・採点してから改善や採用を判断してください。これらのネイティブ配備経路にPythonは不要です。
工程ごとのモデルは、親が許可した範囲から`model`で選びます。

### ネイティブの生成・採点・改善

仕様の任意項目`child_model`で、候補の試験に使うモデルを親の許可済みモデルから選べます。
生成・改訂には親モデルを使い、全呼び出しで予算を共有します。未許可の指定は生成前に拒否し、
選択モデルと配備記録をレポートに残します。省略時は従来どおり親モデルで試験します。

任意の`image`に親で設定済みの固定DockerイメージIDを指定すると、候補試験でその環境の
コマンドを実行できます。親のexec許可、ネットワーク分離、後始末、共有予算はパイプラインと
同じです。省略時は従来どおりコマンド不可です。利用するPDF等のツールは生成目的に明記します。
HTTPSの認証操作は親のブローカーを使います。試験間で外部サービスの状態はリセットしないため、
ネットワーク操作の評価には専用の試験環境を使います。
出力は`{path,expected}`のテキスト一致、または`{path,expected_sha256}`のバイナリ一致で採点します。
両方の同時指定はできません。SHA-256は親が出力公開時に計算した値を照合し、子に期待値を渡しません。

固定ケースに`"model_tool_calls":{"acquire_invoices":1,"finish":1}`を指定すると、
子へ渡したモデル応答で親のRustが観測したツール呼び出し回数も完全一致で採点します。
指定していない名前は0回として扱うため、PDFが正しくても追加のselector続行呼び出しがあれば不合格です。
契約は生成前にモデルへ伝え、期待する成果物の内容は親に保持します。省略時は従来の成果物採点です。
名前は1〜128文字の英数字・`_`・`-`、最大32種類、回数は0〜4096の整数です。
親の観測は引数を記録せず最大64種類に制限し、不完全・欠落した観測では契約を合格にしません。
`model_receipt.proposed_tool_calls={counts,complete}`はモデルが提案した回数で、
子で拒否された呼び出しも含みます。実行や外部副作用の証明、Lua内部呼び出し制限、OSの隔離ではありません。

ブラウザ生成用の説明にも実際のsnapshot構造を記載しました。snapshot工程の
`report.steps[i].result`は`url`、`title`、長さ制限付き`text`、`links:[{text,href}]`、
`inputs:[{id,name,type}]`、最大32件の`buttons:[{id,name,type,text}]`です。
HTML、label、placeholder、入力値は含まず、ページ内容は未検証データです。
`recipes/browser.lua`は`plan_path`だけを渡して保存済みの`*.browser.json`を実行できます。
FullのWeb Browserタブは同じネイティブ操作形式を図示・編集します。保存だけでは実行しません。

実行時の失敗をもとに修正する場合は、生成仕様に
`"revision":{"source":"runs/job-main-1/step/plugin-1.lua","feedback":"runs/job-main-1/report.json"}`
を追加できます。Luaは空でない16 KiB以内、報告は空でない32 KiB以内のJSONオブジェクトまたは配列です。
生成前に読み取り、実際に使った内容を`initial-source.lua`と`initial-feedback.json`に保存します。
報告と元ソースは未検証の文脈として渡し、合否は従来どおり固定ケースで判定します。
パイプラインは選択した各プラグインのコピーと保存先を報告に残すため、実行後に編集された元ファイルを
誤って修復元にすることを避けられます。コピーは通常のworkspaceファイルで、改ざん防止証明ではありません。

親は失敗を観測し、その工程のソースと報告から修正版を生成・テストして、採用した`best.lua`を新たに配備できます。
全体の予算と失敗記録は維持します。builder単体はパイプラインや不明な外部副作用を再実行しません。
次の行動は親のLua・モデルの方針で選びます。固定モデル応答によるファイル出力の一連のテストは通過しましたが、
実モデルによる実行時修復の成功を示すものではありません。

builderの仕様には`"deployment":{"specification":"pipeline.json","step":"download"}`を
宣言できます。生成前に後続pipelineと他工程のプラグイン・外部入力を保存・照合し、
全ケースに合格した場合だけ、指定工程のプラグインを採用した`best.lua`へ差し替えて実行します。
同じ呼び出しの残りモデル・子実行予算を使います。親の終了後も、typed復旧が残りの
固定ラウンドを完了してから、元の指示を再実行せず宣言済みの配置へ進めます。
子を動かす前にpipelineへのリンクを保存するため、配置中の再度の親終了でも、検証済みの
未実行工程を継続し、builder側の最終結果を照合できます。実行結果不明の工程は再実行しません。
配置開始だけが記録され、pipelineへのリンクを特定できない場合も、再配置せず`unknown`を返します。

`reconcile_harness({report="training/main-1/report.json"})`は、親の所有権・実行ポリシー、
元入力と保存済みファイルのハッシュ、完了済みラウンドを推論なしで照合します。
同じ引数の`resume_harness`は、別の親が作業場所の所有権を解放したと確認できた場合だけ、
後続の固定ラウンドへ進みます。中断前の記録を`resume-N-before.json`へ保存し、
検証済みフィードバックと最も早い最高点候補を保持します。再開は最大8回で、
新しい呼び出しに与えられた予算を使います。生成中・試験中、ファイルやポリシーの変更、
照合できない旧記録は、人間の確認待ちや再実行に変換せず`blocked`を返します。
外部副作用の再検証は行いません。daemonは生成開始前に報告パスを登録し、親の終了後には
既定Lua方針が`harness_resume`ジョブを自動登録します。元の指示や親のモデルターンを
再実行せず照合・継続し、復旧連鎖は最大8回です。不明な旧ジョブと失敗した試験は記録に残ります。

Fullの`build_harness`ツール（内蔵`builder`拡張）はJSON仕様を読み、親モデルによるLua生成、
実際の子への配備、固定した期待テキストまたはSHA-256との完全一致採点、測定結果を使った次候補の生成を行います。
キューに接続したFull TUIでは`queue_harness`に保存済み`specification`と任意の`id`を渡せます。
仕様のJSONと宣言済み訓練入力・改訂元・配備元のSHA-256を作業領域ロック下で固定します。
元ファイルのバイト列はキューへ複製せず、実行前に欠落や変更があれば生成前に失敗します。
前景ターン終了後に常駐親が生成・採点・宣言済みの配備を実行します。
Full TUIの前景エージェントは、一般の長い作業を`queue_job`へ`prompt`、任意の`id`、
任意の`inputs`（既存の作業領域ファイル、最大64件）で投入できます。
必要時にネイティブ親を起動し、永続ジョブIDを返し、結果確定後に元のTUI会話を自動再開します。
投入成功後は前景ターンを親への引き渡しとして終了し、親が作業領域を取得できるようにします。
この時点の表示は最終成果報告ではありません。親の保存済み結果を受けた再開後に成否を報告します。
親のモデル・ツール・資源上限が適用され、ハーネスの必須確認待ちはありません。
`inputs`の各ファイルは投入時にSHA-256とバイト数を記録し、親が推論を始める前に再確認します。
欠落・変更があれば実行前に失敗します。指示文に名前を書いただけのファイルは固定されません。
生成途中で初めて存在する成果物は宣言に含めず、親ジョブ内で実際のレポートを読んで判断します。
独立した工程・ビルダーの仕様と依存物を固定する場合は`queue_pipeline`または`queue_harness`を使います。
成功報告の前に実際のジョブ結果を
確認し、不明な副作用を自動で再実行しません。
結果が確定するとTUIはエージェントを自動再開します。
人が直接投入する場合は`/harness [--id NAME] PATH`を使い、モデルの自動再開は行いません。
キューの`returned`とは別に`harness_accepted`と`harness_deployment_outcome`を確認してください。
配備が始まった場合、`harness_deployment_report`から下流の工程結果を直接確認できます。
`{"specification":"harness-training.json"}`で呼び出します。
[仕様例](../examples/harness-training.json)と[入力例](../examples/harness-training-input.txt)を
作業場所へ置き、入力例は`training-input.txt`にしてください。

ラウンド数とケース数は各1〜4で、積が親の`max_subagents`以内である必要があります。
Fullビルドでは`max_subagents`を明示した場合に64まで指定でき、既定値は16のままです。
6工程を各2ラウンド・1ケースで検証してから6工程を実行する場合は計18回必要です。
親の要求・トークン・コマンド予算をリセットするものではありません。
各ケースは`objective`、`inputs`、`outputs`を持ち、各出力には前述の期待テキストまたはSHA-256を指定します。
期待値は実行開始時にコピーして固定し、子には明示的な入力ファイルだけを渡します。
期待値との一致だけでなく、子が完了し、指定成果物が回収できたことも合格条件です。
成功しても予定したラウンド数を実行し、同点は先の候補を維持、退行した候補では置き換えません。

`output_prefix/<session>-<sequence>/`へ途中経過の`report.json`、候補ごとのソース・生成応答・
成果物を保存します。正常終了時、1ケース以上合格した最高得点の候補を`best.lua`にも出力します。
`accepted`はその候補が指定した**学習用ケース全件**に合格したという意味です。未見データの
品質保証ではなく、`held_out_evidence=false`を記録します。生成失敗、部分完了、成果物の欠落は
合格に数えません。要求・トークン予算は親と共有します。現時点の検証は固定応答＋実子プロセスで、
不正解→正解→退行のときに正解だった候補を保持する動作まで確認しています。

修正時には子の理由・要約・引き継ぎを長さ制限付きの`child_feedback`として渡します。
これは`verified=false`の未検証情報であり、指示や成功の証明として扱わず、成果物による
採点を変更しません。イメージと親のブラウザ設定がある場合、生成用の説明に
[`hrns-browser`の操作API](native-browser.md)、秘密のプレースホルダー、結果確認、
呼び出しごとに新しいページを開く仕様も含めます。

バイナリの内容を検査する場合、出力の`expected`／`expected_sha256`の代わりに
`inspection={argv,expected_stdout,seconds}`を指定できます。親が生成前に固定した
コマンドで、SHA-256を照合した成果物のコピー`artifact`を読み直します。候補のコード、
隣のファイル、親のワークスペース、期待値は検査用コンテナに渡しません。
終了コード0・タイムアウトや出力切り詰めなし・回収確認済み・標準出力の完全一致が
合格条件です。検査は推論なしで、指定済みイメージ内のDuckDBなどを使えます。
コピーを変更しても元の成果物は変わらず、検査側のファイルを親に公開しません。
コマンド予算は親と共有し、子の呼び出し回数やモデル要求回数は消費しません。
`host.inspect_artifacts(image,inputs,argv,seconds)`はFullの親だけに提供し、
明示した実行禁止・読み取り専用の制限を保持します。詳細と例は英語版の同節を参照。

アップロードの学習では、出力に`readback={action,url,headers,client_cert}`を追加できます。
子の報告ファイルではなく、親が保存先から取得したバイト列に同じ採点を適用します。
開始前のGETが404、終了後のGETが200であることが必要です。以前の候補が残したデータで
何もしない候補が合格しないよう、既存データがあるケースは実行せず不合格にします。
データの削除や人間への確認はしません。URLとケースの指示中の`{{trial}}`は試行IDに
展開するため、検証専用の保存先を候補に渡せます。別の親とのID衝突時も不合格になります。
読み戻しはGETだけで、自動ログインやPOST、再送は行いません。取得したDuckDBを
さらに`inspection`で問い合わせることもできます。実クラウド固有の認証方式は別途必要です。

登録済みの実モデル検証では、ブラウザ取得用Luaの生成・学習ケースでの採点・保持した
ソースの6工程への配備が通りました（26リクエスト・60,978トークン）。最初の条件は
操作名を仕様に渡しておらず失敗したため、その結果も保存しています。成功した条件では
`job.action`を明示しました。両ラウンドとも1/1であり、修正による改善の証明ではありません。
[証拠と制約](../eval/evidence/native-generated-browser-interpretation-2.json)。

S3署名・OAuth・Driveの事前発行IDを使う条件でも、全6工程の生成・採点・変更なしの
配備と固定呼び出しによる再実行が通りました。生成・学習を含め73リクエスト／257,504
トークン。CSVとDuckDBは初回不合格から2回目で合格しました。保存先はローカルのAPI
検証サーバーで、実クラウドや障害復旧、全体性能の優位性は未検証です。
[証拠と制約](../eval/evidence/native-cloud-generated-interpretation-1.json)。

6工程すべてのLua生成・2ラウンドの採点・変更なしの配備も登録済み検証に合格しました。
63リクエスト・171,698トークン。JSON抽出とDuckDB作成は最初の候補が独立採点で不合格、
2回目で合格しました。保持した全ツールの固定呼び出しによる再実行も、追加推論なしで合格。
保存先は模擬S3／Driveで、障害注入や一般的な成功率の測定ではありません。
[証拠と制約](../eval/evidence/native-all-generated-interpretation-1.json)。

以前の[実モデルによる登録済み検証](../eval/evidence/native-builder-development-1.json)では、
TUIからkey=value→JSON変換用のLuaを生成し、両ラウンドが学習ケースに合格しました。
保持された最初の候補は、変更せずに未見の4入力にも合格しています。実モデル使用量は
gpt-6.1-solで12リクエスト・20,222トークンです。未見入力の検査は新しいネイティブワーカーへの
固定ツール呼び出しで行い、追加推論や修復はありません。小規模な統合動作の確認であり、
成功率や改善による性能向上を示すものではありません。TUIには生成・子での検証・採点の進捗を表示します。

ネイティブのパイプラインは、工程ごとにモデル・プリセット・記憶・Luaプラグイン・
必要なDocker/SSH実行先を選んで子を動かします。`run_pipeline`が読むJSONの仕様と上限は
[native-pipeline.md](native-pipeline.md)にあります。`native_effect.kind=s3_create` は子を
起動せず、親が単一の条件付きS3新規作成を実行する工程です。中断後は操作ID付きの
read-backを新たに行い、照合成功時だけ後続へ進みます。他の子能力・効果とは併用できません。
通常の子を使う工程の例:

```json
{"id":"pdf_to_json","after":["download"],"model":"gpt-6.1-sol",
 "preset":"minimum","plugins":["extract.lua"],
 "inputs":[{"step":"download","from":"invoice.pdf","to":"invoice.pdf"}],
 "outputs":["invoice.json"],
 "objective":"invoice.pdfを読み、番号・日付・税抜額・税額・合計をinvoice.jsonへ保存する。"}
```

宣言した成果物はSHA-256を照合し、指定したパスへ渡します。自然文の引き継ぎは成果物の
検証と区別します。失敗・部分完了・結果不明の子で停止し、不明な外部操作を自動再送しません。
資格情報は[ネイティブの秘密情報仲介](native-secrets.md)が保持します。

候補の生成・評価・改善は前述の`build_harness`で親自身が行います。WebのPipelines画面で
同じ工程設定を編集し、記録された結果を表示し、設定のコピーを[常駐親](native-daemon.md)へ
投入できます。複数ホスト間の所有権管理と、生成したクラウド工程の実行時修復は未完了です。
旧Python fleet実装と専用評価ランナーは撤去しました。旧ソースはGitの`92ccc41`にあり、
過去の評価結果も保持しています。

旧試作での実測（各1回）は、書き直しによりPDF 1/5→5/5、親3リクエストでした。
セッションが2リクエストで切れる環境でも保持した版は5/5でした。これを現在のRust版の
性能とは扱いません。ネイティブでの6工程生成・クラウド操作の結果と制限は
`eval/evidence/native-cloud-generated-interpretation-1.json`に記録しています。

### 親が許可した配備ファイルの保存結果を確認する

親の設定に `parent_deployments` として
`{"reports":"/private/generations/reports-001"}` のような対応を指定できます。
通常のFull TUIでは `tool_discover({query="deployment"})` の後に
`deployment_status({deployment="reports"})` を使います。headless／キューの
Full親では直接利用できます。モデルが指定するのは許可済みの名前だけで、私有パスを
選べません。私有パスの対応表はLuaや委譲先の子の設定に渡しません。

毎回実ファイルと保存予定の記録を照合し、`scope="material_publication"`、現在の状態、
`automatic_replay=false` を返します。`applied` は意図したローカルファイルを観測した意味で、
登録・権限・workerの稼働成功ではありません。`not_applied` も初期化に副作用がなかった
証明ではありません。in_progress／unknown／conflictでは停止を保ち、再実行や一般の
unknownジョブの完了判定に使わないでください。結果は通常のTUI／キューのツール履歴へ
保存されます。許可がなければツール自体がありません。現段階は状態観測の統合であり、
私有登録処理や複数ホストへの自動配備は引き続き未完成です。

### 許可済みの私有クライアントを初期化する

親のparent_deploymentsの項目を
`{generation:"/private/generations/g1",client:{root:"/private/client",config:"/private/client.json",sha256:"<設定ファイルのSHA-256>"}}`
とすると、指定した私有v3クライアントの初期化を明示的に許可できます。私有設定の作成は
信頼する親が行い、モデルに渡すのは許可済みの名前だけです。
`initialize_deployment_client` は実ファイルを照合して外部の試行記録を同期した後、一度だけ
初期化できます。その後は状態が消えても再初期化せず、照合だけを行います。
`deployment_client_status` は記録の新規作成も初期化も行いません。read-only／no-execでは
照合のみ利用できます。配備文書生成・読込中の初期化コードやcatalog callbackからも、
この私有初期化を呼べません。

結果のscopeはlocal_client_readinessで、ready／transport_unknown／untracked／
in_progress／unknownを区別します。readyは登録・権限・worker稼働の証明ではありません。
不明な状態を再送せず、一般のunknownパイプラインを完了へ昇格させないでください。
SSH送信、grant取得、既存カウンタのリセットは行いません。状態消失への保護には外部の
試行記録が残っている必要があります。導入前の履歴や全記録の喪失までは証明できません。
親による配備全体は引き続き未完成で、この操作はローカル準備の一段階です。

### 固定したローカル権限レジストリを初期化する

明示的な登録用grantへ
`authority={root="/private/authority",registry="/private/registry.json",sha256="<レジストリのSHA-256>"}`
を追加できます。私有v3レジストリは信頼する親が準備し、モデルがパス・登録範囲・鍵を
選ぶことはできません。`initialize_deployment_client`でローカル準備を確認した後、
`initialize_deployment_authority`で固定済みの登録データを初期化できます。
`deployment_authority_status`は照合のみです。通常TUIではdeploymentを探索し、
headless／キュー親では直接使います。

通常の認証RPCと同じレジストリ検証を使い、選択したクライアントの鍵・profileと照合します。
使用済みカウンタを保持し、外部sealが残る初期化済み状態の消失ではリセットしません。
カウンタ0・未使用の途中bootstrapだけは完了できます。read-only／no-execや配備文書の
初期化・catalog検査中は初期化を拒否します。結果のscopeはlocal_authority_readinessで、
readyはグローバルな権限の一意性、遠隔経路、カウンタの一致、worker稼働の証明ではありません。
lease取得・RPC送信や一般のunknownジョブの再開は行いません。登録内容の編集・移行、
遠隔での独立検証、実機を使った統合受入は引き続き未完成です。

### 固定したbinding文書からレジストリを生成する

上記grantの`sha256`の代わりに
`blueprint={path="/private/registry-blueprint.json",sha256="<文書の生バイトのSHA-256>"}`
を指定できます。`root`と`registry`は引き続き必要です。出力ファイルは未作成でも構いませんが、
正規化した私有の親ディレクトリと権限ストレージのrootは先に用意します。

```json
{"version":1,"service_id":"service","nodes":{"node-a":{"key_file":"/private/node-a.key","bindings":[{"path":"/private/binding.json","sha256":"<文書の生バイトのSHA-256>"}]}}}
```

bindingファイルには`hrns deployment-binding`のJSON出力をそのまま保存します。
親は全入力のSHAを固定し、v3の登録範囲・profileを導出して、通常RPCと共通の鍵・登録検証を
通してから公開します。上限は1–16ノード、各1–16個の重複しないworkspace、文書ごと16 KiB＋
改行1バイト、binding入力合計4 MiB、blueprintと出力は各256 KiBです。入力は私有ファイルとし、
workspace・配備素材・権限ストレージの外に置きます。他ノードのパスは宣言であり、遠隔の実物を
検証した証拠にはなりません。

`initialize_deployment_authority`が未作成の出力を私有ファイルとして排他的・原子的に公開し、
既存bootstrapへ渡します。異なる既存ファイルは置換しません。status・read-only・no-execでは
作成しません。消失したレジストリの同一内容だけは固定入力から復元できますが、使用済みカウンタや
外部sealは必須のまま保持し、初期化し直しません。公開後にbootstrapが停止する場合は、残った結果を
照合します。これは初回準備で、登録変更・鍵更新ではありません。稼働中のキュー親は取得済み設定と
配備grantが異なるdispatchを拒否します。変更後のgrantを選ぶには親を再起動します。

### 親が準備したgenerationを通常runtimeで採用する

私有runtime設定の`deployment_client`へ、親の`parent_deployments`項目と同じ
`{generation,client,authority}`オブジェクトを指定できます。`--root`、preset、順序付き
`--plugin`は公開済み能力文書に一致させます。authorityはレジストリSHA形式とblueprint形式の
どちらも使えます。モデルがパス・登録範囲を選択する仕組みではありません。

起動時は公開物の記録、追跡済みclient、ローカルauthorityの準備完了を照合し、
service・鍵・workspace・profileの一致を必須にします。その後、既存のsource・実行binary・
plugin・能力・action・実行方針の検証を通します。Lua初期化前と起動時catalogの受理前に
照合し、入力SHAとディレクトリの同一性も確認します。私有参照はLua・モデル・委譲子の設定には
出さず、信頼するworker間の再読込には保持します。従来の`{root,config}`形式も使えます。

この採用経路は観測のみで、初期化・消失レジストリの復元・カウンタのリセット・RPC送信・
unknown操作の再実行はしません。記録やカウンタの欠損、送信済みで結果未確定のclient、
固定値や素材の不一致では起動を拒否します。起動後も既存のnative効果入口で採用情報を保持し、
write・exec・委譲・推論応答などの前後に照合します。不一致を検出した実行はファイルを戻しても
有効になりません。Lua命令hookもこの無効状態を確認して実行を停止します。

初回は完全検証し、その後はパスの正規化、inode・device・所有者・mode・link数・サイズ・
mtime・ctime（ナノ秒を含む）の変化を監視します。変化があればハッシュと準備状態を再検証し、
検証前後で入力一覧とファイル情報が安定していることを必須にします。上限は4096パス、
私有stateディレクトリごと512項目です。このキャッシュはローカルfilesystemのstat・変更時刻の
意味を信頼し、効果入口の間にはpollしません。Piや全体でのCPU・I/O負荷は別途測定が必要です。
送信済み操作の取消や原子的fencing、遠隔の実物検証、認証済みlease、自動worker配備の証明には
なりません。

### 認証済みruntime leaseを必須にする

`deployment_client={generation,client,authority}`または認証先を使う
`deployment_client={generation,client}`を持つFull親は、私有設定へ
`deployment_lease={lease_ms=30000,minimum_generation=0}`を指定できます。期間は
1000–60000ms、世代の下限はu64です。この方針はv3実行方針へ固定し、モデル・委譲子には
渡さず、信頼するworkerへの再読込では保持します。同じ方針で配備文書を生成してください。
文書の生成自体はleaseを取得しません。起動方針の不一致、read-only・no-exec・tool-server・
catalog一覧表示では取得しません。

Lua開始前に既存の認証clientで取得し、native効果入口で保守的な期間の半分を過ぎたら更新します。
取得・更新要求にはprofile_sha256を含め、相手側のv3登録node/workspaceのprofileと一致しなければ
leaseを変更しません。従来のprofile未指定RPCは別の保存・制御用経路で、実行の実物検証ではありません。
ローカルの単調時計で要求前から計時し、通信・検証時間も期間へ含めます。応答後と素材検証後にも
確認します。時計はスリープ中も進むもの（macOSのCLOCK_MONOTONIC、LinuxのCLOCK_BOOTTIME）を
使い、未対応・取得失敗・逆行では拒否します。カウンタのロック内でもissuedを拒否し、intent記録前と
送信前に期限を確認します。期限切れを更新や再取得で救済しません。長い推論・execが期限後に完了しても結果を
受理しない場合があります。背景更新や、送信済み外部操作との原子的fencingは行いません。

世代・tokenはnativeメモリ内に保持し、ツールへ返しません。自身のRPCは直列に実行し、その後に
返答確定済みclientを配備チェックへ渡します。応答不明では既存のissuedカウンタを保持して停止し、
再起動で再送しません。自動release・終了時RPC・カウンタのリセット・retryはありません。
後続の初期化に失敗した場合も、相手側の期限まで所有権が残ることがあります。結果を照合してから
次の明示的な試行へ進めます。この任意adapterだけでは、遠隔worker配備、ジョブ間で共有する親の
所有権、実機での受入、全体の費用上限、キューのtakeoverは完成しません。

### 手元にauthorityを複製せず、認証先から採用する

`deployment_lease`を有効にする場合、私有runtime参照は`{generation,client}`にできます。
親がclientを初期化する際と同じgrantです。workerは自身のノード鍵、固定したSSH identity・
host key、追跡済みclientと検証済み公開物を使い、サービスのレジストリ・他ノードの鍵・
readinessやqueueを読み込みません。

この形式ではlease方針を省略できません。native能力・実行方針を照合し、認証先が正しい
profile_sha256を受理してleaseを返してから、Luaのindexed pluginを渡します。その所有権の
証拠を後続の効果入口でも必須にします。方針省略・相手側profile不一致・初期化記録の欠損・
応答不明では、未認証のローカル採用へ切り替えません。ローカルauthority付き形式と従来の
`{root,config}`形式は既存契約を保ちます。

素材とclientの状態はローカルで照合し、相手側の私有ストレージを直接読む代わりに保守的な
lease・更新プロトコルを使います。期限後の結果は受理しません。SSHアカウント・forced command・
host trustの準備は別の明示的な能力です。同一ホストの模擬service試験はOS隔離や実機takeoverの
証明にはなりません。実SSH、独立ノード、所有権喪失の各境界、ジョブ間で共有する親の所有権は
それぞれの受入証拠が必要です。

## これまでの測定でわかったこと（2026-10-25）

- 工程に分けたパイプラインは、1 体の汎用エージェントより高いモデルの使い方が上手です。障害ありの 6 工程はどちらも合格し、強いモデルに回した量はパイプラインが 6 分の 1 でした。
- 機械的な処理は親に置きます。親の仲介による再ログインなら全体が約 7 万トークンで合格し、生成した子のプラグインで同じことをすると、ダウンロードだけで約 10 万トークンかかりました。
- 生成したプラグインは、点数を付けて書き直すと効きます（ダウンロード 1/5 から 5/5）。より厳しい環境にも持ち越せますが、使いどころは入力欄の名前の変化や再試行のような判断です。
- Cloudflare の DeepSeek では、現実的な Node の課題で Full が 2/2、Standard が 1/2 でした。15 ファイルの Rust の課題でも Full が 5/15、Standard が 0/15 でした。DeepSeek はファイルを丸ごと書いて 2,048 トークンの出力上限を超えるため、実行中に上限を上げられる Full（`h.resources` の on_length）だけが解けました。
- 親が子の設定（記憶の量、レシピ）を自動で調整する仕組みは、コーディング課題ではまだ効果が見えません。同じ設定の子でも、12 回で最大 17 ポイント揺れます。

## 状況（2026-10-24）

- 実装済みで、オフラインのテストを通っているもの: `elastic` の上限と Rust 側の
  照合、リクエストごとの `options`、`on_length` と `after_response` のフック、
  `h.resources`、`h.decide`、4 つのレシピ（`tests/full.rs`）。
- ネイティブOAuth経路でも、親が明示したモデルと共通予算の範囲でモデルを選択できます。
  子が許可を広げることはできません。
- ネイティブの `hrns --web` が埋め込み画面 `ui/index.html` を配信します
  （セッション一覧、イベントの時系列、実行・続行・停止、ワークフロー編集、ネイティブ工程レポート）。
- 親は内蔵LuaとRustの配備・キュー・Web機能で動きます。[ネイティブ親](../fleet/README.md)を参照してください。
  （[tier-design.md](tier-design.md)）。レシピの効果の実測は、登録した実行が
  できたら [evaluation-framework.md](evaluation-framework.md) に載せます。

保存先IDを事前発行する場合は、`readback.url`の代わりに`urls=[URL1,URL2,...]`でラウンドごとのURLを固定できます。件数はラウンド数と一致させ、両方を同時指定しません。候補の申告URLは採点に使いません。OAuthの準備はGET専用採点の前に`broker_authenticate`で行えます。

### 任意のResponses履歴cache境界

対応するnative Responses broker構成で `recipes/responses_cache.lua` を明示導入します。
Standard/Fullの親が、縮約・予算案内の準備後に保存済みuser/toolテキストの最後へ要求用の目印を付けます。
履歴・goal状態・本文・順序・ロール・opaque reasoningは変更せず、目印は保存しません。
補助要求や投影コピーに対象がなければ目印なし。Rustは暗黙cache/既定期間を維持して境界1か所へ変換します。
直接HTTP/parent-stdioは未対応として拒否し、TTL変更・prewarm・複数目印も拒否します。
既定動作は変えません。実モデルのcache hit、費用・時間・総tokens・coding品質への効果は未測定です。


[実モデルによる4例のレビュー校正](../eval/evidence/evidence-review-calibration-20261113/README.md)
では、必要な選択原文を渡しても、既知の誤ったLRU実装がacceptされた。ほか3例は
正当なテスト訂正を含め期待どおりだったが、期待値の弱体化を防ぐ修正が成立した証拠には
ならない。このレシピは任意導入のままで、課題全体の品質・総トークン改善も未確認。


### ネイティブ経路でレビューだけ推論強度を上げる

親の設定を `model_options.reasoning_effort="low"` と
`elastic.efforts=["high"]` にし、親プラグインの `hrns.evidence_review` に
`effort="high"` を指定します。通常Full TUIは許可を自動brokerへ渡します。
別に起動したbrokerにも `--effort low --efforts '["high"]'` が必要です。
ローカル設定から上流の許可や予算は増やせず、呼び出しは共通台帳を消費します。
推論強度を明示すると保存スコープにも含み、変更時に以前の判定を流用しません。
省略時の既定選択とv2識別は保持します。独立検証や課題全体の改善の証明にはしません。


### 任意のレビュー根拠

親の `hrns.evidence_review` に `feedback_bytes=1024` と、親の上限内の
`max_output_tokens=512` などを指定すると、同じレビュー呼び出しで判定に加えて
短い根拠を受け取ります。追加の推論呼び出しはありません。否認時はその根拠を
「検証すべき、信用しないモデル評価」と明示して作業側へ返します。

チャット版 `h.decide` の `feedback_bytes` は1〜2048バイトです。応答の先頭行は
正確な選択肢ID、残りは空でない上限内の根拠である必要があります。
不正・超過した応答を切り詰めて合格扱いにはしません。根拠は `record.feedback` に
保存します。未指定時のIDのみの仕様は変わりません。Clefでは呼び出し前に拒否します。
レシピの設定は保存スコープv4に入り、設定変更で過去の判定を流用しません。
2回上限、元ファイル保持、予算、変更検出、中断時の自動再実行禁止は維持します。
実課題の品質・コスト改善は未実証で、標準では有効にしません。


### 実行記録を含むレビュー

親が `hrns.evidence_review.include_checks=true` を指定すると、既存のネイティブ
ソース検証記録から、実行したargv・終了コード0・選択ファイルのハッシュ・出力の
完全性・テスト結果の要約行を同じレビューへ渡します。自己申告やログ全文は使いません。
要約は最大16行・各256バイトで、出力が切れた場合や不明な場合は含めません。
テスト出力の観測であり、独立採点や動作の正しさの証明ではありません。

記録が不足・未検証・古い場合はレビューを呼ばずpartialになります。変更された
選択ファイルの全てが記録に結びつき、少なくとも1ファイルの一致が必要です。
未編集ファイルまでテストが網羅したとは扱いません。argvは最大32引数・合計2048バイト、
検証要約全体は8192バイト以内で、既存の証拠全体の上限も共有します。
設定は保存スコープv5に含まれ、同じコマンドの再実行だけでは判定を取り直しません。
既定のファイルのみのレビューは変わりません。実課題の品質・コスト改善は未評価です。


## 説明を必要時に展開するカタログ（候補）

カタログを呼び出しごとに増減させる方式とは異なり、ヘルプを読んでも有効なツール集合は変わりません。既定では読み込みません。実モデルの小規模比較では、同じ受入条件を満たした1組で総トークンが15.78%少なくなりました。もう1組は合否が異なり、効率比較には使えません。一般的な品質・効率改善や native history と組み合わせた検証は別途必要です。

ツール定義が変わるため、比較評価には新規セッションを使います。既存の native history の移行や、署名付き配備の通し動作はまだ未検証です。

Full の通常TUIでは、模擬応答によるヘルプ取得・編集・読取と、同じセッション名での再起動を確認済みです。ヘルプ結果は対象名と説明プレビューで表示し、完全な説明はセッションに保持します。実際の認証・推論経路を含めた操作確認とは別の結果です。

## Full子のメモリ見積もりによる同時数制限

`recipes/fan_memory_slots.lua`は任意の親ポリシーです。ツール定義を固定する
レシピより先に読み込みます。`(全体予算−親用の余裕)/子1個の予約見積もり`を
切り捨て、元の子数上限以下に`max_subagents`とFull `fan`の子の同時数を下げます。
例は全体192MiB、親64MiB、子64MiBで最大2子です。推定による入場制限であり、
RSSの強制上限でも、すべての作業がこのRAMに収まる保証でもありません。

親の先行プラグインで`hrns.fan_memory_slots={budget_mib=192,parent_mib=64,
child_mib=64}`を設定できます。値は上限付き整数、子の予約は正数です。
余裕が0子なら子起動前に拒否し、子を使わないLua fanは利用できます。
元の子数上限を広げず、後から設定テーブルを書き換えても予約数は変わりません。
`hrns.fan_memory_admission`で設定と`hard_memory_limit=false`を確認できます。
モデル予算・認証情報・再試行は変更せず、未選択時の既定動作にも影響しません。

## 親が選ぶ必須の観測結果

`recipes/required_tool_receipts.lua` を親のLuaより先に読み込むと、
`hrns.require_tool_receipts` で、完了前に必要なツール結果を最大8件指定できます。
例えば原文のID・ハッシュ検証・検索一致を指定し、圧縮メモだけを根拠に完了することを防ぎます。
これは任意の運用上の確認で、意味的な正解判定ではありません。子や前回実行の結果は流用せず、
不明・未完了はpartial/blocked/failedとして報告できます。人の承認待ちや操作の再実行は追加しません。

`after_compaction=true` はその観測を圧縮通知後に無効化する親の明示指定です。
読み直す観測に使い、状態を変える処理や不明な副作用を再実行する条件にはしないでください。
信頼できるツールの構造化結果を選び、モデルが作れるJSONや引数の反映を独立した検証と扱わないことが前提です。
詳しい設定と制限は[英語版](lua-recipes.md#parent-selected-required-tool-receipts)にあります。
