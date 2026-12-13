# hrns を使い始める

Full は Rust バイナリに Lua を埋め込んだコーディングエージェントです。通常の
ターミナル起動では TUI が開きます。`-p` は自動実行して結果を返し、確認待ちを
挟みません。認証と推論中継も Full の親プロセスが扱います。

## Full のローカル配布物を作る

リポジトリで一度だけビルドします。ここで使う Python はビルド補助で、配布物や
製品の実行時には入りません。Lua の実行系はバイナリに同梱済みです。

```sh
mkdir -p dist
python3 scripts/package.py --profile full --transport http --output dist/full
```

既存の出力先は上書きしません。配布物には `bin/hrns`、参照・拡張用の Lua と
レシピ、説明書、ハッシュ付き manifest が入ります。Full の認証・推論機能は
`bin/hrns` に含まれ、別の controller バイナリは必要ありません。

## 初回のアカウント接続

作業するプロジェクトで Full を起動します。

```sh
dist/full/bin/hrns --root /path/to/project
```

会話画面で `/login` と入力し、接続先を選びます。ChatGPT はブラウザで認証します。Claude アカウントは手元の Claude Code でサインインし、Anthropic API キーを使う場合はキー入力を選びます。端末に戻って接続先を確認してください。

次回からは `/accounts` で保存済みの接続に切り替えられます。認証が期限切れになったら `/login` から同じ接続先を選び、新しく開いたタブで手続きを続けてください。端末から ChatGPT に接続する方法は `dist/full/bin/hrns control login --help` で確認できます。

## 5つのツールで作業する

hrns の構成は修復課題の実モデル比較で使った `core` だけです（以前の `classic` は 2026-11-23 に削除しました）。

```sh
dist/full/bin/hrns --root /path/to/project
```

