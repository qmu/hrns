> **2026-11-22 廃止。** 所有者の判断で、残タスクのメモとしては使いません。続く決まりは [engineering-rules.md](engineering-rules.md) にあります。この文書は記録として残します。

# 立て直し計画の逸脱記録

## 2026-11-18 の比較レポートで見つけた端末の改修

- 利用者からの改修依頼を受け、同じ秒のセッション名衝突、長い初回入力を保存した会話の再開漏れ、日本語の結合濁点の残留をそれぞれ再現して修正した。セッション名の保存形式は新規作成時に変わる。
- 長い会話を開いたまま入力すると、スクロール位置が末尾でも毎回全履歴を折り返していた。末尾ではこの計算を省き、上にスクロールしたときに履歴範囲を算出する。端末での[全120打鍵](reports/weekly/2026-W47-input-latency-20261118.json)を保存した。
- M4 の登録済み実行で push の送信先を初期画面で確認できなかったため、承認文の先頭に置いた。長いコマンドを含む固定応答の端末検査で再現・検証した。登録済み実行は失敗の記録を維持した。

## 2026-11-21 の端末表示

- 利用者の依頼で、入力欄の直上にバージョン、実行中の `Loading…`、正常完了の `Done` を表示するようにした。

## M1 deviations

- 2026-11-17: `src/effort.rs` を追加。計画が要求する「既定のエフォートを定数 1 つ」にするため、Full 本体と別バイナリの認証中継が同じ定数と入力検証を読み込む必要がある。既存の `src/config.rs` は中継バイナリに読み込まれない。
- 2026-11-17: `~/.config/hrns/models.json` を追加。計画が要求する過去のモデル名の一覧を再起動後も出すための保存先。`config.json` は `model` と `effort` 以外のキーを受け付けない指定なので、履歴を別の所有者専用ファイルに置く。
- 2026-11-17: 作業プロセス専用設定に `connection_kind` を追加。`--json` 最終結果の接続種類を認証情報なしで正確に示すため、中継を使う作業プロセスに選択済み種類だけを渡す。通常の既定設定 JSON には含めない。
- 2026-11-17: 予算枠の 128 件上限に対し、古い非アクティブ枠を `~/.hrns/budget-grants-archive/` に移す。過去の計数や失敗を消さず、現行ディレクトリの上限を保つため。

## M2a deviations

- 2026-11-17: `src/spawn.rs` を追加。計画の「すべての自己起動を一つの補助関数へ集める」を、呼び出し側の権限を狭める検査とともに共用するため。
- 2026-11-17: `src/workspace/full_command.rs` を追加。背景プロセスのグループ、出力先、停止時の回収を `Workspace` の直接実行経路から分け、既存の hermetic 実行経路を保つため。
- 2026-11-17: M2a の製品一覧で M0 と同じ合否にはならなかった。M1 が新たに拒否する署名付き合成履歴の圧縮について旧テスト 3 件が成功を期待する。拒否を成功へ戻さず、未達と記録して先へ進む。

## M2b deviations

- 2026-11-17: `rpi-zero2-01` の `git --version` は機体に git がないため失敗。パッケージを変更しない規則を優先し、id・ファイル作成・終了 0・done 1 件の事実と併記して未達とする。

## M3a deviations

- 2026-11-17: M0 の端末テストには M2a 以前の「HOME が workspace 内なら TUI を拒否する」期待が残っていた。M2a の許可済み起動に合わせて期待を更新し、チャットが動き、既定キューを作らないことを単独で確認した。一括実行時の失敗 18 件（うち M0 由来 17 件）は記録に残し、更新後の一括再実行を成功とは数えない。

## M6 deviations

- 2026-11-18: 利用者が、比較の道具作りより製品の主要な体感改善を優先するよう指示したため、M5 の測定をいったん保留して M6 の中継再利用から実装する。比較課題・判定基準・上限は変更せず、改善後に M5 を行う。

## 2026-11-18 所有者判断

D2 の比較を開始する。比較用の旧構成は判定まで維持する。切り替え後の後方互換性は要求されていない。

## 11月18日レポートの追加確認

