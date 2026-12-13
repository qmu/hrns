# キューと常駐親

Full のキューを使うと、端末を閉じた後もジョブを処理できます。常駐親がキューからジョブを取り出し、指定された作業領域と権限で順に実行します。

## TUI で予約する

```text
/queue --id inventory --in 10m 作業領域の文書を調べて目録をまとめてください。
/jobs
/job inventory
```

`--in` を省けばすぐに実行対象になります。通常の TUI は作業領域専用のキューを使い、最初の投入時に親を起動します。親は TUI を閉じても動き続けます。Web UI の Queue でも同じジョブを確認できます。

## 自分で親を起動する

キューは作業領域の外に置き、親ディレクトリをあらかじめ作成します。次の例では、プロジェクトと運用用のディレクトリを分けています。常駐親を起動する環境でモデルの接続を用意してください。

```sh
hrns --daemon /operator/hrns-queue --root /path/to/project
```

次の内容を `/operator/job.json` に保存します。

```json
{"id":"inventory","prompt":"List the documents in this workspace."}
```

別の端末で投入し、結果を確認します。

```sh
hrns queue /operator/hrns-queue enqueue /operator/job.json
hrns queue /operator/hrns-queue status
hrns queue /operator/hrns-queue result inventory
```

取り消しには `hrns queue /operator/hrns-queue cancel inventory` を使います。TUI から同じ親につなぐ場合は、同じ作業領域・設定で `--queue /operator/hrns-queue --no-queue-autostart` を指定します。キュー全体の要求数とトークン数には、親の設定で `daemon_max_requests` と `daemon_max_tokens` を指定できます。それぞれ 0 はキュー全体の上限を設定しないという意味です。

## 同じ目的で会話を続ける

`/queue --goal` は実験的な継続実行です。同じセッションを再開し、残り予算の範囲で次の実行や待機を選びます。次の五つの上限を明示します。

```text
/queue --goal --id review --requests 40 --tokens 100000 --iterations 5 --for 1d --slice 5m 文書のサンプルを確認し、参照先と実装の違いを報告してください。
```

`--requests` は要求総数、`--tokens` は各要求の開始前に確認する累積トークン閾値、`--iterations` は最大実行回数です。`--for` は投入時からの期限、`--slice` は一回の実行時間です。待機中はモデルを呼びません。再開時に予算が増えることはなく、最後の応答でトークン閾値を超えることはあります。

`/queue-note review 追加情報` で同じ目的に情報を届け、`/job review` で配送状況を確認できます。`claimed_completed` はモデルの完了申告です。成果物と受入条件を照合してください。

期限は投入から 30 日以内で、開始予定までの待ち時間を差し引いて 30 秒を超える余裕が必要です。一回の実行時間は 31〜3600 秒です。CLI から追加情報を送るときは、たとえば `{"id":"documents-ready","text":"必要な資料を追加しました。"}` をファイルに保存して `hrns queue DIR note review FILE` で渡します。同じ ID・同じ本文は一度だけ登録されます。各本文は 1024 バイトまで、各 goal に 64 件までです。

## 中断したジョブを確認する

`status` の `owner_active` で親がキューを所有しているか確認できます。所有者が失われ、実行結果を確定できないジョブは `unknown` として残ります。外部への書き込みが済んでいる場合もあるため、自動再実行は行いません。結果の記録と対象の状態を調べてから次の仕事を投入してください。
