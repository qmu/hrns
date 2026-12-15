# Lua API リファレンス

API バージョン 1 の通常のプラグインで使う関数を説明します。`hrns` はエージェントのツールやフックを登録する表、`host` は Rust が提供する操作の表です。最小のプラグインと試し方はガイドにあります。[Lua API ガイド](./lua-guide)

## 実行環境と読み込み順

組み込みの Lua は基本関数と `table`、`string`、`math`、`utf8`、`coroutine` を提供します。`io`、`os`、`require`、`load`、`loadfile`、`dofile` は使えません。メモリと命令数は `lua_memory_bytes`、`lua_instructions` に従います。通常のプラグイン同士は同じ VM を共有します。

組み込みの `core`、`model`、`tools` と、選んだ拡張を先に読み込みます。Minimum の既定では追加モジュールはありません。Standard / Full の通常の既定は `compaction` で、読み取り専用などの場合は `standard` も選ばれます。リソースレベルに応じた `boost` の後、指定された `--policy`、検証済みのロック済みプラグイン、明示した `--plugin` の各ファイルをこの順に読み込みます。複数の `--plugin` はコマンドラインで指定した順です。Full の `--flow` はプラグインの後で適用します。

## 登録とスキーマ

| API | 動作 |
| --- | --- |
| `hrns.api_version` | 現在の値は整数の 1 です。 |
| `hrns.config` | 起動時の設定です。Lua 側の値を変えてもホストの上限は広がりません。 |
| `hrns.tool(spec)` | 重複しない名前、説明、オブジェクトの引数スキーマ、関数 `run(args, ctx)` を登録します。戻り値の文字列または JSON 化できる値がモデルに返ります。 |
| `hrns.command(spec)` | `name`、`description`、`prompt` を登録します。Full の端末 UI から `/name` で使えます。 |
| `hrns.command_catalog()` | コマンドを名前順に返します。 |
| `hrns.schemas(allowed)` | 利用可能なモデル用スキーマを名前順に返します。`allowed` は名前をキーにした任意の許可集合です。 |
| `hrns.catalog()` | `catalog` フックを適用した一覧です。`--list-tools` の表示に使います。 |
| `hrns.object(properties, required)` | 追加キーを許すオブジェクトスキーマを作ります。必須キーの存在、宣言した値の型、列挙、数値範囲、文字列の最大バイト数、配列の要素と最大数を検査します。 |
| `hrns.array(t)` | JSON 配列として印を付けます。空配列には `hrns.array({})` を使います。 |
| `hrns.encode(v) / hrns.decode(text)` | 値と JSON テキストを相互変換します。 |

## フック

登録は `hrns.on(name, fn)` です。同じ名前では登録順に呼ばれます。

| API | 動作 |
| --- | --- |
| `before_tool(call, state)` | `call.name`、`arguments`、`session`、`depth` を参照できます。`true` または `nil` で続行し、`false` または理由の文字列（最大 4096 バイト）で拒否します。フックの例外も拒否になります。 |
| `before_request(request, state)` | モデル要求の準備時に呼ばれます。圧縮後に再度呼ばれる場合があります。副作用を繰り返さないようにします。 |
| `request_ready(request, state)` | 準備が終わった要求を送信前に観察できます。通常の core では通信のために複製したメッセージに対応するキャッシュの目印を付けられます。同一の通信再試行では再実行しません。 |
| `after_response(state, response)` | 応答を受け取った後に呼ばれます。 |
| `on_length(state, response)` | 出力上限で切れた応答を受けたとき、再試行を求めるには `true` を返します。 |
| `before_finish(state, text)` | 続けてほしい作業を文字列で返すと、履歴に加えて実行を続けます。延期は 1 回の実行で 2 回までです。 |
| `before_save(state)` | セッションの状態を保存する前に呼ばれます。 |

## イベント

