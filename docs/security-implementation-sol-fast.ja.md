# hrns セキュリティ改修実装指示書

このファイルを受け取った Sol fast へ。以下は実装依頼である。計画の再説明で止まらず、リポジトリ内で実装・テスト・文書更新・差分確認まで進める。先行する会話は不要。日本語で報告する。各節のチェック欄は作業単位。番号を完了報告に使う。未検証項目をチェックしない。

## 0　引き継ぎと対象

基準コミットは `0087d22065d874d5f511b67ad0f21d09209e3658`。診断日は 2026-12-13。目標は、Web の通常要求とログから認証情報を除き、リリース前に依存・ビルド・配布元を検証可能にすること。診断は [前回の報告](security-review-20261213.ja.md) だが、この指示書だけで作業を開始できる。以下の数値と移行仕様は今回の設計案であり、既存の製品要件や実測結果ではない。

1. AGENTS.md、docs/README.md、docs/product-requirements.md、docs/engineering-rules.md、SECURITY.md の順で読む。現行の利用者指示を優先する。git status -sb、git rev-parse HEAD、git diff --stat、git diff --cached --stat を取得し、HEAD が進んでいればシンボル名で再照合する。古い SHA に戻さない。
2. 設計時点で ui/build.mjs、ui/index.html、ui/package{,-lock}.json、ui/src/{main.ts,markdown.ts,page.html,workspace.css} は既に変更中。.playwright-mcp/ と site/.vitepress/ も利用者側のもの。既存差分を一括整形、破棄、退避、コミットしない。作業開始時の UI ソースと生成物のハッシュを記録。再生成直前に並行変更を再確認し、出力は一旦一時ファイルに作る。該当箇所が競合したら他の独立項目を進める。
3. 作業順は A → B → C → D → E → F → G → H。B の UI 取得だけが止まった場合、C の状態機械と E〜G は進められる。C と D は一体で切り替える。認証方式が片側しか動かないコミットを配布しない。
4. ソースから発見した問題は先に失敗する回帰テストで確認する。既存の成功条件を削らない。Rust が権限・認証・上限を強制し、Python は試験専用。core の要求、Lua ポリシー、モデル、承認既定、親子権限、既存 Config::to_json の既定値は変更しない。Web の追加は Full に閉じる。直接起動の hermetic を維持。
5. 今回はコードとローカル検証まで。実トークン・実アカウント・実モデル不要。公開、タグ作成、リモート設定変更、実機変更、実ユーザーへのインストールは作業範囲外。既存の評価証跡・登録済み採点器・過去結果は不変。既存の非公開情報を表示・転記しない。

## A　権限表と回帰仕様を揃える

- [ ] A1　README.md の Default permissions 以下、SECURITY.md 冒頭と macOS 節、help.txt、site/ と site/en/ の該当ページを照合。参照元は src/config.rs の Args 初期値・parse、src/spawn.rs の agent_executable、src/task_sandbox.rs の prepare と prepare_workspace。矛盾する現在形を修正し、歴史資料は触らない。
- [ ] A2　tests/cli.rs と src/config.rs の既存ケースを活用し、暗黙値、明示指定、子の上限、read-only/no-exec、Linux の実効値、macOS の境界利用不可時の拒否をテスト。OS 固有の確認は該当 OS 上でのみ合格扱い。ヘルプの列挙と実装の定数を別々に検査する。

|操作・設定|利用者への説明|
|---|---|
|通常の TUI、-p、RPC、Web|既定は hermetic。承認待ちの有無はアクセスレベルとは独立。Full ビルドや preset full は full 権限を意味しない|
|workspace|macOS は専用境界。Linux は hermetic に制限。子・daemon 等の選択制約も残す|
|明示した full|コマンドが本人権限でファイルとネットワークを使える。ファイルツール固有の拒否とは別|
|read-only / no-exec|両方ともコマンド禁止。no-exec だけではファイルの書き込み禁止にならない|
|秘密|親で管理。macOS の共有 /tmp に鍵を置かない。環境変数除去だけで同一ユーザーを完全隔離できるとは書かない|

## B　依存と UI ビルドを再現可能にする

