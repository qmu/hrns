# hrns セキュリティ診断　2026-12-13

対象は HEAD `0087d22065d874d5f511b67ad0f21d09209e3658` と調査時の作業ツリー。UI の未コミット変更は別記した。信頼する単一運用者が使い、モデル出力・作業対象・外部応答を信頼しない前提で評価した。

**当面の運用**　閲覧だけなら `hrns --access hermetic --read-only -p "構成を説明して"` のように権限を明示する。Web の起動ログを共有せず、プロキシでクエリを記録しない。公開環境や相互に信頼しない利用者の共用環境への投入を承認できる材料はない。特に full は利用者本人の権限で実行し、ファイルツールの制限だけではシェルから秘密を保護できない。

同一条件での改修前後の比較は行っていない。以下は対処の優先順で、侵害の発生や悪用可能性を確認したという意味ではない。

## 最優先　Web を共有する前、次のリリース前

### 1　Web の操作権限がログに残り得る

[src/web.rs](../src/web.rs) 1611–1623、1667–1672、1690–1708 と [SECURITY.md](../SECURITY.md) 97–112。起動時に認証用 URL を出力し、要求のクエリで照合する。Host と Origin の検査、no-store、no-referrer は有用だが、端末の収集ログやプロキシの要求記録には別の対策が要る。URL 保持を選ぶと再起動をまたぐ。full で実行と書き込みが有効なら URL 所持者は OS コマンドも実行できる。実環境のログ流出は未確認。

- 短命・一度限りの初期認証から、サーバー側で失効可能なセッションへ移行する。初期値を通常ログに出さず、URL フラグメント等から交換後に履歴を消す。Cookie 化する場合は HttpOnly、SameSite、HTTPS 時の Secure、更新操作の Origin・CSRF 検査を併用する。
- 受入条件はダミー値が通常ログ・要求 URL・履歴に残らず、交換済み・期限切れ・失効済みの値で再認証できないこと。保持オプションでもローテーションを確認する。
- 追加対策として同ファイル 191 の通常画面の CSP から script-src の unsafe-inline を外す。ui/src/page.html のスクリプトを外部化するかハッシュを付ける。別のアプリ用 CSP と区別してブラウザ回帰を行う。現状の設定だけで XSS 成立とは判断しない。[MDN の CSP 解説](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CSP)

### 2　配布物を作る権限と公開する権限を分ける

[release.yml](../.github/workflows/release.yml) の contents: write はビルドにも適用される。両ワークフローの Actions はメジャータグ参照で、[tiers.yml](../.github/workflows/tiers.yml) に明示的な権限指定がない。公開ジョブは build にだけ依存し、同一コミットの三構成テスト成功をこの定義内では要求しない。外部のタグ保護設定は未確認。

[install.sh](../install.sh) は同じリリースから SHA256SUMS も取得する。破損検知には役立つが、両方の差し替えに対する独立した検証にならない。インストーラ自体も main から取得する例になっている。