所有者の依頼により、Full の表示互換性と出力量を既存の端末検査で改善し、各製品の起動時メモリも同条件で記録した。レーダーの点数は据え置く。

## Frozen exceptions

- `eval/native_tui/__init__.py` blob=c73bf44b980ae89f6c51686884ec6942c2c1491f — 整理項目17・18の端末ドライバ／機能別試験。
- `eval/native_tui/connections.py` blob=a5a8493e19e881b7575168c247cdf7bafdcd494a — 整理項目17・18の端末ドライバ／機能別試験。
- `eval/native_tui/display.py` blob=5823dc363dd80ad96c24b44c38c58cba67c272c5 — 整理項目17・18の端末ドライバ／機能別試験。
- `eval/native_tui/driver.py` blob=8570620e4eba4164131ed55fa94ae0c73ef83035 — 整理項目17・18の端末ドライバ／機能別試験。
- `eval/native_tui/input.py` blob=64181dc880ad902856549bdd26fc154c66aa5082 — 整理項目17・18の端末ドライバ／機能別試験。
- `eval/native_tui/jobs.py` blob=f0abbb2de6e1967696bbe69f99ae67680714bf4a — 整理項目17・18の端末ドライバ／機能別試験。
- `eval/native_tui/workers.py` blob=313f9bbdaa3f0cbe8832df61633c122cffb5096f — 整理項目17・18の端末ドライバ／機能別試験。

2026-11-21 所有者指定の整理項目 2・6。下記は記載した内容に限る。

- `eval/audit_native_failures.py` blob=343149a0e1fe61a1def58bd7949f13d466942c87 — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/frame_task_v1/accounting.py` blob=c1301e6101dd0f9d44aa27ac96203ffaa8b9d1b4 — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/receipt_io.py` blob=9da46eb6e3c20c776dd1d1fc21d989c6185e8692 — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/run_native_pipeline.py` blob=5dfff7541dc2426ef286a303a554aa8aac7558dd — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/sustained_goal/test_native_upstream.py` blob=717ea30328b0ba00231d83a934930d88af266113 — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/test_model_evidence.py` blob=892a4e11a1a80b21b97190e946b3fac72316644c — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/test_native_broker.py` blob=d28ba3857a74b7ab20c033d5bb9e437a4e9ff098 — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/test_parent_settlement_reconciliation.py` blob=c5dad198e1a594c1acaca6dcbeab20ec52b09a81 — M6 の receipts.jsonl 対応（1f8b3e874）。
- `eval/test_route_evidence.py` blob=b8caa20d9094b1a87313af4d5ccb115368a7d8a7 — M6 の receipts.jsonl 対応（1f8b3e874）。
- `scripts/replan_check_frozen.sh` blob=b70944f22ff865ff8137c6b9e311366fd506b1af — 例外を承認時の内容に限定する照合。
- `eval/test_native_tool_routing_interrupt.py` blob=85f037c4acffd42d89f7e52eb2f31dcf259f59a5 — 導入版の英語ツール名に待機条件を合わせる。

- `eval/test_native_task_root_boundary.py` — M2a の corpd 起動形を許す境界修正で、旧来の拒否期待を正しい側へ更新した。
- `eval/test_native_task_sandbox.py` — M2a の既存テスト固定に従い、旧来の隔離を確かめる起動に `--access hermetic` を明示した。
- `eval/test_coding_toolset_selection.py` — M1 で `--json` の末尾に追加した結果行をイベントと取り違えないよう、旧テストの読み取りを修正した。
- `eval/test_native_builder_deployment.py` — 同じ結果行をイベントと取り違えないよう、旧テストの読み取りを修正した。
- `eval/test_native_effort_grants.py` — M1 で中継の一時ディレクトリを終了時に回収するため、持続する予算枠の記録を検査するよう修正した。
- `eval/test_native_terminal.py` — M2a で許可した HOME が workspace 内の TUI について、旧来の拒否期待をチャット継続と既定キューなしの検査へ更新した。

M0 開始前から存在した未追跡の評価成果物。所有者の未反映データとして保存し、凍結検査の対象から除外する。

- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/inference/lock` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/README.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-01.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-02.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-03.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-04.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-05.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-06.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-07.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-08.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-09.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-10.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-11.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/docs/specs/helper-12.md` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/solution.cjs` — M0 開始前から存在。新しい評価ではない。
- `eval/evidence/suite-20261109-release/suite-20261109-release-single.json.seen` — M0 開始前から存在。新しい評価ではない。