- [ ] B1　Cargo.toml に推移依存を直書きせず、現行ロックを確認して該当分だけ次を実施。既に修正版なら下げない。互換制約がある場合は cargo tree -i で直上を特定し、その範囲だけ更新。変更前後のロック差分と新規機能を確認する。

```sh
cargo update -p serde_json --precise 1.0.157
cargo update -p url --precise 2.5.9
cargo update -p cookie --precise 0.18.3
cargo tree --locked --all-features -e features
```

下限の根拠は RUSTSEC-2026-0649、0650、0659、0592、0594。新しい勧告があれば互換な修正版を優先。監査結果の別名は統合。修正前に raw_value と cookie/private が無効でも更新する。RustSec または OSV で再照会し、通信失敗をゼロ件扱いしない。

- [ ] B2　ui/package.json と ui/package-lock.json の plggstrap が設計時点の作業ツリーで一時 tarball を指す。HEAD の 0.7.0 への機械的な巻き戻しは禁止。利用中の export が揃う公開 0.7.1 または互換パッチ版を検証し、完全な版に固定する。入手不能なら既存差分を維持し、未公開の依存元を勝手に公開・同梱しない。既存環境で可能な検証とクリーン取得の成否を分ける。
- [ ] B3　ロック検査は npm が実際に解決する packages の resolved、integrity、ルート依存を対象とする。絶対パス、一時 file:、未承認の外部参照は拒否する。第三者パッケージの単なる開発メタデータと区別。空の一時ディレクトリに必要な UI ソースだけをコピーし npm ci、npm run tsc、node build.mjs <一時出力>。ui/index.html とバイト比較。既存の 256 KiB 上限と eval/test_native_web.py の EmbeddedWebPageTests を維持。圧縮対象を増やす前に未使用の旧トークン処理を削る。site でも npm ci と npm audit を独立に行う。

## C　Web 認証のサーバー仕様

### C1　採用する方式と変更点

- [ ] 現状は src/web.rs の run が起動 URL と各要求の t クエリに同じ鍵を使う。変更後は **起動リンクのフラグメント → 交換 → タブ単位の Authorization ヘッダー**。Cookie は使わない。同一ホストの他ポートに暗黙送信しないため。静的シェルだけを未認証で返し、業務データは一切埋め込まない。旧 t は空でも拒否。旧クエリ互換の並行受付期間を設けない。
- [ ] 通常は 1 オリジンにつき 1 つの使い切りリンクを発行。未使用の有効期間は起動から 5 分。loopback と --web-origin または --tailnet は別の鍵にする。二つの入口は同じ操作上限に従う。新規タブ用には認証済み画面から同一オリジンのリンクを再発行可能にする。全リンクが失効し全タブを失った場合は Web を再起動。再起動の影響を案内しジョブを勝手に止めない。
- [ ] **明示的例外**　--web-keep-url は再起動後も使えるブックマークという用途を維持。この場合だけ再利用可能な長期鍵を使う。新しい保存名は web-entry-v2-local と web-entry-v2-external。外部側は正規化済み origin も記録し、変更時は鍵を更新。固定ポートが必要なことも記載。旧 web-capability は読まない・移行しない・削除しない。旧 URL は一度だけ再登録が必要。新しい永続鍵も認証済みセッションも API の一覧やログに出さない。既存 state の private_file / write_private 経由で所有者専用、欠落時だけ生成。破損、権限・読み取りエラーは起動失敗。保持なしでは永続鍵を開かない。再起動でセッションは常に失効。保持鍵の失効手順は停止→対象の新ファイルだけを削除→再起動。ログアウトだけでは保持リンクを無効にしない。
- [ ] 起動リンク例は `http://127.0.0.1:PORT/#hrns=HEX`。通常の stdout は `hrns UI: http://127.0.0.1:PORT/` 等の秘密なしの行。リンクは対話時に端末である stderr にだけ一度表示する。非対話時は下記 FD を必須とし、プロキシ・queue 等の起動より前に明瞭に拒否する。TTY 記録と保持リンクのブラウザ同期は残存リスク。URL が履歴に絶対残らないとは約束しない。
- [ ] 新しい Full CLI 引数 `--web-link-fd N` は src/config.rs の --config-fd の十進解析に合わせる。--web 時だけ、重複不可、3 以上、他の予約 FD と衝突不可。親側で起動直後に書き込み可能なパイプであることを確認。子起動前に close-on-exec と所有権を確定し、子用引数や設定へ複製しない。既存 FD 管理を照合し二重 close 不可。通常ファイルや端末を拒否。指定時は TTY にも出さない。起動完了時に改行付き JSON 1 行 `{"local":"…","external":null}` を上限付きの非ブロッキング書き込みで渡して閉じる。失敗時は秘密を含めず、起動済みサービスの終了経路を通る。リンク受け渡しに環境変数、通常ファイル、プロセス引数を追加しない。

