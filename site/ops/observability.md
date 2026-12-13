# 計測と OpenTelemetry

モデルの応答を待った時間や使用トークン数は、作業領域の `.hrns/metrics.jsonl` で確認できます。Rust ホストが呼び出しごとに一行を追記します。特別な Lua プラグインは不要です。

## ローカルで記録を読む

モデルを使った作業の後、その作業領域で次を実行します。`jq` がある場合は、表示する列を選べます。

```sh
tail -n 5 .hrns/metrics.jsonl | jq '{session, model, input_tokens, output_tokens, total_ms, output_tps, tps_basis, failed}'
```

| 項目 | 読み方 |
| --- | --- |
| `session`、`provider`、`model` | セッション、接続経路、要求したモデルを識別します |
| `input_tokens`、`cached_tokens`、`cache_write_tokens` | 入力総数にはキャッシュ分も含みます。後の二つはキャッシュから読み出した数と書き込んだ数です |
| `output_tokens`、`reasoning_tokens` | プロバイダーが報告した出力と推論のトークン数です |
| `headers_ms`、`first_token_ms`、`total_ms` | ヘッダーの受信、最初のトークンの受信、応答完了までの時間です |
| `wall_ms`、`failed` | ホスト側で計った経過時間と要求の失敗を確認できます |

未報告の値は省略されます。上の `jq` の出力では `null` になります。子ワーカーはこのファイルに追記しません。容量が 4 MiB を超えると古い行を削り、新しい側の約半分を残します。ローカルの計測ファイルを無効にするには設定に `"metrics_file": false` を指定します。

`--json` の会話イベントでは `telemetry` に直近の呼び出し、`telemetry_total` に累計が入ります。累計の `*_reported` はその値を報告した回数です。一部の要求だけが報告している場合は、記録された範囲の合計として読んでください。

## 速度を比較する

`output_tps` は出力トークン数を `generation_ms` で割り、1 秒当たりに換算した値です。出力数と正の計測時間がそろったときに記録します。

- `after_first_token` は最初のトークンの受信から応答完了までを使います。
- `whole_request` は要求全体の時間を使います。最初のトークンまでの待ち時間も含まれます。

同じ `tps_basis` の値同士を比べてください。セッション全体の速度は、速度を計算できた呼び出しのトークン合計と生成時間の合計から計算します。

## コレクターに送る

HTTP 機能を含むビルド（通常の Standard と Full など）では、モデル・ツールの呼び出しをトレースとして、モデルの所要時間やトークン使用量をメトリクスとして送れます。送信は既定で無効です。OTLP/HTTP JSON を受け取れるコレクターを用意してから起動します。

```sh
OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318 \
  OTEL_SERVICE_NAME=hrns-local hrns -p "README.md の概要を説明してください。"
```

基底 URL には `/v1/traces` と `/v1/metrics` が付加されます。個別の送信先を使う場合は `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` と `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT` に完全な URL を指定します。送信形式は `http/json` です。`OTEL_SDK_DISABLED=true` で送信を止められます。トレースにプロンプトやツール引数の本文は含めません。
