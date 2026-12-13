# ヘッドレス実行

スクリプトや CI では `-p` を使います。hrns は一つの依頼を処理して終了します。通常は最終の応答を標準出力に、進行状況を標準エラーに書きます。入力を待つ確認画面は開きません。

## 指示と結果を受け渡す

```sh
hrns --root . --read-only -p "このプロジェクトのテスト手順を調べてください"
hrns --preset full --root . --session review --json -p < task.txt
```

引数で指示を指定しない `-p` は標準入力から UTF-8 の文章を読みます。`--json` は標準出力に 1 行 1 件のイベント（JSONL）を書きます。呼び出し側は終了コードと結果の状態の両方を確認してください。Standard と Full の通常のテキスト回答では、`done` イベントが `answered` を示し、最後の `result` イベントが実行の終了を示します。依頼に「テストを通す」などの条件があれば、対応するコマンドと終了コードも確認します。[計測](../ops/observability)では使用量の読み方を説明しています。

### 途中で止まったとき

`--json` で実行すると、最後の `result` の `status` で終了状態を確認できます。予算や方針で止まったときは、その前の `agent_outcome` の `reason` も読みます。

| 理由の例 | 意味 |
| --- | --- |
| `local_request_limit`、`local_turn_limit` | この実行の要求回数かターン数が上限に達しました。 |
| `quota_exhausted` | 親のブローカーが使える要求枠かトークン枠を使い切りました。 |
| `admission_halted` | 使用量が未確定などの理由で親が新規要求を止めています。親の記録を確認します。 |
| `approval_required` | 選択した確認方針が操作を止めました。無人実行は回答を待たずに終了します。 |

終了コードがゼロ以外でも、それまでの編集が残ることがあります。再実行の前に作業場所の差分を確認してください。

## 保存した作業を続ける

```sh
hrns --root . --session review --continue -p
```

通常の会話は作業場所の `.hrns/` に保存されます。同じ作業場所とセッション名を指定して `--continue` を渡すと、新しい指示を書かずに再開できます。Standard と Full の `compaction` 拡張では、`--compact` で履歴を要約できます。要約で細部が失われることがあります。`recoverable_compaction` を有効にしておくと、圧縮時に保存できた原文を同じセッションで参照できます。[設定ファイル](../reference/config)を参照してください。

## 他のプログラムから呼ぶ

- Full の `hrns --rpc --root DIR` は標準入出力で JSON 行をやり取りします。最初の `rpc_ready` を受け取ったら、例えば `{"id":1,"method":"turn","params":{"prompt":"README を要約してください"}}` を送ります。一つのセッションで順番にターンを処理し、`status` で状態を照会、`shutdown` で終了できます。
- 親が範囲を決めた子タスクでは、`hrns --root DIR -p --task FILE` にタスク JSON を渡します。子は一時的な状態で動き、最後に `task_result` を一つ返します。継承したパイプを使う親には `--task-fd FD` もあります。[サブエージェント](./subagents)を参照してください。
- ファイル操作とコマンドだけを別マシンで実行する場合は、`environment_command` に、例えば `["ssh","build-host","hrns","env-serve","--root","/srv/work"]` を設定します。推論と認証は手元に残り、接続先の起動に失敗したら作業を止めます。