### C2　状態と関数

- [ ] src/web/auth.rs を新設し src/web.rs から mod auth。既存の単一 accept ループで 1 個だけ所有。共有グローバル、追加サービス、非同期ランタイム不要。以下は型の意図。実装は crate::error の既存規約を使う。

```rust
enum Audience { Local, External }
struct Entry { audience: Audience, digest: [u8; 32], expires: Option<Instant> }
struct Session { audience: Audience, digest: [u8; 32], expires: Instant }
struct WebAuth { entries: Vec<Entry>, sessions: Vec<Session>, instance: String }
// exchange(audience, key, now) -> issued session or Denied / Capacity
// authorize(audience, bearer, now) -> session identity or Denied
// issue_link(audience, now) -> new one-time entry
// revoke(session_identity), prune(now)
```

秘密は既存 crate::execution_journal::owner() の 32 バイト乱数・64 桁小文字 hex。失敗時に代替乱数を使わない。入力長と文字を先に検査。保存用の平文が必要な時以外は sha2 のダイジェストのみ保持。秘密型には Debug や無差別 Serialize を付けない。instance は起動ごとに新規の公開識別子で、認証には使わない。時刻は Instant を引数で注入し now >= expires で無効。セッション絶対期限 12 時間、ポーリングによる延長なし。全体 16 件、未使用の一時リンクは各入口 1 件まで。再発行は同じ入口の一時リンクだけ置換。永続鍵とは別枠。

交換は期限切れ除去、入口・鍵照合、容量確認、乱数生成、セッション追加と一時鍵消費の順。満杯時は既存セッションを追い出さず一時鍵を温存。無効な交換で正規リンクを失効させない。レスポンス書き込み失敗でも消費を巻き戻さない。セッションを runner の会話 ID と混同しない。ログアウトは当該セッションだけを削除し、実行ジョブや他タブに副作用を与えない。

### C3　HTTP 契約

- [ ] read_request の既存サイズ・重複・タイムアウト制限は維持。run の request 判定を一か所に寄せる。先に Host を実待受または登録済みの外部 host と完全一致させる。転送ヘッダーで上書きしない。Origin があればその Host の期待値だけ許可。すべての POST は Origin 必須、null 不可。CORS は付与しない。t 拒否を例外ルートより前に置く。クエリ解析・認証の失敗にリクエスト文字列や入力値を含めない。

|パス|許可と入出力|
|---|---|
|GET /、GET /favicon.svg|既知 Host の静的内容のみ。/ は x の画面遷移を維持。秘密・ルート・アカウント・状態は HTML に含めない|
|GET /mcp-app?id=…|既存の個別 view ID と respond_app の独立 CSP の例外だけ維持。親の鍵も認証済み fetch も渡さない|
|GET /api/auth/instance|公開。返すのは {"instance":"…"} だけ。no-store|
|POST /api/auth/exchange|Content-Type application/json、最大 256 バイト、重複・未知キーを拒否する構造体 {"key":"…"}。成功 200 {"bearer":"…","expires_in":43200}|
|POST /api/auth/link|有効な Bearer と空 JSON オブジェクト。200 {"url":"…","expires_in":300}。Host から確定した同一入口だけ。永続鍵を返さない|
|POST /api/auth/logout|有効な Bearer と空 JSON オブジェクト。200 {"ok":true}。以後は同じ Bearer を拒否|
|その他すべて|Authorization: Bearer HEX が必要。computer_get、画像、/api/live、route、キュー、ファイル、ブラウザ、ログイン等を必ず共通判定の後に置く。既存 via_proxy 制限も残す|