所有者の明示承認により、2.4の既存試行とは別に現行5製品の実モデル比較を追加する。製品ごとに同じ2課題を1回ずつ、既存採点器で評価する。GPT群とClaude群を分け、群をまたぐ順位を出さない。累計追加支出上限1万円、各群の失敗と未実行を保存。新しい課金経路の設定は行わない。

## M6 の受領記録変更と凍結検査

凍結基準 replan-base 以降、検査に出る eval 配下の9ファイルを変更したのは 1f8b3e874 のみ。中継が要求ごとの個別ファイルから receipts.jsonl に移行した際、評価側の読み手とテストも変更した。対象は audit_native_failures、frame_task_v1/accounting、receipt_io、run_native_pipeline、sustained_goal/test_native_upstream と、model_evidence・native_broker・parent_settlement_reconciliation・route_evidence の各テスト。検査はこの差分を正しく検出している。現在のモデル証跡・精算照合・経路証跡の3テストモジュール計9件は成功。M6 時点の旧 broker テストの失敗は台帳に別記している。凍結例外の承認は記録されていない。

所有者の追加承認により、要約改善前後の2バイナリで履歴修復・フレーム修復を各1回、計4試行する。既存の5製品比較とは別登録。課題・採点・モデル・利用枠・実行上限をそろえ、各試行は1回限り。

所有者承認により、Pi を既存の Cloudflare AI Gateway API キー経由で gpt-6.1-sol medium に接続して修復2課題を各1回実行。2026-11-18の別モデルでの失敗を保持し、別の登録として記録する。各試行の送信前に保守的な単価と最大出力を用いて10米ドルの枠から予約する。

長い初回入力の修正。core の system/user 2件だけの会話では要約できる過去の履歴がないため、将来の8要求分を残す目安を使わず、親の設定と実行時のコンテキスト上限を適用する。42,000バイトの日本語入力を用いるCLI回帰テストで修正前の停止を再現した。実モデル比較とは別の境界テスト。

所有者の要望により、Full の /login を接続先と認証方法の選択に変更し、対話端末での ChatGPT ログインで既定ブラウザーを起動する。/accounts は保存済み接続の切替に使う。所有者が指示した11月19日18:30までの改善比較では、OpenCode の登録で実際に接続できた通常起動を指定できるようにし、Pi は OpenAI の接続を使う。

Claude Code の通常端末では同じアカウントが認証済みだが、比較の環境では利用者名 USER が消え auth status が未認証になった。USER のみ復元で認証済み、LOGNAME のみでは未認証。Claude の登録に限って USER を渡せるようにし、元の0使用量2件と別に登録する。

接続修復後の2課題で hrns は15要求すべてキャッシュ読込0。既存の responses_cache レシピを明示した比較を登録するため、比較ランナーに固定のレシピ1件を選ぶ項目を追加。採点器、使用量の計算、既存登録の引数は変えない。

共有作業領域の保護対象を一括整形で変更し、あとから復元する作業を TTL 課題で観測。CSV 課題でも全体整形の検査後に対象限定で再検査。既存の公開プロンプトAPIで任意レシピ focused_checks を試す。親が明示したときだけ対象限定の整形と複数検証の終了状態を伝える。比較は固定パスのレシピだけを追加し、使用量・採点方法は維持。

追加5課題の既定 core はすべて、初回に作業場所・README、次にマニフェスト・ソースを確認した。最初の2要求のプロバイダー所要時間は5課題合計41.395秒。既存の公開プロンプトAPIで、既知の独立した読み取りをまとめる任意レシピ batched_inspection を追加。親が選択するまで要求に入らず、自動でファイルを読まない。実モデル効果は未確定。

## 11月19日の導入後再比較

