# 組み込みツール

通常の書き込み可能なセッションは、次の五つのツールで始まります。使えるツールと引数を確認するには、実行時と同じプリセット、権限、拡張を指定して `--list-tools` を実行します。

| ツール | 用途 |
| --- | --- |
| `read` | UTF-8 のテキストを読みます。行範囲を指定できます。 |
| `write` | ファイルを新しく作るか、内容全体を原子的に置き換えます。 |
| `edit` | 一つのファイル内の文字列を置き換えます。既定では置換前の文字列がちょうど一つ必要です。 |
| `exec` | 引数の配列でコマンドを指定し、終了状態と上限内の標準出力・標準エラーを読みます。 |
| `result_read` | 長いツール出力の保存済み部分を ID とバイト位置で読みます。`next_offset` は次の位置です。 |

## 権限による違い

```sh
hrns --preset standard --list-tools
hrns --preset standard --read-only --list-tools
hrns --preset standard --no-exec --list-tools
```

Standard と Full で `--read-only` を指定すると、既定の構成では `read`、`list`、`search`、`result_read` を使えます。`--no-exec` はコマンドだけを止めるので、ファイルの書き込みや編集は可能です。Minimum ビルドには `list` と `search` はありません。

## 作業に合わせて追加する

```sh
hrns --preset standard --extensions +standard,+patch --list-tools
```

| 拡張 | 主なツールと用途 |
| --- | --- |
| `standard` | `list` や `find_paths` でパスを探し、`search` で文字列を検索し、`git_diff` で差分を読みます。 |
| `patch` | `apply_patch` で一つのファイルに unified diff の変更を適用します。 |
| `workflow` | `plan` で進捗を記録し、`tool_discover` で使える専門ツールを探します。 |
| `memory` | `memory_get` と `memory_put` で作業用の記録を読み書きします。 |
| `subagent` | 調査を別の文脈に分けたり、権限と予算の範囲で子に作業を渡したりします。 |

Full にはさらに、[工程と配備](../ops/pipelines)や[多数のワーカーの実行](../ops/fan)に使う機能があります。使用できるツールは、拡張の選択に加えて、親セッションか子か、実行器があるかといった条件でも変わります。