認証拒否は一律 403 と固定 JSON、形式不正は 400、正しい鍵で満杯のとき 429。既存 write_response の reason 対応も追加。認証ルートはメソッドの取り違えや余分なクエリを拒否。全応答で no-store、no-referrer、nosniff を維持。API 失敗時にジョブ登録や対象ファイル読み込みへ進まない。既存の非同期 live 応答を同期ブロックに戻さない。

## D　ブラウザ・CSP・試験ドライバーを同時移行

- [ ] D1　ui/src/page.html の最初の同期スクリプトで location.hash の hrns だけを読み、非同期処理や外部読み込みの前に history.replaceState で除去。x とそのエンコードは保つ。既存の favicon 処理は公開 /favicon.svg に変更。ui/build.mjs の展開スクリプトは初期認証の Promise 完了まで page、app を起動しない。秘密を DOM、window の公開プロパティ、console、localStorage、IndexedDB、例外に入れない。リンク再発行は利用者操作時だけクリップボードへ渡し、失敗時にも文字列を出力しない。
- [ ] D2　同一タブのリロード用に sessionStorage の専用キーへ instance と bearer だけを保存。起動時に公開 instance を取得し、不一致なら破棄。初期認証の instance と交換応答の発行元が同じ起動であることを確認し、アクセス制御は必ずサーバーで行う。新しいフラグメントを優先し、失敗時に古い資格へ黙って戻らない。ブラウザが保存を拒む場合はメモリだけで継続。外部リンクは noopener。履歴戻り・BFCache 復元では再検証前に会話を表示しない。ログアウト時は即座に画面を隠し、サーバー失効を要求、クライアント状態を破棄して静的画面へ。通信失敗時はサーバー失効未確認と表示。認証がないときは data-loading のままにせず「起動端末で新しいリンクを開いてください」と表示。
- [ ] D3　page と app から共用する認証付き fetch 関数を 1 つ用意する。固定した同一 origin かつ /api/ 配下だけに Bearer を付ける。redirect は error、credentials は omit、cache は no-store。呼出側による Authorization 上書きを拒否。元の JSON、AbortSignal、タイムアウトは保持。最初の 403 で公開 instance と認証付き GET /api/about を一度だけ直接照合し、認証切れと業務拒否を区別。再帰呼び出し禁止。認証切れならポーリング停止、保留中の取得中断、秘密破棄、再接続表示。書き込みや交換の自動再送禁止。
- [ ] D4　置換先は page.html の api、main.ts の子イベント取得、endpoint、read、詳細取得、POST ヘルパー。trailAddress には画面遷移の x だけを残す。screenshot(record, step) は同期描画関数なので、選択変更時に別途認証 fetch → Blob → object URL を作り、表示状態として渡す。選択世代が違えば破棄。差し替え・画面離脱・失効で revokeObjectURL。再描画ごとに再取得しない。エラー時は既存の日本語表示。MCP iframe は別経路を維持し、親の Bearer を URL や postMessage に入れない。
- [ ] D5　通常 HTML は応答ごとに乱数 nonce を生成。ui/build.mjs が最終 HTML の全静的 script に固定マーカーを 1 属性ずつ付ける。既知テンプレートだけを対象にし、欠落・重複はビルド失敗。src/web.rs で埋め込み PAGE のマーカーだけを応答時に置換し Content-Length を再計算。圧縮内の page、app と reveal は外側の module が document.createElement で生成するため、外側に付けた専用 id の要素の .nonce を読み、追加前に各 script.nonce に設定する。module 内の document.currentScript には依存しない。API データから script を作らない。

通常 HTML の CSP は次を基準にする。画像表示と MCP 埋め込みを確認。style は既存の動的 CSS のため今回だけ現状を維持。応答ごとの nonce は生成物に保存しない。MCP の respond_app と app_csp は独立であり、sandbox に allow-same-origin を足さない。

```text
default-src 'none'; script-src 'nonce-<応答ごとの値>'; style-src 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; font-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'
```

