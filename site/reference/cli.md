# コマンドライン

`hrns --help` で手元のビルドのオプションを確認できます。Full では、端末から `hrns --root .` で対話を始められます。スクリプトでは `-p` を指定します。

```sh
hrns --root . --session review --read-only -p "この変更が影響する箇所を調べてください"
hrns --root . --session review --read-only -p "関係するテストも挙げてください"
```

同じ作業ディレクトリとセッション名を指定すると、前の会話に指示を追加できます。

## 実行と出力

| オプション | 使い方 |
| --- | --- |
| `--root DIR`、`--session NAME` | 作業場所と会話を選びます。既定は `.` と `main` です。 |
| `-p`、`--print` | 一度実行し、最終回答を標準出力に書きます。指示を省くと標準入力から読みます。 |
| `--json` | イベントと最終結果を JSON Lines で出力します。 |
| `--continue`、`--compact` | 保存した作業を新しい指示なしで再開するか、会話を圧縮します。 |
| `--preset NAME` | バイナリに含まれる minimum、standard、full から選びます。Full ビルドの通常の対話は full、通常の `-p` は standard です。 |
| `--fixture FILE` | JSON 配列に用意した応答でオフライン実行します。 |
| `--rpc`、`--task FILE` | 前者は Full の標準入出力でセッションを操作し、後者は親が用意した制限付きタスクを実行します。 |

## モデルと権限

| オプション | 使い方 |
| --- | --- |
| `--model NAME`、`--base-url URL` | モデル ID と Chat Completions 互換の接続先を指定します。 |
| `--effort LEVEL` | `default`、`low`、`medium`、`high`、`xhigh`、`max` から接続先が対応する値を選びます。 |
| `--connection ID` | Full の `-p` で保存済みの接続を選びます。 |
| `--access LEVEL` | ローカルコマンドの権限を `hermetic`（既定）、`workspace`、`full` から選びます。 |
| `--no-exec`、`--read-only` | 前者はコマンドを止め、後者はさらに作業ファイルと記憶への書き込みを止めます。 |
| `--config FILE` | [設定ファイル](/reference/config)を読みます。 |
| `--extensions LIST` | 同梱モジュールを選びます。Standard と Full のヘッドレス実行では `+skills` で [Agent Skills](../extend/skills) を有効にします。 |

## ツールとサービス

`--list-tools` は、指定したプリセット・権限・拡張でモデルに提示するツールを表示します。`--extensions +名前` で同梱モジュールを追加し、`--plugin FILE` で信頼する Lua を読み込みます。確認が必要な操作は [Lua 方針](/extend/ask-when-needed)で指定できます。

Full で公開ページを操作するには、設定ファイルに `{"servo":{"program":"/usr/local/bin/servo"}}` のように信頼できるヘッドレス Servo の絶対パスを指定し、`hrns --preset full --access full --config FILE --extensions +servo_browse` で起動します。親がローカルでコマンドを実行できる場合に、移動・入力・クリック・待機・ページ内容の取得を1回に最大32操作まとめられます。ページはホストから直接通信するため、認証情報は入力しないでください。

| 入口 | 用途 |
| --- | --- |
| `hrns control --help` | Full の認証と推論ブローカーを設定します。[モデルの接続](/guide/models) |
| `hrns plugin list` | 導入済みの拡張を確認します。[プラグイン管理](/extend/plugins) |
| `hrns --web --root DIR` | ブラウザーで作業場所を開きます。[Web UI](/ops/web) |
| `hrns --daemon DIR --root WORKSPACE`、`hrns queue DIR status` | 常駐親を起動し、ジョブを照会します。[キューと常駐親](/ops/queue-daemon) |
| `hrns fan`、`hrns fleet-plan FILE` | 多数のジョブを振り分けるか、子の資源配分を JSON から計画します。[hrns fan](/ops/fan)・[工程と配備](/ops/pipelines) |
| `hrns mcp --root DIR`、`hrns env-serve --root DIR` | 前者は MCP クライアント向け、後者は hrns の実行環境向けにファイル・コマンド操作を提供します。[MCP サーバー](/ops/mcp) |

## バンドルを選ぶ

`hrns bundle list` で一覧を、`hrns bundle show standard --json` で選択内容を確認できます。
`--bundle` は `--preset` と併用できません。`--profile core` はリクエスト形式を指定します。
Full の Web 起動時は既定で `web` が選ばれます。使用中の名前は端末のステータス行と Web の「状況」に表示されます。

一覧には、ヘッドレス実行時のプラグイン数、各版で選べる Lua 拡張の数、UI を分けて表示します。
Minimum と Standard は既定で UI なし、Full は `tui`、Web は `web` です。Full と Web では
`todo` なども選べます。`hrns bundle show web --json` の `plugins` と `ui_plugins` を比べると、
対話時の追記や条件を満たすスキルの有無が分かります。`available_plugins` は選択可能な拡張、
`conditional_plugins` は条件付きの既定値です。既定の Web ではワークフローを変更すると `flow` が有効になります。

一覧の `modules` と JSON の `enabled_modules` に、有効なポリシーモジュールが表示されます。
Standard を継承して `"modules":["+compaction.pace_all","-core.iteration_yield"]` を指定すると、
子タスクにもペース調整を適用し、反復の途中で制御を返す機能を無効にします。
指定は左から順に適用されます。モジュールの追加で実行権限は増えません。
`tools.task_sleep_limit` は解除できません。

Full ビルドでは `"surfaces":["web"]` や `"surfaces":["tui","web"]` で継承した UI 宣言を置き換え、
空配列で解除できます。宣言だけで UI が起動したり権限が増えたりすることはありません。
Web の起動には `--web` を使い、独自バンドルでワークフローを使う場合は `"plugins":["+flow"]` を指定します。

Standard 以上で次の内容を `~/.config/hrns/bundles/edge-verify.json` に保存します。

```json
{"schema_version":1,"name":"edge-verify","extends":"minimum","plugins":["+compaction","+source_gate","+verify"]}
```

```sh
hrns bundle validate edge-verify
hrns --bundle edge-verify -p "変更を確認して"
```

信頼する JSON ファイルをパスで直接指定することもできます。ワークスペースからの自動読み込みはありません。
`HRNS_BUNDLE` や設定の `bundle` でも選択できます。MCP スキルの承認は別途必要です。
バンドルを明示すると、UI に保存した拡張の選択より優先されます。指定を省いた上限にはタスクや選択したツールの追加枠が適用されます。子タスクの sleep 制限は解除できません。
