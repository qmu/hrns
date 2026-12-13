# 設定ファイル

`--config FILE` には 16 KiB までの JSON オブジェクトを渡せます。たとえば、次の内容を `review.json` に保存し、`hrns --config review.json --read-only -p "テストの構成を説明してください"` と実行します。モデルへの要求回数と出力を絞って調査できます。

```json
{
  "max_requests": 20,
  "max_output_tokens": 2048,
  "model_options": { "reasoning_effort": "medium" }
}
```

指定した項目だけプリセットの既定値を上書きします。未知のキーや範囲外の値があると起動時にエラーになります。`--model`、`--effort`、`--base-url` を明示すると、その指定がファイルより優先されます。

## 実行予算の既定値

| 項目 | Minimum | Standard | Full |
| --- | ---: | ---: | ---: |
| モデルへの要求回数 `max_requests` | 40 | 200 | 1,000 |
| ループのターン数 `max_turns` | 24 | 200 | 1,000 |
| 累計トークンの停止しきい値 `max_total_tokens` | 100,000 | 2,000,000 | 5,000,000 |
| 応答あたりの出力上限 `max_output_tokens` | 2,048 | 2,048 | 32,768 |
| コマンド回数 `max_commands` | 128 | 200 | 1,000 |
| コマンドの制限秒数 `command_timeout_secs` | 60 | 60 | 900 |
| モデルの通信制限秒数 `http_timeout_secs` | 60 | 60 | 180 |
| 子の同時実行数 `max_subagents` | 4 | 4 | 16 |

表はプリセット別です。Full バイナリが standard プリセットで自動ブローカーを起動する場合、設定ファイルを省くと最初の 4 項目には Full の値を使います。累計トークンは次の要求を送る前に判定するので、最後の応答でしきい値を超えることがあります。

## 文脈と出力の大きさ

`context_bytes` はモデルに渡す会話の容量です。Minimum と Standard は 48 KiB、Full は利用可能なメモリに応じて 48〜512 KiB が基準です。Full で値を省くと、ローカルのモデルカタログに文脈窓があれば、メモリに応じて最大 3 MiB まで増えます。

`tool_output_bytes` は一件のツール結果に使える容量です。既定は Minimum と Standard が 8 KiB、Full が 16〜48 KiB です。明示する場合は 256 バイト以上、`context_bytes` の半分以下にします。`file_bytes` の既定は 1 MiB です。

Standard と Full の通常の親セッションでは、`recoverable_compaction` が既定で有効です。圧縮で外した会話をセッションに保存し、後から原文を読み返せます。`automatic_native_compaction` と `memory_decay` を使う場合も `recoverable_compaction` が必要です。

## 接続・権限・記録

| 項目 | 用途 |
| --- | --- |
| `model`、`base_url`、`model_options` | 使用するモデル、互換 API の接続先、接続先に渡すオプションを選びます。[モデルの接続](/guide/models) |
| `broker_socket`、`broker_stdio` | 親が提供するソケットまたは標準入出力で推論を依頼します。 |
| `executor_socket`、`environment_command` | コマンド実行器のソケット、またはファイル操作も扱う実行環境の起動引数を指定します。 |
| `exec_network` | 既定は `"none"` です。macOS の制限付きコマンドでローカルサービスにつなぐときは `"loopback"` を指定できます。[セキュリティ](/guide/security) |
| `policy` | `"ask_when_needed"` で確認方針を選びます。[必要なときだけ確認](/extend/ask-when-needed) |
| `metrics_file`、`otel_endpoint` | 呼び出しごとの計測記録と OTLP/HTTP の送信先を設定します。[計測と OpenTelemetry](/ops/observability) |
| `daemon_max_requests`、`daemon_max_tokens` | 常駐親のキュー全体で使える枠を指定します。0 はキュー単位の上限を設けない指定です。 |
| `docker`、`ssh`、`secret_broker` | Full の配備先や、資格情報が必要な操作を親に委ねる方針を指定します。[工程と配備](/ops/pipelines) |

## モデルに役割を割り当てる

Full の `orchestrate` 拡張では設計、実装、検証に別のモデルを指定できます。以下を `roles.json` に保存すると、設計を Gemini、実装と読み取り専用の検証をローカルの Codex に依頼します。司会役は起動時の `--model` で選びます。各接続の認証と起動方法は[ターミナル UI](/guide/tui)を参照してください。

```json
{
  "designer_model": "gemini-4-carbon",
  "implementer_model": "gpt-6.2-sol",
  "implementer_effort": "low",
  "verifier_harness": "codex",
  "verifier_model": "gpt-6.2-astra"
}
```

`designer_max_requests` で設計への要求回数、`implementer_timeout_secs` と `verifier_timeout_secs` で各作業の制限時間を指定できます。既定は順に 8 回、1,800 秒、900 秒です。

### チームを組む

`team` に計画（`plan`）、レビュー（`review`）、実装（`implement`）のメンバーを 8 人まで書くと、`/team` で同時に動かせます。各メンバーに `name`、`role`、`harness`（`gemini`・`claude`・`codex`・`antigravity`）、`model`、`effort`、`service_tier`（`fast`・`flex`・`priority`）、`timeout_secs`（30〜3,600、既定 1,800）を指定します。省くと Gemini Carbon の計画、Fable のレビュー、Sol 6.2 low fast の実装の 3 人になります。書き換えられるのは `codex` と `antigravity` だけで、`gemini` のメンバーは `designer_model` と同じモデルを使います。使い方は[ターミナル UI](/guide/tui)を参照してください。