この構成でモデルが使うツールは `read`、`edit`、`write`、`exec`、`result_read` です。手元の構成は `dist/full/bin/hrns --list-tools` で確認できます。[5製品の比較結果](https://github.com/qmu/hrns/blob/4d7bf6cd7/eval/replan/connected-20261119-final-five/README.md)・[4課題での classic・core 比較](https://github.com/qmu/hrns/blob/c30d028fb/eval/replan/connected-20261119-profile-pair/README.md)・[core の改善前後の比較](https://github.com/qmu/hrns/blob/4d7bf6cd7/eval/replan/summary-before-after-20261118/README.md)

作業途中の変更があるプロジェクトでは、変更対象だけを整形するようモデルに指示するレシピを選べます。TTL と CSV の比較では、これを選んだ回はいずれも変更したソースだけを整形しました。[実行記録と未コミット変更の検証](https://github.com/qmu/hrns/blob/f7cdd7dbf/eval/replan/connected-20261119-csv-format-scope/README.md)

```sh
dist/full/bin/hrns --root /path/to/project --plugin dist/full/recipes/focused_checks.lua
```

## 対話と自動実行

```sh
dist/full/bin/hrns --root /path/to/project
dist/full/bin/hrns --preset full --root /path/to/project -p 'この関数を修正してテストして'
dist/full/bin/hrns --preset full --root /path/to/project --continue
```

一行目は TUI、二行目はヘッドレス実行です。既定では作業領域の変更とコマンド
実行が可能で、毎回の承認操作はありません。`--read-only` と `--no-exec` は
運用者が明示して制限する場合に使います。任意の確認ポリシーは corpd または
明示的に読み込む Lua プラグインに置きます。作業記録は作業領域の `.hrns`
に保存されます。TUI では Enter で送信、Alt+Enter で改行、Esc で実行停止、
↑/↓ で複数行のカーソルを移動し、入力欄の端では送信済み指示を呼び戻せます。
PageUp/PageDown とマウスホイールで会話を移動できます。ツール結果と実行状態を
会話と一緒に表示します。`/diff` は独立した変更レビュー画面を開き、実行中にも
確認できます。↑/↓、PageUp/PageDown、マウスホイールで移動し、`r` で更新、
Esc で会話へ戻ります。レビュー内容は会話履歴には追加されません。
`/sessions` は保存済みセッションの一覧を開き、↑/↓ と Enter で切り替えます。
新しい名前で始める場合は `/session NAME` を使います。
`/tools` は現在のセッションに保存されたツール履歴を開きます。Enter で結果本文を
確認でき、再起動後も保存済みの出力を読み返せます。
常時稼働する親のキューに接続する場合は `--queue /operator/hrns-queue` を付けて
TUI を起動します。親が停止していれば TUI が起動し、TUI を閉じた後も親は稼働します。
TUI で明示した候補検証器と live プラグインも、その親に引き継がれます。
既存の親へ接続する場合は、設定・権限・プラグインが一致しなければ投入を止め、下書きを残します。
`/queue 作業内容` で投入し、`/jobs` で状態を表示できます。
`/status` は親の稼働状態と待機・実行・未確定ジョブ数も表示します。
保存済みの工程仕様は `/pipeline [--id NAME] pipeline.json` で検証して投入できます。
`--queue` に接続した TUI のエージェントも `queue_pipeline` ツールで保存済み仕様を
親へ投入できます。エージェントの作業が終わって作業領域を解放した後に子ジョブが走り、
完了すると TUI に通知されます。ジョブ ID を省略すると自動生成します。
後続ターンでは `queue_job_result` で記録済みの状態と結果を読み、工程レポートへ
進めます。キューの `returned` と工程自体の成否は別に確認します。
エージェントが投入したジョブの完了時には、TUI が同じセッションで結果確認を自動再開します。
再開時には記録済みの状態、工程の成否、最新のレポート場所を短く渡します。
詳しい記録が必要な場合は `queue_job_result` を使えます。
明示的な入力を優先し、自動再開は連続 8 回までです。`/pipeline` や `/queue` で
人が直接投入したジョブは通知だけを表示します。
投入時の仕様は `pipeline-jobs/` にハッシュ固定して保存し、子の入力とプラグインは
実行時に読みます。失敗時は入力欄の下書きを残します。
ジョブ一覧は約1秒ごとに自動更新され、選択中のジョブを保持します。`r` で即時更新、
`c` で選択したジョブの取消または停止を要求し、
Enter で結果を独立画面に表示します。実行済みの効果は取り消されません。
工程や生成ハーネスの結果がある場合は、ジョブの `returned` と別に表示します。
結果はスクロールでき、Esc で一覧へ戻れます。
外部管理の親へ接続する場合は `--no-queue-autostart` を追加できます。
親が停止している間も投入済みジョブは保存されます。
ローカルコマンドの途中出力は最大 16 KiB を実行中に表示し、超過時は打ち切りを
明示します。ネイティブ `executor-serve` に接続した Full TUI も途中出力を表示します。
旧 executor サービスはこの出力プロトコルに対応しません。

UI と常時稼働する親も同じ Full バイナリで起動します。

```sh
dist/full/bin/hrns --web --root /path/to/project
dist/full/bin/hrns --daemon /operator/hrns-queue --root /path/to/project
```

Web の工程編集、キュー、子の生成・配備については [README.md](README.md)、
[native pipeline](docs/native-pipeline.md)、[native daemon](docs/native-daemon.md)
を参照してください。

## オフラインで確認する

推論や認証を使わず、明示した固定応答でファイル操作を確認できます。

```sh
mkdir -p /tmp/hrns-demo
dist/full/bin/hrns --preset full --root /tmp/hrns-demo --fixture dist/full/examples/offline.json -p '動作確認'
```

## Minimum と Standard

小さいワーカーが必要な場合は別プロファイルで配布できます。Standard の
直接 HTTP 構成や broker 専用構成は Full の TUI・常駐親を含みません。

```sh
python3 scripts/package.py --profile minimum --transport broker --output dist/minimum
python3 scripts/package.py --profile standard --transport broker --with-controller --output dist/standard
```

`--lua-dir` で同梱 Lua を明示ロードできます。通常は埋め込まれた Lua を使う
ため設定不要です。プラグインは信頼したファイルだけを `--plugin` で指定し、
プロジェクト内の Lua を自動実行しません。

現在の Full はローカル実行、TUI、Web、ネイティブの親・子・工程を備えますが、
Full v1 の受け入れは未完了です。分散所有権、作業領域の既定の総容量制限、
実クラウド口座、物理 Pi と全体コスト・品質の検証が残っています。
