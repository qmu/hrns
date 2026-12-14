# MCP サーバー

Full の `hrns mcp` は、作業領域のファイルを扱うツールを MCP クライアントに提供します。通信には標準入出力を使います。サーバーでモデルを呼び出すことはなく、ログインも不要です。

## クライアントに登録する

MCP クライアントの起動コマンドに `hrns` を、引数に `mcp --root /path/to/project --read-only` を指定します。クライアントから PATH が見えない場合は、インストールした実行ファイルの絶対パスを使います。実行ファイルは作業領域の外に置きます。

```sh
hrns mcp --root /path/to/project --read-only
```

クライアントは初期化後に `tools/list` で使えるツールと引数を取得します。ファイルを探すには `list` と `search`、内容を読むには `read`、保存された長い出力をページ単位で読むには `result_read` を使います。変更を許す場合は `--read-only` を外すと `write` と `edit` が使えます。

## パスを渡す

ローカルの `read`、`write`、`edit` には、作業領域からの相対パスか、正規化されたルート配下の絶対パスを渡せます。ルートが `/project` なら `src/main.rs` と `/project/src/main.rs` は同じファイルです。親ディレクトリへの遡り、シンボリックリンク経由の読み書き、hrns の非公開状態へのアクセスは拒否されます。`environment_command` を使うリモート環境には相対パスを渡します。

## コマンド実行と監査

コマンドを使う場合は、作業領域外にある運用者の設定に隔離された `executor_socket` を指定し、`--allow-exec` を付けます。Docker を使う場合は、同じ設定の `docker.images` に登録したイメージを `--exec-image` で選びます。実行先を指定できなければサーバーの起動時にエラーになります。

```sh
hrns mcp --root /path/to/project --config /operator/tools.json --allow-exec
```

`exec` の `timeout_secs` は設定の `command_timeout_secs` までです。`--audit-log /operator/mcp-run.jsonl` を加えると、サーバーは新規ファイルにイベントとメソッド名を記録します。監査ログには作業領域外の未使用のパスを指定してください。

## 外部 MCP サーバーに接続する

`--access full --extensions +mcp_servers` で MCP クライアントを有効にします。外部サーバーから届いたテキストにはサーバー名と信頼されていないデータであることを示し、表示やモデルへの送信の前にマークアップをエスケープして端末の制御文字を除去します。引数スキーマを安全に扱えないツールや、スキーマが上限を超えるツールは一覧から除外します。hrns Web では、ツールがインタラクティブなビューを作成すると MCP App が開きます。

長い MCP ツール結果は、最初の表示と `result_read` の各ページにサーバー名を表示します。外部サーバーから URL を開く確認が来た場合は URL 全体を表示し、収まらない場合は確認を表示せずに拒否します。MCP App が送る構造化コンテキストの上限は深さ 16、ノード数 1,024 です。