18:30までの比較・改善の指示に基づき、5製品で同じフレーム修復を各1回再測定した。保護ファイルも含めて元の採点条件を維持し、モデルが生成したテストの挙動は別に調べた。通常のGitステージングに会話の保存先が現れたため、永続状態のディレクトリが自分の内容を除外する変更を登録。既存Git用務2件とフレーム修復1件で導入後に比較する。core セッションに古い方針・権限表示が残る問題、無変更置換が先行する失敗を取り消す問題、ログインのヘルプ案内も通常のCLIで確認した。既存の凍結検査が列挙する9件は上記M6の記録と同じで、この反復でその9ファイルを変更していない。

同じ導入版で classic/core をフレーム修復・TTL実装に広げ、外部ケースに加えて生成テストの検出力と途中の整形・復元を確認した。TTL の2回の通常 core で保護ファイルを HEAD から上書きしたため、既存の任意レシピ focused_checks の復元指示を具体化。TTL と独立した CSV 課題でこの指示を確認する。既定の core プロンプト、採点条件、正式な D2 判定は変更しない。

## 11月20日　作業開始時の差分を完了条件に追加

利用者の指示により、TTL と CSV で確認した HEAD からの上書きを、通常のローカル core の完了判定に反映した。開始時に記録した差分の保持を確認できなければ partial とする。モデルの比較課題と過去の採点結果は変更していない。

11月20日、利用者の指示で復元機能より先に完了判定をリファクタリング。作業開始時に保存する Git 差分を Rust の型で表現し、保存形式と判定条件を維持した。

11月20日、corpd の親タスク統合に向け、親がローカル書き込みタスクの完了条件に開始時の Git 差分保持を指定できるようにした。タスクと CLI の実行権限をともに要求する。結果の通信成功と業務上の完了を区別する既存の子プロトコルを用いる。

- 2026-11-20 オーナー指定。Full の入力欄にスラッシュ候補を表示する。OpenAI のモデル選択ではローカルの Codex カタログの表示対象名を候補に加え、任意名入力も一覧から開く。モデルの利用可否は各接続で決まる。

- 2026-11-21 オーナー指定。通常起動の案内2行を削除し、入力を妨げないロゴだけを表示する。既定ステータス行はモデル、エフォート、パス（ブランチ）、Context、Weekly の順。待機記号は省く。

- 2026-11-21 オーナー指定でプロバイダー別のモデル名を Full に同梱。ChatGPT はローカル Codex カタログの visibility=list、Anthropic API は Pi 1.3.0 の pi-ai 生成済み anthropic-messages の chat エントリから ID のみを採録。接続や権限の追加は行わない。

- 2026-11-21 オーナー指定。Full のモデル選択はエフォートを続けて確定する。会話の話者ラベルを除き、直近の使用量は右下に、スピナーは入力欄の罫線の上に表示する。ツールの表示名には実ツール名を使う。

## 2026-11-21 入力欄の下を1行に整理

利用者の指示で Full の端末から回答後の「コンテキスト 残り」の詳細を削除。モデル・エフォート・パス・Context・Weekly を入力欄直下の1行に表示し、余白に収まる場合だけ使用量を右寄せする。

通常起動時の中央ロゴを削除し、会話欄の先頭に CLI と同じバージョンを表示する。

利用者の指定に合わせ、起動版・Loading・Done を入力欄直上の同じ行の左端に置く。

正常終了時に単調時計で測った所要時間と分単位のローカル終了時刻を固定表示する。新規会話の Context に以前の会話の使用率が混入する問題を端末テストで再現した。

会話欄の背景色は利用者のコメントのみに付ける。

完了行の表記を利用者指定の「完了 0分16秒 (12:18)」に更新。

入力欄の直上に実際のモデル待機または実行中のツールと経過時間を表示し、コマンド失敗時に終了コードを示す。

## 2026-11-22 週次報告のための現状測定

利用者の依頼により、1.5 の週次報告について11月22日付の[測定結果と前回との差分](reports/weekly/2026-W47-progress-20261122-ja.md)を追加した。対象は導入版と作業ツリーのオフライン測定に限り、実モデルの新規実行・再採点とレーダー更新は各0件。
