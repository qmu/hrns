# Lua ワーカーを並列に動かす

Full の `hrns fan` は、同じ Lua 関数を複数の入力に適用します。各ノードがワーカーをコルーチンとして動かし、空いた枠に次のジョブを受け取ります。モデルを使う場合は親が要求を送るため、SSH ノードにそのモデルの API キーを配る必要はありません。

## まずローカルで試す

次の内容を `count.lua` に保存します。`run` が入力を一件ずつ処理し、親が `schema` に照らして戻り値を検査します。Lua の `#` は文字列のバイト数を返します。

```lua
return {
  schema = {
    type = "object", required = { "bytes" },
    properties = { bytes = { type = "integer" } }
  },
  run = function(job) return { bytes = #job.text } end
}
```

```sh
printf '%s\n' '{"text":"abc"}' '{"text":"東京"}' > jobs.jsonl
hrns fan --worker count.lua --jobs jobs.jsonl --nodes local:2 \
  --model fixture:0 --max-model-calls 0 --http none --out counts-1
cat counts-1/results.jsonl
```

出力先には新しいディレクトリ名を使います。この例ではモデルの呼び出しと HTTP 取得を無効にしています。二行の結果の `output.bytes` は順に 3 と 6 です。

## ノードと権限を選ぶ

| 指定 | 用途 |
| --- | --- |
| `--nodes pi:4,local:2 --node-binary FILE` | SSH で接続できるホスト pi に、そのホストで動く fan 対応の hrns を転送します。数字はノードごとのワーカー枠です |
| `--model-parallel N`、`--max-model-calls N` | 親が同時に扱うモデル呼び出しと、送信できる総数をそれぞれ制限します |
| `--http any\|loopback\|none`、`--http-start-batch N` | ワーカーの HTTP 接続先を制限し、接続開始をノードごとに分散できます |
| `--deadline S`、`--retries N` | 実行全体の期限と、ジョブごとの再試行回数を指定します |
| `--root DIR`、`--allow-write` | ファイル操作のルートを決め、必要な場合だけ書き込みを許可します |
| `--allow-exec`、`--allow-agents` | 親側の `proc.run`、`agent.run` を個別に許可します。Full の子を同時に起動する数は `--agent-parallel N` で制限します |

ワーカーは `http.get`、`model.complete`、`model.json` を使えます。`fan.map` は追加した仕事の結果を待ち、`fan.spawn` は待たずに返ります。追加分も `--max-jobs` の対象です。

実モデルを呼ぶ場合は、親で利用できるモデル名を `--model` に指定します。親の推論ブローカーを共有するには `--broker-socket` にソケットの絶対パスを渡します。Chat Completions 互換の接続先には親で `HRNS_BASE_URL` と `HRNS_API_KEY` または `HRNS_API_KEY_FILE` を設定します。`--max-tokens` は次の要求を開始する前の閾値です。送信済みの応答で閾値を超えることがあります。

## 結果と再開

`results.jsonl` には失敗を含む結果が入力順に並びます。`summary.json` で成功数・失敗数と使用量を、`model-calls.jsonl` でモデル呼び出しの内訳を確認できます。ワーカーに `reduce` があれば、その戻り値が `report.md` になります。ジョブの失敗やレポート生成エラーがあれば終了コードは非ゼロです。

固定のジョブ一覧で中断した場合は、同じ入力、ワーカー、出力先、ブローカー・子の権限指定で `--resume` を足します。親は `settled.jsonl` に記録済みの結果を引き継ぎます。`effects_may_have_occurred` があるジョブは親側で書き込みやプロセス起動が始まった可能性があります。再実行の前に対象を確認してください。動的にジョブを追加した実行は再開できません。
