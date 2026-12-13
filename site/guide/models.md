# モデルの接続

Full 版では、ターミナル UI で `/login` と入力すると接続先を選べます。認証後は端末に戻り、接続結果と選んだモデルを確認してください。通常の対話や `-p` では、必要に応じて hrns が手元で推論ブローカーを起動します。

## 接続先を選ぶ

| 接続先 | 準備 |
| --- | --- |
| ChatGPT アカウント | `/login` で OpenAI を選び、ブラウザーでログインします。`hrns control login` でも既定の接続を認証できます。 |
| Anthropic Messages API | `hrns control login-anthropic` で API キーを親の認証ストアに保存し、その接続と利用可能な Claude モデルを選びます。 |
| Claude Code | 手元に `claude` を導入し、`/login` で Claude アカウントを選びます。会話ごとに CLI プロセスを使い、そのクライアントのログインで推論します。 |
| Chat Completions 互換 API | HTTP 対応ビルドで `HRNS_BASE_URL` と `HRNS_MODEL` を指定します。認証が必要なら HTTPS を使い、`HRNS_API_KEY_FILE` に作業領域外のキーファイルを指定します。 |

認証なしのローカルサーバーには、IP アドレスを明示したループバックの HTTP URL が使えます。下のモデル名はサーバーに登録した名前に置き換えてください。

```sh
HRNS_BASE_URL=http://127.0.0.1:8080/v1 HRNS_MODEL=my-local-model \
  hrns --root . --read-only -p "このプロジェクトの構成を説明してください"
```

## モデルと推論の強さを選ぶ

端末の `/model` でモデルを選び、続けて推論の強さ（effort）を選びます。`/model NAME:high` のように両方を入力することもできます。CLI では `--model NAME --effort high` を指定します。使えるモデルや強さは接続先とアカウントで決まり、候補にあるモデルも、実際の利用可否は送信時にわかります。

## アカウントを切り替える

`/accounts` を開くと保存済みの接続に切り替えたり、期限切れの認証を更新したりできます。別の ChatGPT アカウントを追加する場合は `/login` を使います。Full のヘッドレス実行で保存済みの接続を指定するには、`-p` と一緒に `--connection ID` を渡します。モデルへ送るデータの範囲は[セキュリティ](./security)を参照してください。

## 接続が止まったとき

Full の TUI が認証切れや利用制限を表示したときは、画面で接続先とモデルを確かめ、必要に応じて `/accounts` から再認証します。続きの指示を送ると、同じ会話で現在の接続を使います。ブローカーが使用量を確定できず受付を止めた場合は、再実行する前に[停止理由](/guide/headless#途中で止まったとき)を確認してください。

長い応答を待つ場合、自動ブローカーの要求全体の制限時間は `HRNS_BROKER_TOTAL_TIMEOUT_SECS`（1〜1,800 秒）で指定できます。自分でブローカーを起動する場合は `hrns control serve` の `--total-timeout` を使います。

Chat Completions 互換 API で、HTTP ステータスを受け取る前に接続のリセットや切断を検出した場合は、新しい接続で同じリクエストを一度だけ再送します。