- [ ] D6　eval/test_native_web.py の Server は os.pipe と pass_fds を使い、親の書き込み端を直ちに閉じ、時間制限付きで JSON 1 行を受け取る。HTTP 用は初回だけ交換し、ブラウザ用は必要時に /api/auth/link を発行。server.url は秘密なしの基底、open_ui(page, trail) は x をフラグメントより前に置き、遷移後に消えたことを確認する。アサーション差分・失敗時の例外・トレースに鍵を出さない。既存の生 HTTP 分割読み込み、Host/Origin、保持、プロキシ、偽鍵、favicon のテストは新契約と同等以上の拒否検査に移す。静的公開内容の無秘密性と保護 API の拒否を両方検証。
- [ ] D7　eval/test_native_web*.py の page.goto、URL 期待値、parse_qs、server.token、API 直呼びを全検索。eval/run_native_web_queue.py の通信部も移行。eval/grade_selfhost_queue_lock_wait.py 等の凍結済み採点器は編集しない。旧通信契約のまま使用不可となるものを列挙し、必要な現行確認は新しい非採点のオフラインテストに切り出す。live 系を実行しない。
- [ ] D8　help.txt、ui/README.md、SECURITY.md、site/{ops,en/ops}/web.md に CLI、5 分、12 時間、16 件、再発行、ログアウト、保持鍵更新、旧 URL 廃止、プロキシの Host 維持・Authorization 転送・ヘッダーと本文の秘匿、録画への注意を反映。

### C・D の合格表

|試験層|必須結果|
|---|---|
|Rust 単体|期限直前だけ有効、期限一致は拒否。二重交換は一度だけ成功。別入口、誤鍵、満杯、失効、再発行、保持鍵破損、乱数失敗を確認。実時間の sleep 不要|
|HTTP|旧 t、欠落・重複認証、不正 Host、異なる Origin、Origin なし POST、形式違反を拒否。拒否前後でジョブ・書き込みが増えない。live と画像も検査|
|起動|FD 不正なら副作用前に終了。通常出力・非対話 stderr・HTTP 要求ターゲットに試験鍵なし。外部入口でローカル鍵を拒否。再起動時に旧セッション拒否|
|ブラウザ|初回、リロード、戻る、別タブ、ログアウト、リンク期限、保持、子イベント、画像、キュー、MCP、プロキシ制約を検証。制御下の通常ページで CSP 違反ゼロ。2 応答で nonce が異なる|
|リソース|通常画面の生成物 256 KiB 以下。16 件超過で既存ログインを維持。連続再描画で Blob が増えない。テストの証跡に秘密を保存しない|

## E　GitHub Actions の信頼境界

- [ ] E1　.github/workflows/tiers.yml を push、pull_request に加え workflow_call 可能にする。release.yml から同一コミットのローカル workflow として呼び、release build はそれに needs で依存させる。タグ push で二重実行なら通常 tiers 側の push だけ tags-ignore を設定。既存 Linux の三構成と環境条件を保持。ローカルの Cargo 試験は直列。リリースの既存タグと Cargo.toml 版の一致検査を残す。
- [ ] E2　トップは contents: read。checkout の persist-credentials は false。全外部 uses は配布元リポジトリでタグの参照先コミットを確認した 40 桁 SHA と版コメントにする。架空の SHA を入れない。Dependabot の github-actions 週次更新を追加。PR のコードを pull_request_target や書き込み権限付きで実行しない。
- [ ] E3　release の流れは tiers → build(matrix) → attest → publish。build は読み取りのみ。既存の二つの asset 名と --locked、Full help 検査を維持。attest は checkout せず期待する二つの artifact を名指しで取得し、通常ファイル・非リンク・余分なファイルなしを確認。対象バイナリそれぞれに GitHub のビルド来歴を発行。必要な id-token: write と attestations: write はこのジョブのみ。publish は contents: write と必要な読み取りだけ。元の二ファイルを再取得し来歴を検証後、明示的なファイル名で SHA256SUMS 作成、gh release create --verify-tag。ダウンロードしたバイナリを権限付きジョブで実行しない。
- [ ] E4　新規 security.yml は PR、既定ブランチ push、週次、手動。RustSec 監査、ui と site の npm audit、UI 再生成比較、秘密検査を独立ジョブにする。リリースも workflow_call で同じ必須検査を通す。既知未修正の Rust 脆弱性と npm high 以上は失敗。中以下は報告。例外は ID・理由・期限・担当を明示し期限切れは失敗。取得エラーを握り潰さない。秘密検査は固定版の Gitleaks 等を値の完全マスクで使用し PR 差分と週次全履歴を分ける。eval/evidence を丸ごと除外しない。テスト用鍵はレビュー済みの個別検出に限定。値や生ログを artifact に保存しない。
- [ ] E5　actionlint と静的テストで権限、完全 SHA、needs の依存、checkout 認証非保持、公開対象名、未検証時の終了を検査。ホスト側のタグ保護や証明機能の利用可否はリポジトリ外の確認事項。未確認なら稼働済みと報告しない。