`hrns.emit(state, event)` はイベントを記録し、同じ `event.type` の観察者を `fn(event, state)` として呼びます。`run_start`、`turn_start`、`assistant`、`tool_start`、`tool_end`、`done` を順に追うと実行を確認できます。`tool_end` の `call_id` で呼び出しと結果を対応づけ、`is_error` を確認します。コマンドの終了コードも結果で確認してください。

## ファイルとコマンド

| API | 動作 |
| --- | --- |
| `host.read(path)` | アクセス範囲内で、`file_bytes` に収まる UTF-8 ファイルを読みます。 |
| `host.read_page(path, offset, limit)` | 0 始まりのバイト位置で読みます。`content`、`next_byte_offset`、`file_bytes`、`eof` などを返します。上限は `min(65536, tool_output_bytes - 128)` です。 |
| `host.read_lines(path, first, last, allocation)` | 1 始まりの行番号で読みます。行番号付きの `content` と続きの `next_line` を返します。 |
| `host.search_file(path, query, limit, case_sensitive)` | 一つのファイルを文字列で検索します。`matches`、`truncated`、`bytes_read` を返します。 |
| `host.files(path)` | ディレクトリ内を再帰的に列挙し、`paths` と `truncated` を返します。 |
| `host.write(path, text, expected, options)` | テキストを書き込みます。Full では任意の `expected` に書き込み前の SHA-256 を指定できます。`{scope="workspace"}` で作業場所の内側に絞れます。 |
| `host.exec(argv, options)` | 引数の配列を実行します。秒数または `{timeout_secs=…, access=…}` を指定できます。親を超えるアクセスは拒否します。結果の `exit_code`、`stdout`、`stderr`、`timed_out`、`truncated` を確認します。 |
| `host.authority()` | 現在の `access`、`write`、`exec` などを返します。 |
| `host.environment()` | 外部実行環境があればその説明、ローカルなら `nil` を返します。 |
| `host.ask(request)` | `command`、`reason`、`allow_session` を渡します。回答は `once`、`session`、`deny`、または対話できない場合の `unavailable` です。 |

## 状態・予算・結果の大きさ

| API | 動作 |
| --- | --- |
| `host.load(key) / host.save(key, value)` | 作業場所の非公開ストアで JSON を読み書きします。セッションと衝突しないキーを選びます。 |
| `host.budget_status()` | `requests_remaining`、`token_threshold_remaining` などの予算情報を、モデルを呼ばずに取得します。 |
| `host.complete(request)` | `messages` と任意のツール、要求オプションでモデルを呼びます。応答またはプロバイダーのエラーを確認します。 |
| `host.check() / host.sleep(ms)` | キャンセルを確認します。一回の待機は最大 20 秒です。 |
| `hrns.preview(path, max_bytes)` | 先頭から最大 4096 バイトの UTF-8 プレビューを返します。読めないときは `{unavailable=true}` を返します。 |
| `hrns.utf8_prefix(text, limit) / hrns.truncate(text, limit)` | 前者は文字境界までの接頭辞をそのまま返します。後者は切り詰めを示す印を付けます。 |
| `hrns.fit(build, limit, low, high)` | `build(n)` の JSON サイズが単調に増える場合、上限に収まる最大の `n` と値を返します。最小値でも超えれば `nil` です。 |

## セッションの状態

`run(args, ctx)` の `ctx.state` とフックの `state` は同じセッションを表します。`id` がセッション名、`messages` がモデルとの履歴、`depth` が入れ子の深さです。プラグイン専用のフィールドを加えるときは名前の衝突を避け、JSON として保存できる値を使います。関数や循環参照は保存できません。

セッションをまたいで値を保持するには、`host.save` にセッション名や `memory` と異なるキーを渡します。キーは英数字・ハイフン・アンダースコアで 1〜80 文字、通常の値は JSON で 2 MiB までです。子タスクの一時ストアは子の終了時に消えます。

```lua
hrns.on("tool_end", function(event, state)
  if event.name == "word_count" and not event.is_error then
    state.word_count_calls = (state.word_count_calls or 0) + 1
  end
end)
```

