# 工程・子の生成と配備

Full の親は、一つの作業を子に任せたり、前の子の出力を次の子に渡したりできます。繰り返す処理は JSON の工程仕様にしておくと、入力と出力の対応、子に与えるモデルや権限を実行前に確認できます。

## 二つの工程をつなぐ

作業領域に `notes.txt` を用意し、次の内容を同じ領域の `pipeline.json` に保存します。一つ目の子には元のメモを、二つ目の子には一つ目が公開した要約を渡します。

```json
{
  "id": "digest",
  "output_prefix": "pipeline-runs",
  "steps": [
    {
      "id": "summarize",
      "objective": "Read notes.txt and write a short summary to summary.txt.",
      "inputs": [{"from": "notes.txt", "to": "notes.txt"}],
      "outputs": ["summary.txt"]
    },
    {
      "id": "title",
      "after": ["summarize"],
      "objective": "Read summary.txt and write one title to title.txt.",
      "inputs": [{"step": "summarize", "from": "summary.txt", "to": "summary.txt"}],
      "outputs": ["title.txt"]
    }
  ]
}
```

モデルを接続した Full で、工程用の拡張を有効にして TUI を開きます。

```sh
hrns --root /path/to/project --extensions +pipeline
```

```text
/pipeline --id digest-1 pipeline.json
/job digest-1
```

親は投入時の仕様を保存し、外部入力と Lua ファイルのサイズと SHA-256 を記録します。実行前に必要なファイルが消えたり変わったりすると子の起動前に止まります。結果画面のレポートを開き、工程の状態と `manifest` に記録された成果物の保存先を確認してください。[Web UI](./web) でも仕様と実行記録を開けます。

## 子の設定と実行先

工程は配列の順に実行します。`after` には先行する工程だけを指定でき、引き継ぐファイルはその工程の `outputs` で宣言します。工程数は最大 16 で、親の `max_subagents` にも従います。

- `preset` は既定で `standard` です。`model` を指定する場合は、親が許可したモデルから選びます。`limits` で要求数やトークン数などを制限できます。
- `plugins` は各工程 4 ファイル、合計 16 KiB までです。`memory` に渡す明示的なテキストの合計は各工程 4096 バイトまでです。
- 通常はローカルで実行します。Docker を使うときは `image` に親が登録したイメージを選びます。コマンド実行には親の実行権限と書き込み権限が必要です。`remote` には設定済みの SSH 実行先を指定できます。SSH 工程では `image` とコマンド実行は使えません。

## 認証が必要な処理

S3・Drive へのアップロードや認証付き HTTPS では、運用者が `secret_broker` に操作名と許可する接続先を設定します。子は許可された操作を名前で要求し、署名やトークンの処理は親が行います。リポジトリの `recipes/s3_upload.lua` と `recipes/drive_upload.lua` が使用例です。ブラウザーでフォームを操作したり PDF を保存したりする手順は、[Web UI](./web) の Browser plans で編集できます。

## 子を生成して試す

親の `builder` 拡張は、仕様と固定の試験ケースから Lua プラグインを生成し、指定回数の範囲で子を試します。仕様を作業領域に保存し、TUI で `/harness [--id NAME] PATH` と入力します。リポジトリの `examples/harness-training.json` は入力と期待する出力の書き方の例です。仕様の `inputs[].from` が実際の試験ファイルを指すように用意してください。

親の会話から生成・配備・修復を扱うときは `--extensions +builder,+fleet,+pipeline` を指定します。`build_harness` は試験結果を、`deploy_harness` は選んだプラグインで子を一度動かした結果を返します。試験に使っていない入力については、用途に合わせて成果物を検証してください。

## 止まった工程を調べる

`/pipeline --report PATH` で保存された `report.json` を開きます。必要な出力の欠落や子の失敗があれば、後続工程は保留されます。中断で作用が分からない工程は `unknown` です。

`reconcile_pipeline` は成果物を読み直して記録と照合します。`/pipeline --resume PATH` は親の設定・入力・成果物を確認できた場合に、未実行の後続工程だけを進めます。宣言された S3・Drive の外部書き込みには親による読み戻しが必要です。修復計画が記録された場合は、停止した工程の作用と計画を確認してから `/pipeline --repair JOB_ID` で別ジョブとして投入します。