## F　インストーラの検証と移行

- [ ] F1　install.sh の既存 OS/CPU 分岐、同一ファイルシステム内の mktemp、trap、hrns.prev を維持。信頼元は qmu/hrns と .github/workflows/release.yml に固定。gh、curl、ハッシュツールの可用性を置換前に確認。latest を一度だけタグへ解決して厳密な vX.Y.Z を確認し、以降は同一タグの HTTPS 資産を使用。HRNS_RELEASE_URL を残す場合もダウンロード元だけに作用させ、信頼元や検証を変えない。curl は初回と転送先とも HTTPS に限定。
- [ ] F2　対象名と厳密に一致する 64 桁 SHA-256 の行がちょうど一件あることを確認。対象ファイル自身の計算値と比較。その後 gh attestation verify でファイル、--repo qmu/hrns、--signer-workflow qmu/hrns/.github/workflows/release.yml、--source-ref refs/tags/対象タグ を拘束する。使用版の gh help でオプション対応を確認し、非対応・未署名・オフライン時は置換前に失敗。検証の無効化スイッチは設けない。
- [ ] F3　検証後に stage 内で chmod、--version と --help を確認。旧バイナリの退避も一旦 stage 内に作り、成功後に移動。インストール先と退避先のリンク・非通常ファイルを拒否。検証失敗時は既存二ファイルのハッシュ不変。scripts/install_full.sh のローカルビルド手順とは分離。
- [ ] F4　移行は二段階。最初に証明付きリリースを作れる CI を準備し、最初の対応タグが実在するまで新インストーラを既定取得経路に公開しない。未署名の既存 latest では失敗するため、README と site/{guide,en/guide}/install.md に検証済み固定リビジョンから取得する手順、gh 要件、ローカルソースビルド手順を記載。main の可変スクリプトを無検証で直接シェルに渡す推奨例を削除。今回の作業で公開はしない。
- [ ] F5　eval/test_native_install.py に一時 HOME、隔離 PATH、ローカルのダミー gh/curl を用意。成功、同一版、別 CPU、重複チェックサム、不一致、証明失敗、別タグ、gh 不在、通信失敗、旧版保存、シンボリックリンク拒否を検査。ダミーは引数が想定と違えば失敗させる。実際の証明検証とは別の結果として報告する。

## G　コンテナと運用

- [ ] G1　Dockerfile と .dockerignore を対で修正。build.rs を明示的に COPY。Git のないビルドでは既存の unknown を許容し、.git は渡さない。各 feature で有効な include_str! / include_bytes! の相対パスを確認。特に src/runtime.rs の recipes、src/daemon/goal.rs の examples、src/docker_executor.rs の seccomp を構成ごとに確認し必要なファイルだけを許可する。COPY . . は使わない。
- [ ] G2　lua/classic_prompt.lua と lua/read_many.lua の古い cp が残る。現行のロード元と /opt/hrns/lua 参照を検索し、必要な実在ファイルの明示リストに更新。空ファイルで埋めない。埋め込み済みでも公開済みの実行時パスを無断削除しない。固定 digest、非 root、scratch と coding を維持。
- [ ] G3　eval/test_native_container.py で入力存在と許可リストを検査。Docker が使える隔離ランナーで standard-http、standard-broker、minimum-http、minimum-broker × runtime、coding の 8 通りをビルド。inspect で 65532:65532 を確認し、ネットワークなし、read-only、cap-drop ALL、no-new-privileges、制限付き一時領域、PID・メモリ上限で --help と既存のモデル不要な起動確認。実 HOME、鍵、Docker socket はマウントしない。イメージ監査は固定版の検査器で実施。scratch の OS パッケージが少ないことを Rust 依存監査の代替にしない。ローカルで実行不能なら CI 定義を残し未実施とする。
- [ ] G4　状態領域と作業領域の容量管理を運用文書で分ける。src/storage.rs の既存上限は変えず、デプロイ側の専用ボリューム上限、異常終了後の残存プロセス確認、ユーザー分離を記載。ホスト全体の制限や Pi 設定を変更しない。SSH、MCP、OAuth、Lua の全面再設計は別件。今回触る境界の回帰だけを実施する。