- 既定を contents: read とし、公開ジョブだけに書き込みを付与する。checkout の persist-credentials を無効化し、Actions をレビューした完全なコミット SHA に固定する。更新は定期 PR で管理する。[GitHub の安全な利用指針](https://docs.github.com/en/actions/reference/security/secure-use)
- 公開を同一 SHA のテスト成功に連動させ、保護タグと署名付き来歴を導入する。検証器の信頼元を別途固定し、期待したリポジトリ・ワークフロー・タグ・ダイジェストに一致した場合のみ置換する。[GitHub の成果物証明](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations)
- 受入条件はビルドに公開権限がなく、テスト失敗で公開されず、検証失敗時に既存バイナリが残ること。

### 3　権限の説明を統一する

[README.md](../README.md) 202–204 は既定を full とし、ローカルコマンドの隔離も一律に説明している。[src/config.rs](../src/config.rs) 168、1783 と help.txt 69 の既定は hermetic。[SECURITY.md](../SECURITY.md) は workspace を拒否すると書くが、[src/task_sandbox.rs](../src/task_sandbox.rs) 77、198、264 では macOS 専用処理と Linux の hermetic への切り替えがある。macOS での読み取り範囲の違いは重要。

承認の有無、ビルド構成、実行権限を別々に記載する。full の環境・ネットワーク・秘密ファイルへのアクセス、macOS の共有 /tmp 例外も併記する。OS ごとに実効権限とヘルプ・診断表示を照合する。製品既定の変更は提案に含めない。

## 次の依存更新で対処

Cargo.lock の registry 由来 157 件を OSV に名前とバージョンで照会し、同一勧告の別名を統合した。ローカル macOS の三構成で cargo tree --locked --offline -e features を確認した。下表は勧告上の修正下限である。

|対象|勧告と影響条件|判断・更新先|
|---|---|---|
|serde_json 1.0.154|[0649](https://osv.dev/vulnerability/RUSTSEC-2026-0649) と [0650](https://osv.dev/vulnerability/RUSTSEC-2026-0650) は RawValue 関連。[0659](https://osv.dev/vulnerability/RUSTSEC-2026-0659) は bool キーのマップへの直接変換|三構成で raw_value は無効。製品 src の直接の bool キー型は検索で未検出。型別名・推移依存は未確定。全構成で使うため 1.0.157 以上へ|
|url 2.5.8|[0592](https://osv.dev/vulnerability/RUSTSEC-2026-0592) は Url::origin の再帰による停止|Full の ureq と cookie_store 経由。推移依存内での到達性未確認。2.5.9 以上へ|
|cookie 0.18.2|[0594](https://osv.dev/vulnerability/RUSTSEC-2026-0594) は fork 後の暗号化 Cookie。GHSA-8wcq-xq25-7fhm と同一|Full の cookie_store 経由。private 機能は無効。0.18.3 以上へ|

更新は対象を絞り、ロック差分と有効機能を確認する。受入条件は再照会で上記該当が消え、三構成の全テストが順番に通ること。定期 CI に RustSec と npm の監査を加え、照会失敗は未確認として扱う。例外には根拠と失効日を付ける。

ui と site の作業ツリーで npm audit --ignore-scripts は既知勧告を報告しなかった。**未コミットの UI 限定**で ui/package.json とロックが plggstrap の一時ディレクトリ内 tarball を参照する。integrity はあるが、他環境での再取得を保証しない。HEAD は 0.7.0。マージ前に取得可能な固定版へ移し、空の環境で npm ci とビルドを行い、組み込み ui/index.html と一致させる。

## 展開前の確認事項

- **コンテナ**　[Dockerfile](../Dockerfile) はダイジェスト固定、非 root、[.dockerignore](../.dockerignore) は許可リスト。一方で COPY 対象に build.rs がなく、src/config.rs が使う HRNS_COMMIT の生成経路が欠ける。cp 対象の lua/classic_prompt.lua と lua/read_many.lua も存在しない。静的な入力照合で、イメージビルドは未実施。現行構成に合わせ、全プロファイルでビルド・非 root 起動・読み取り専用ルート・容量制限・イメージ監査を CI 化する。
- **親子・保存領域**　[src/spawn.rs](../src/spawn.rs) の権限比較、[src/storage.rs](../src/storage.rs) の容量制限・共有権限拒否テストを確認。子への秘密非継承や、異常終了時の後処理までの保証は別途必要。OS 別にダミー秘密を使って親子・外部実行サービス・ログ・成果物の境界を確認し、状態保存とワークスペース全体に別々の容量上限を設ける。信頼しないジョブは OS ユーザーと実行環境を分ける。
- **秘密管理**　HEAD の追跡テキストを秘密鍵ヘッダと一部のクラウド・API トークン形式で簡易照合。該当は S3 テスト用の例と証明書テストの鍵ヘッダ。実運用鍵の混入を示す証拠は得ていない。値の有効性は検証していない。.env は ignore 対象。履歴・バイナリ・未追跡データは保証外。評価証跡も含めた履歴スキャンと差分検査を伏字出力で導入し、テスト例外は個別に限定する。

## 確認範囲と限界

既存の子権限比較テストは三構成で通過。CLI の平文資格情報拒否・資格情報ファイル制限・権限指定の対象テストは Standard と Full で通過し、Minimum では対象なし。これは限定的な回帰確認である。全テスト、侵入試験、全コードの逐行監査、実モデル、Linux・Pi 実機、配備済みプロキシ、外部サービス、GitHub 管理設定は未検証。SSH・MCP・OAuth・Lua 拡張と分散実行は個別の端から端までの監査が残る。

インストール済み hrns は 0.1.0 (aa43f8961+changes)、SHA-256 は `b7028a9ed9b074f731fe513e0305c563bd70ed0abaacc488a7b85914ce08e847`。対象 HEAD とは異なるため、本評価をそのまま適用できない。比較バイナリなし。製品・インストールの変更なし。