## 版とモジュールに依存する関数

ホストの関数はビルドと起動条件、Lua の関数は選んだモジュールで決まります。使う前に関数が存在するかを確かめます。

| API | 動作 |
| --- | --- |
| `host.text_sha256(text) / host.file_receipt(path, allow_missing)` | Standard / Full で 512 KiB までのテキストをハッシュ化し、またはファイルの `{path,bytes,sha256}` を取得します。`allow_missing=true` でファイルがなければ `{path,missing=true}` です。 |
| `host.lua_syntax(path)` | Standard / Full で Lua ソースの構文を実行せずに検査します。正しければ `{path,bytes,sha256,syntax="valid"}` を返し、構文エラーなら失敗します。 |
| `host.create_new(path, text, options)` | Full でファイルを新規作成します。既存ファイルがあれば失敗します。 |
| `hrns.register_tool_router(spec)` | Standard / Full の親で `+tool_routing` を選び、`targets` に登録済みツールを 1〜128 個指定します。`tool_lookup` でスキーマを取得し、`tool_call` で一件実行できます。元の許可集合・フック・上限が適用されます。 |
| `hrns.resources` | Full の `resources` モジュールです。`ceilings()` で親が許した範囲を調べ、`set(options, reason)` で以後の要求を、`once(options)` で次の要求のモデル・出力上限・推論の強度を調整します。 |
| `hrns.decide(spec) / hrns.clef(state, questions, model)` | Full の `decide` モジュールです。`decide` は質問と 2〜16 個の選択肢を受け取り、選んだ ID と記録を返します。不正な回答なら `fallback` または `nil` を返します。`clef` には親が許可した判断モデルが必要です。 |
| `hrns.flow.define(def) / hrns.flow.load(def)` | Full の `flow` モジュールで開始状態、状態ごとのツールや推論の強度、遷移条件を定義します。状態は 32、遷移は 64 が上限です。 |

## 登録内容と実行時の値

| API | 動作 |
| --- | --- |
| `hrns.tools`, `hrns.hooks`, `hrns.commands` | ツール定義、イベント名ごとのコールバック列、端末コマンドを名前で引けます。登録にはそれぞれ `hrns.tool`、`hrns.on`、`hrns.command` を使います。 |
| `host.config`, `host.profile` | Lua の設定表（`hrns.config` と共通）、要求プロファイルを返す値です。 |
| `host.root`, `host.workspace_root`, `host.os`, `host.session` | 作業場所の絶対パス（最初の二つは同じ）、OS 名、セッション名です。 |
| `host.task_mode`, `host.extensions` | 子タスクであるかを示します。`extensions` は Standard / Full ビルドで選んだモジュール名の一覧です。 |
| `hrns.policy` | `iteration_yield` や `pace_context` など、プロファイルで決まる読み取り専用の設定です。 |
| `host.policy` | プロファイルで決まる読み取り専用の設定です。ライブモジュールでも両方の参照先から同じ設定を読めます。 |
| `host.preset`, `host.coding_agent` | 外部 Lua プラグインのための非推奨フィールドです。機能ごとの設定は `hrns.policy` を参照してください。 |
| `host.allow_exec`, `host.read_only`, `host.external_exec` | コマンド実行の許可、読み取り専用の指定、stdio またはソケットの外部実行サービスの設定をそれぞれ確認できます。 |
| `host.delegate_exec_available`, `host.process_children_available` | 子にコマンドを許せる実行経路があるか、ローカルな子プロセスの並列起動条件を満たすかを示します。 |
| `host.remote_targets`, `host.harness_revision` | 設定された SSH 宛先名と、読み込み済み Lua のリビジョン識別子です。 |
| `host.has_secret_broker`, `host.exec_image` | Full で秘密ブローカーの有無と、ツール用のコンテナイメージを調べます。イメージの設定がなければ `nil` です。 |
| `host.scratch_recovery`, `host.ssh_recovery`, `host.execution_recovery`, `host.secret_recovery` | Full が起動時に見つけた、各操作の復旧記録です。該当する記録がある場合だけ参照できます。 |