## H　最終確認と引き渡し

- [ ] H1　修正中は該当テストを先に実行し、最後のソース変更後に以下を順番に実行する。共有 target の Cargo 実行を重ねない。失敗時は原因を修正して影響範囲を再実行。テスト対象がゼロ、skip、依存不足は合格にしない。Linux は docs/README.md の事前条件を適用。テスト環境に実資格情報を渡さない。

```sh
git diff --check
(cd ui && npm run tsc)
cargo test --locked --no-default-features
cargo test --locked
cargo test --locked --all-features
cargo build --locked --all-features --bin hrns
target/debug/hrns --help | grep -F 'interactive interface'
# Playwright の Chromium が導入済みなら実行ファイルを自動取得。未導入時は既存 Chrome を指定する。
if [ -z "$HRNS_WEB_BROWSER" ]; then
  HRNS_WEB_BROWSER=$(python3 -c 'from playwright.sync_api import sync_playwright
with sync_playwright() as pw: print(pw.chromium.executable_path)')
fi
export HRNS_WEB_BROWSER
test -x "$HRNS_WEB_BROWSER" && HRNS_WEB_BIN="$PWD/target/debug/hrns" python3 -m unittest discover -s eval -p 'test_native_web*.py'
python3 -m unittest discover -s eval -p 'test_native_install.py'
python3 -m unittest discover -s eval -p 'test_native_container.py'
git status --short
git rev-parse HEAD
shasum -a 256 "$HOME/.local/bin/hrns"
```

- [ ] H2　HRNS_WEB_BROWSER が取得できないときも HTTP 試験は環境変数を外して実行し、ブラウザ分だけ未確認にする。別途 B の空ディレクトリ再生成、依存監査、E の CI 検証、C・D のブラウザ試験、G の実イメージ試験を確認。既存 eval スクリプトが独自の引数や環境を要求する場合はその定義に従う。競合・未追跡・一時領域・残存サーバーを確認し、自分で起動したものだけを片付ける。
- [ ] H3　新規の短い完了記録を docs/ に作る。各 ID について変更ファイル、確認コマンド、確認できた事実、残課題を 1 行ずつ残す。既存記録は上書きしない。報告の冒頭には利用者の操作差分、旧 URL と非対話起動の移行、未実施の外部検証を置く。HEAD、インストール済み SHA-256、比較バイナリは別記。インストールしていなければ手元の hrns の挙動は変わっていないと明記する。

### 最後の判断基準

- 実装完了と配布可能を区別する。秘密が通常ログに残る、未認証 API が通る、旧クエリが通る、署名検査を迂回できる、既存 UI 差分を失う、三構成のいずれかが壊れる場合は完了扱いにしない。
- 配布にはテスト済み同一 SHA、実際の来歴検証、両 CPU 資産、保護タグ、実環境のプロキシ設定を別途確認する。ローカル試験だけで配布済みとしない。
- 切り戻しは変更単位で行う。C と D は対で戻す。旧 Web 版に戻す前に外部公開を止め、旧永続鍵の再利用リスクを知らせる。既存秘密ファイルは自動削除しない。配布検証が使えないときは公開を停止し、検証を省略しない。

### 実装時の一次資料

[GitHub Actions の安全な利用](https://docs.github.com/en/actions/reference/security/secure-use)／[actions/attest](https://github.com/actions/attest)／[gh attestation verify の引数](https://cli.github.com/manual/gh_attestation_verify)／[MDN の script-src](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/script-src)。依存勧告の詳細は [RustSec](https://rustsec.org/advisories/) で上記 ID を照合する。
