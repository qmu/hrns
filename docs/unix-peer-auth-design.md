# Unix ソケットの peer UID 認証設計

状態: 設計提案。対象は [qmu/hrns#51](https://github.com/qmu/hrns/pull/51)。
この文書は実装・OS 実機試験の完了を意味しない。main の
`src/unix_transport.rs` は接続成功後に相手を認証せずストリームを返す。
#51 の実装案は別 PR として扱い、この文書だけでは脆弱性は解消しない。

## 目的と適用範囲

ワーカーから推論ブローカーと隔離実行サービスへの接続を、要求送信前に
カーネルが返す対向 UID で検査する。共通入口は
`src/unix_transport.rs::connect`、呼出元は
`src/responses.rs::broker_complete` と `src/executor.rs::complete`。
前者は会話・ソースの漏えいと偽のモデル応答、後者は argv の漏えいと
偽の実行結果を防ぐ必要がある。別 UID が設定先ソケットを置換する脅威を対象とする。

認証対象はソケットの接続相手であり、実行ファイル、プロセスの現在の資格情報、
上流サービス、コンテナの隔離や `cleanup_confirmed` の真実性の証明ではない。
同一 UID の悪意あるプロセスとホストの特権主体は既存の信頼境界の外である。
サーバー側のクライアント認証、TCP、stdio 経路は本変更の対象外。

## OS API と資格情報の時点

| OS | API | 検査 |
| --- | --- | --- |
| Linux | `getsockopt(fd, SOL_SOCKET, SO_PEERCRED, ...)` | `libc::ucred` の UID。呼出成功と返却長が `size_of::<libc::ucred>()` に等しいことを必須にする |
| macOS | `getpeereid(fd, &mut uid, &mut gid)` | 戻り値 0 の場合だけ実効 UID を採用する。GID は認可に使わない |
| その他 | 本設計では未対応 | 明示的な OS 分岐で `Unsupported` を返す。Linux 以外を一律に macOS とみなさない |

Linux の SO_PEERCRED は接続済み AF_UNIX ストリームに使用でき、
connect/listen 時の資格情報を返す。macOS の接続側が取得するのは、
対向が listen した時点の実効 UID/GID である。対向の accept 完了や
アプリケーションのハンドシェイクを認証の前提にしない。
したがって #51 の「connect 時に記録」という説明は、サーバーが listen 時に
持っていた資格情報との区別が必要。後から権限降下しても過去の値は更新されず、
ソケット FD が別プロセスへ渡されても現在の実行主体を証明しない。
サービスは運用する UID に権限降下してから listen することを推奨する。

取得は接続済み FD に対して行う。パスの所有者や mode を調べるだけの案は、
検査と接続の間の差替えに弱く、接続先の認証には採用しない。
既存の私有ディレクトリ・0600 ソケット・回収時 inode 検査は引き続き必要。

参照（2026-10-24 閲覧）:

- [Linux unix(7): SO_PEERCRED](https://man7.org/linux/man-pages/man7/unix.7.html)
- [Apple getpeereid(3): 時点・戻り値・エラー](https://developer.apple.com/library/archive/documentation/System/Conceptual/ManPages_iPhoneOS/man3/getpeereid.3.html)

## 許可 UID

初期ポリシーは #51 と整合させ、両サービスとも
`peer_uid == worker_euid || peer_uid == 0` とする。
`worker_euid` は認証時の `geteuid()`、比較は `libc::uid_t` のまま行う。
実 UID、ログイン名、GID、ソケットファイルの所有 UID、要求 JSON は代用しない。
root のワーカーでは許可集合は `{0}` に縮退する。無効 UID
（`uid_t` の全ビット 1、Linux の unmapped UID 等）は、許可 UID に一致しない場合は拒否する。全ビット 1 は常に拒否する。
名前解決や unmapped UID の特別な許可扱いをしない。

root を許可する理由は、特権管理者を既に信頼し root 所有資格情報を認める
現行運用との整合である。0600 だから root と同一 UID しか接続相手に
なれない、という推論ではない。ソケット自体が差し替えられることが脅威である。
root サービスに本来不要な権限を付与する指示でもない。
別の非 root サービス UID を使う構成は初期ポリシーで拒否する。

Linux user namespace の UID は受信側名前空間で解釈されるため、コンテナ内の
UID 0 とホスト root を同一視しない。現在の `{euid, 0}` に写像されない
rootless/container 構成は互換性確認が必要であり、失敗時に全 UID 許可へ戻さない。
将来必要なら、親が固定するサービス別 expected UID を別設計で導入する。
モデル・Lua・リポジトリデータから許可 UID を追加できる設定は設けない。

## 接続と fail-closed

実装境界は `peer_uid(&UnixStream) -> io::Result<libc::uid_t>` と
純粋な `trusted_peer(peer, effective) -> bool` に分ける。

1. 現行のパス長、NUL、CLOEXEC、非ブロッキング接続検査を維持する。
2. `connect` が成功した FD を所有したまま peer UID を取得する。
3. 取得成功かつ許可 UID の場合だけストリームを呼出元に返す。
4. 不許可は `PermissionDenied`、取得不能・返却長不正・未対応 OS もエラー。
   初期化した UID が 0 でも取得失敗時には比較しない。FD は RAII で閉じる。

認証完了までフレーム長を含め要求バイトを一切送信しない。取得失敗の
「一時的」判定による素通し、別ソケットへの再接続、認証を省いた再試行、
HTTP/ローカル exec への自動 fallback は行わない。既存の接続失敗・満杯 backlog・
キャンセル・総期限の性質を維持する。
診断は固定の分類だけとし、パス・UID・要求・会話・資格情報を含めない。
この境界では要求未送信なのでサービスへの要求効果はないが、上位層の既存の
試行数課金を取り消す設計にはしない。

## 実装時のテストと受入条件

以下は実装 PR の受入条件であり、この文書追加で実行済みにはしない。

| テスト | 方法と合格条件 |
| --- | --- |
| 許可集合 | 純粋関数で同一 UID、root、第三 UID、euid=0、最大 UID を比較。異 UID が拒否される |
| 本物の peer | Linux と macOS の各実機で私有一時ディレクトリに listener を作り、connect 後 **accept 前** と accept 後に同一 euid を取得できる。socketpair だけでは代用しない |
| 取得失敗 | OS 呼出境界の限定的な注入で syscall 失敗、Linux の短い/長い optlen、未対応 OS を試験。UID 出力が 0 の場合も必ず拒否する |
| 送信前拒否 | 両呼出元を偽 listener に接続し、UID 不一致または取得失敗を注入。accept 側で EOF まで受信し総バイト数 0 を確認、FD が閉じ、ローカル exec/代替 provider が呼ばれない |
| 実際の異 UID | 専用の特権試験環境で子プロセスを別 UID に降下してから listen。接続だけは可能な隔離 fixture の権限にして、connect 成功後に UID 判定で拒否・受信 0 バイトを確認する。root listener の許可も試す |
| 接続先の固定 | 接続後にパスを unlink/rebind しても既存 FD の peer は変わらず、次の接続は新 peer を判定する。別 UID を使えない場合は置換耐性の一部だけの検証と記録する |
| 既存回帰 | 健全な listener、満杯 backlog、切断、期限、キャンセルの既存テストを維持し、broker/executor の正常往復も通す |

異 UID テストはテストランナー全体の UID を変更せず子プロセス内で行い、
必要な権限がなければ明示的に skip する。skip を異 UID 拒否の実証としない。
純粋関数と注入だけではカーネル API の実機検証にはならない。
Linux namespace 越しの配備では同じ fixture を実配備の UID mapping でも試す。

Rust 1.89 以上と固定 Cargo.lock を用い、Linux/macOS それぞれで以下を順番に実行する。
macOS は `libc::getpeereid` のリンクと accept 前動作を実際に確認する。
クロスコンパイル成功だけでは OS 実行試験の代用にならない。

```sh
cargo build --release --locked
cargo test --all-features --locked
cargo test --no-default-features --locked
cargo clippy --all-targets --all-features --locked -- -D warnings
cargo fmt --check
```

実装時には `SECURITY.md` に適用経路と同一 UID/root の限界を追記し、
OS・実行コミット・各試験の pass/fail/skip を PR に残す。
両 OS の必要証拠が揃わなければ、未検証として明記して実装の承認を保留する。