## 出力を整える補助関数

| API | 動作 |
| --- | --- |
| `hrns.fit_pair(build, limit, first, second)` | 二つの範囲はそれぞれ `{low, high}` です。最初の値を最小にして二つ目を増やし、次に最初の値を増やします。`a, b, build(a,b)` を返し、最小の組も収まらなければ `nil` です。 |
| `hrns.argv_name(argv)` | 先頭の実行ファイル名からディレクトリ部分を除いて返します。先頭が文字列でなければ `nil` です。 |
| `hrns.shell_script(argv)` | 先頭が `sh`、`bash`、`zsh` で、その次が `-c` のとき、3 番目の引数にあるスクリプトを返します。 |
| `hrns.exec_argv(args)` | `argv` または core の `command` を調べるための引数列にします。単純なシェルスクリプトだけを単語に分けます。シェル構文全体の解析には使えません。 |
| `hrns.utf8_suffix(text, limit)` | 末尾から最大 `limit` バイトを、有効な文字境界で返します。 |
| `host.json_encode(value)`, `host.json_decode(text)`, `host.array(t)` | `hrns.encode`、`hrns.decode`、`hrns.array` の元となる関数です。 |

## ループの関数を置き換える

ループの動作を変更する場合は `-- hrns-plugin: policy` と宣言します。元の関数を `local` 変数に保存して呼び出せば、追加処理の前後で既存の引数検査や状態保存を引き続き使えます。

| API | 動作 |
| --- | --- |
| `hrns.run(prompt)`, `hrns.resume()` | 現在のセッションに新しい指示を渡すか、保存された指示の続きを実行します。 |
| `hrns.agent(state, allowed, max_turns, token_limit)` | モデル要求とツール実行を繰り返すループです。`allowed` は利用できるツールの集合です。 |
| `hrns.execute(call, state, allowed, request_finish)` | ツールの可視性、権限、引数、フックを検査して一つの呼び出しを実行し、`text, is_error` を返します。 |
| `hrns.model(state, request, recover_context, allowed, summary_request)` | 送信前の準備、予算チェック、対応する一時障害の再試行、文脈回復を含めてモデルを呼びます。 |
| `hrns.project_instructions()`, `hrns.system_prompt(project, context)` | core では `AGENTS.md` を読み、作業場所と有効なモジュールの指示を合わせて最初のプロンプトを作ります。`project` モジュールは指示ファイルの読み方を置き換えます。 |
| `hrns.new_state(id, system, project)`, `hrns.load_state()`, `hrns.save(state)` | 状態の作成、取得、保存に使います。`save` は登録済みの `before_save` を呼びます。 |
| `hrns.refresh_project_instructions(state)`, `hrns.append_history_note(request, state, content)` | 前者は親の Lua リビジョンや作業環境が変わったとき、保存済みのプロジェクト指示から自動生成プロンプトを更新します。後者は履歴にシステムメッセージを追記し、準備中の要求にも反映します。 |
| `hrns.compact(state, target_limit, options)`, `hrns.compact_session()` | `compaction` が必要です。前者は履歴を目標量まで要約する処理、後者は保存済みセッションの明示的な圧縮に使います。 |
| `hrns.memory_context()`, `hrns.skill_context()`, `hrns.orientation()` | `memory` の関数は保存メモをプロンプト用のテキストにします。`standard` の残り二つはスキル定義のパスと、作業場所の短いファイル一覧を返します。 |

## 子タスク・成果物・拡張の検証

