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

| 入口 | 用途 |
| --- | --- |
| `hrns control --help` | Full の認証と推論ブローカーを設定します。[モデルの接続](/guide/models) |
| `hrns plugin list` | 導入済みの拡張を確認します。[プラグイン管理](/extend/plugins) |
| `hrns --web --root DIR` | ブラウザーで作業場所を開きます。[Web UI](/ops/web) |
| `hrns --daemon DIR --root WORKSPACE`、`hrns queue DIR status` | 常駐親を起動し、ジョブを照会します。[キューと常駐親](/ops/queue-daemon) |
| `hrns fan`、`hrns fleet-plan FILE` | 多数のジョブを振り分けるか、子の資源配分を JSON から計画します。[hrns fan](/ops/fan)・[工程と配備](/ops/pipelines) |
| `hrns mcp --root DIR`、`hrns env-serve --root DIR` | 前者は MCP クライアント向け、後者は hrns の実行環境向けにファイル・コマンド操作を提供します。[MCP サーバー](/ops/mcp) |
