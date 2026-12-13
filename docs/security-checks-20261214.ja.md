# セキュリティ追加確認（2026-12-14）

対象は v0.1.2 のソース `eecfedc9607daa3ddb4b809f696b58939223bfbf`。製品コードと利用者のインストール先は変更していない。

## 旧 OAuth 証跡

`eval/evidence/native-oauth-refresh.json` と `eval/evidence/native-broker-recovery.json` の
`source_sha256` にある `src/control/oauth.rs` は同一の SHA-256
`85d605944389508a6d73978468e6660686124fe2ad9a90b4d5139a0f7f64f598` を指す。
記録日時は日本時間 2026-10-21 06:13 と 06:29。初回コミット `109b9ac7c`（同日 19:54）の
同ファイルは `81da4c0f9220c6d71e8abcb00ebc40962925496209fb723003769bc16d91e17e`。

現行履歴の同パスを git rev-list --objects --all で列挙し、git cat-file で取得した内容を再計算した。
退避済み hrns-old-history-branches-20261213.bundle も独立した一時リポジトリで展開し、
全 70,415 blob の SHA-256 を照合した。一致は 0 件。元のファイルが見つかるまで両件の一致は未確認。
証跡の書き換え、検査除外の追加は行っていない。

## 現行 OAuth の回帰試験

`HRNS_SECRET_BIN` に Full 検証バイナリ（89e340fa5、SHA-256
`3f4ab76d642d8245c4e3e9305934c25cc680b034dc8860ee028086bbb0fe9f86`）を指定。
同コミットから v0.1.2 まで src の差分なし。
`eval/test_native_oauth_refresh.py` の NativeOAuthTests 自身が定義する 14 件のうち
初回は 12 件成功、1 件失敗、1 件エラー。run_pipeline と broker_authenticate が未登録だった。
該当する試験だけで +pipeline と +broker をそれぞれ指定し、判定条件を保って 14 件成功。
ローカル TLS と模擬応答による回帰試験であり、旧証跡の同一性や実モデルの能力は判定しない。

## HTTPS

上記 Full と Apache 2.4.67 を一時ディレクトリで起動。127.0.0.1 限定で ProxyPreserveHost On、
ProxyPass で Web へ転送し、localhost の一時証明書をクライアントで明示的に信頼した。
最初の起動は mutex の保存先権限で失敗し、保存先を一時領域に変更した。
Homebrew Python 3.15 では TLS ハンドシェイク時に Apache 側で parse tlsext エラー。
macOS の /usr/bin/python3 で次の 8 応答を確認した。

|操作|HTTP|
|---|---|
|認証なし、ローカル用セッションで外部 API を取得|各 403|
|異なる Origin、正規 Origin、同じリンクの再交換|403、200、403|
|外部セッションで API 取得、ログアウト、再取得|200、200、403|

実配備先は未確認。Pi は確認時点で hrns プロセスなし、Tailscale Serve 設定なし。サービス設定は変更していない。

## 公開配布物の受入確認

[リリース実行](https://github.com/qmu/hrns/actions/runs/49127509547) は公開まで成功。
[公開版](https://github.com/qmu/hrns/releases/tag/v0.1.2) を gh release download で改めて取得し、
SHA256SUMS と各ファイルの計算値の一致を確認。gh 2.107.0 で両方とも次の検証に成功した。

```sh
for asset in hrns-macos-arm64 hrns-linux-arm64; do
  gh attestation verify "$asset" --hostname github.com --repo qmu/hrns \
    --signer-workflow qmu/hrns/.github/workflows/release.yml \
    --source-ref refs/tags/v0.1.2 --source-digest eecfedc9607daa3ddb4b809f696b58939223bfbf || exit 1
done
```

|資産|SHA-256|
|---|---|
|hrns-macos-arm64|`51112f3428a8a6dc85832eb19a286d804827c086192466cf8b782fd3f3afdc08`|
|hrns-linux-arm64|`15932fd4c46a8aed83c3804f7d7c8ab8a396808f0f11584ad36df4b7104acd11`|

macOS では HRNS_INSTALL_DIR を一時領域に限定して sh install.sh を実行。
導入先が検証済みバイナリと同一で、旧ファイルが hrns.prev にそのまま保存されたことを cmp で確認した。
導入した公開版で上記 OAuth 14 件と Apache 経由 8 件を再確認し、全件成功。
Linux 版は Pi の一時領域へ転送後に sha256sum -c で再照合し、起動後に削除した。
両 OS で --version は hrns 0.1.2 (eecfedc96)、--help に interactive interface を確認。
Pi では gh がなく install.sh 自体は実行していない。

## 実機での追加確認

公開 Linux 版を再取得し、来歴と上記 SHA-256 を確認。Pi でも実行前に同じハッシュを照合した。
初回の起動でリンクを取得できず、空の作業ディレクトリを HOME から分離し、空の応答フィクスチャを指定して再実行した。
Pi の一時領域で hrns --web --web-origin を起動し、Mac の Apache から SSH ローカル転送で
Pi のループバックに接続した。ローカル用リンクの交換に成功し、HTTPS 経由の上表 8 件もすべて期待値と一致した。
終了後の Pi で hrns プロセス数は 0、Tailscale Serve は設定なし。恒常運用中のプロキシや Tailscale Serve 固有の挙動は未検証。

Mac で別途更新されていたインストール済み hrns 0.1.2 (eecfedc96) の SHA-256 は
`e9028ed2db26bc73dfeb5413e1d5aa1b96968b931c0f2c2f78f9b14474cb0a22`。
公開 macOS 資産とはバイト列が異なる。このバイナリもローカル Apache 経由の同じ 8 件を通過した。

旧 OAuth 原本は、プロジェクトのファイル編集履歴、Mac のプロジェクト用キャッシュ、
Pi の hrns 作業領域にも該当ファイルを確認できなかった。原本照合の保留は継続する。