| API | 動作 |
| --- | --- |
| `host.task_outcome(outcome)` | 子タスクの結果を選びます。Rust は結果の形式と、実際に記録した操作との整合性を検査します。 |
| `host.delegate(envelope, scope, deployment)`, `hrns.delegate(...)` | 子を一つ実行して結果を返します。`max_subagents > 0` で親との stdio 通信を使っていない場合に登録されます。任意の `scope` と `deployment` の利用には Full が必要です。 |
| `host.run_children(tasks)` | `host.process_children_available` を確認してから、重ならない既存サブディレクトリごとに `dir`、`objective`、`max_requests`、`max_total_tokens` を指定します。入力をすべて検査した後で子を並列に実行して結果を収集します。 |
| `host.artifact_read(id, offset, limit)` | 親が与えた成果物を、バイト位置と上限を指定して読みます。成果物用 stdio を使う子でのみ利用できます。 |
| `host.try_extension(path, budgets, fixture)` | 上限 64 KiB の Lua ソースを、1〜4 個の出力予算（各 512〜65536 バイト）で試します。任意のテスト入力には `path` と `content` を指定します。各予算の読み込み可否とツール結果を確認できます。 |
| `host.check_candidate(path)`, `host.candidate_status()`, `host.candidate_source(id)` | `--candidate-validator` を指定したときに使えます。候補を検証し、残りの試行数と検証済み候補の一覧を調べ、そのプロセスで受理したソースを取得できます。実行中の版を切り替えるには別途有効化が必要です。 |
| `host.event(session, event)`, `host.token_budget_refused()`, `host.decide(request)` | それぞれイベントの記録、トークン上限による拒否の照会、判断モデル専用の呼び出しです。観察者にも通知するには `hrns.emit`、判断モデルに質問するには `hrns.clef` を使えます。子の `host.event` はジャーナルを書きません。 |

## Full の操作とモデルの制御

| API | 動作 |
| --- | --- |
| `host.find_paths(path, query)` | 指定したディレクトリで名前の一部からパスを探します。`paths`、`truncated`、`listing_truncated` を確認できます。 |
| `host.approval_code()` | OS の乱数を 32 桁の 16 進文字列で返します。確認用の値を生成するレシピで使います。 |
| `host.workspace_owner(expected)` | 親 stdio を使わない場合に、作業場所のロック所有者の記録を取得できます。前回の記録を渡すと `current_owner`、`previous_owner_absent`、`foreign_workspace`、`unavailable` のいずれかで照合結果を返します。 |
| `host.inspect_artifacts(image, inputs, argv, seconds)` | 設定済みのコンテナ経路で、親が許した入力を渡して検査コマンドを実行します。実行ジャーナルが使える場合に登録され、イメージと入力は実行時に検査されます。 |
| `host.check_tool(schema)` | 配備先がある場合は、実行時のツール定義が登録内容と一致するかを調べます。通常は `hrns.execute` が呼びます。 |
| `hrns.resources.ceilings()`, `get()`, `budget()`, `set(options, reason)`, `once(options)`, `reset()` | `resources` のメソッドです。設定可能な上限、現在値、残り予算を調べ、継続する変更と次の要求だけの変更を使い分けます。`reset` はどちらも解除します。 |
| `hrns.decide(spec)` | `question` と `options={{id="a",text="…"},…}` を渡します。任意の `evidence`、許可済みの `model`、`effort`、`max_output_tokens` を指定できます。`feedback_bytes`（1〜2048）を設定すると ID と根拠を検査します。 |
| `hrns.clef(state, questions, model)` | 親が `elastic.decision.models` で許したモデルに質問します。質問の ID ごとに `type`（`noul`、`choice`、`score`）、指示、基準を指定し、回答と呼び出し記録を受け取ります。 |
| `hrns.flow.validate(def)`, `hrns.flow.load(def)`, `hrns.flow.define(def)` | バージョン 1 の定義に `start`、`states`、`transitions` を指定します。遷移は `after_turns`、`used`、`exec_ok`、`exec_failed`、`decision`、`always` のうち条件を一つ持ちます。`load` は表または JSON テキストを検査して適用します。 |

実行時の権限と予算は親の設定に従います。子に渡す権限、コマンドの利用、外部接続の条件は関連ページを参照してください。[サブエージェント](../guide/subagents) · [セキュリティ](../guide/security) · [設定ファイル](../reference/config)
