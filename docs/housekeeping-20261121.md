# 2026-11-21 保守作業の記録

対象は qmu/hrns の main `71ad4b20c`。作業ブランチは `housekeeping-20261121`。

## CI と保護

リポジトリの Actions と手動停止中だった tiers ワークフローを有効化した。main と同じ SHA の [Linux 3構成](https://github.com/qmu/hrns/actions/runs/44768734316) は請求・利用上限でランナー割り当て前に拒否された。所有者が Billing & plans を確認したあと、この実行を再開して runner 名、各ステップ、各構成の結果を確認する。9件のガード修正を含む後続コミットは独立して検証する。非公開リポジトリのブランチ保護と rulesets はいずれも現プランで 403。保護機能が使えるようになり、安定した緑の実行を確認してから、main に3構成のチェックを必須設定する。

## 証拠と作業領域

比較記録の正本は main の Git ツリー（`71ad4b20c:eval/evidence` = `924d09565e86323be7d81fee8a748370481fc47a`）。凍結中の生データと既存パスを保持する。将来ストレージを移す場合も、コミット・ツリー・アーカイブのチェックサムを対応付け、既存参照の復元試験を先に行う。

ローカルの保全先は `~/Archives/agent-worktrees/hrns-housekeeping-20261121/`。比較記録91,097ファイルの tar.gz は読み戻した内容を元の Git blob と全件照合した。復元時は同ディレクトリで `shasum -a 256 -c evidence-71ad4b20c.tar.gz.sha256` を実行し、空の復元先に `tar -xzf evidence-71ad4b20c.tar.gz -C 復元先` で展開する。

未追跡の週報 PDF は生成済み配布物、比較の source は観測対象の写し、inference/lock と .seen は実行の付随ファイル。17ファイルの原本を保持し、同ディレクトリの manifest.json に相対パスと SHA-256 を記録した。消失済み作業領域の登録9件を整理し、使用中プロセスが見つからない旧領域9件は git worktree move でアーカイブした。未反映の1コミットと無視ファイルを含め、移動元・先・ブランチ・HEAD を worktree-moves.json に保存した。

## ビルドと配布

Full のインストールはコミット済みの作業ツリーで `scripts/install_full.sh`。リリースビルドとヘルプの確認後、実行ファイルを差し替え、直前の異なる版を hrns.prev に保持する。バイナリの SHA-256 をファイル名とする受領記録は `~/.local/share/hrns-installs/` に保存する。復帰時は実行中の作業を終了した上で hrns.prev のハッシュ・ヘルプを確認する。検証用ディレクトリは HRNS_INSTALL_DIR、HRNS_INSTALL_RECEIPTS で指定できる。

target は監査時46 GiB。 `python3 scripts/prune_incremental_cache.py` で30日以上更新がないコンパイラーキャッシュと容量を表示する。確認後に --apply で回収する。Cargo のロックを取得できない構成はスキップし、リリース実行ファイル・比較用バイナリ・証拠には触れない。

## モデルカタログと端末

同梱データの出典は 2026-11-21 時点の Codex ローカル models_cache.json と Pi 1.3.0 の pi-ai providers/data/anthropic.json。更新時は `python3 scripts/refresh_model_catalog.py --codex PATH --anthropic PATH` を実行し、model_catalog.json と model_efforts.json の差分と出典の日付をレビューする。公開対象の名前と明示された努力レベルだけを採用する。対応情報が不明な接続は一覧に未確認と表示する。

端末テストは eval で `python3 -m unittest native_tui.connections` のように connections、input、jobs、display、workers を選んで実行できる。元の test_native_terminal.NativeTerminalTests の識別子も同じメソッドを呼ぶ。driver.py が共通の PTY、ターンの永続イベント、画面の読取りを担当する。

## 未マージ PR の仕分け

対象は開始時点の open PR 85件。認証・権限の PR を優先して再検証する。全件について head と main の祖先関係、対象パスの一致、試行マージの結果を確認。競合や古さだけを理由に閉じない。以下の表の「要再検証」は統合判断を留保したもの。

| PR | 目的 | 分類・根拠 |
|---|---|---|
| [#89](https://github.com/qmu/hrns/pull/89) | 直接HTTPプロバイダの反射検査でbareなJSON文字列リテラルを復号する（#78） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#88](https://github.com/qmu/hrns/pull/88) | fix: content配列分割の反射検査でnullなtextがrefusalを握り潰す経路を塞ぐ（#78） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#86](https://github.com/qmu/hrns/pull/86) | test: 入れ子JSON復号の総バイト予算に分割・Unicode・深度の組合せ回帰を足す（#78） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#85](https://github.com/qmu/hrns/pull/85) | fix: 直接HTTPプロバイダの入れ子JSON復号に総バイト予算を設ける (#78) | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#84](https://github.com/qmu/hrns/pull/84) | 直接HTTPプロバイダの反射検査で content 配列に分かれた credential を連結する（#78） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#83](https://github.com/qmu/hrns/pull/83) | 直接HTTPプロバイダの反射検査で深度上限超えの入れ子JSON文字列を拒否する（#78） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#82](https://github.com/qmu/hrns/pull/82) | 直接HTTPプロバイダの反射検査で入れ子JSON文字列を多段に復号する（#78） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#81](https://github.com/qmu/hrns/pull/81) | test: #51 の対向UID認証に同一UID・異UID・取得不能の回帰を足す | #51 と同時レビュー。同一 UID・異なる UID・取得失敗の3条件を #80 と照合する。 |
| [#80](https://github.com/qmu/hrns/pull/80) | test: #51 の peer UID 検証を判定関数に分離し、不一致・取得不能の fail-closed を固定 | #51 と同時レビュー。同じ判断関数のテストを扱う #81 と比較し、実装採用時にケースを統合する。 |
| [#77](https://github.com/qmu/hrns/pull/77) | test: 委譲(Pythonブローカー)経路の既知credential境界に部分一致・Unicode符号化の回帰を足す | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#76](https://github.com/qmu/hrns/pull/76) | test: #70 の既知credential反射検査を複数credentialに対して追試する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#75](https://github.com/qmu/hrns/pull/75) | PR #34 の追試: seq の同時追記・再起動・ローテーション境界をテストで固定 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#74](https://github.com/qmu/hrns/pull/74) | Add cancel_candidate; make live-module deployment one consistent state transition | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#73](https://github.com/qmu/hrns/pull/73) | PR #69 の追試で見つかった不足テスト: unlink 後の再作成と root での EACCES 分岐 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#72](https://github.com/qmu/hrns/pull/72) | PR #63 の追試: 分割 read での受理・0長拒否をテストで固定 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#71](https://github.com/qmu/hrns/pull/71) | レビュー済み依存関係サーフェスをドリフトに対して固定する | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#70](https://github.com/qmu/hrns/pull/70) | 直接HTTPプロバイダでも既知credentialの反射を拒否する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#69](https://github.com/qmu/hrns/pull/69) | PR #64 独立レビュー: 固定失敗の fail-closed 追試・fmt 修正・SECURITY.md 記述の是正 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#68](https://github.com/qmu/hrns/pull/68) | 検索の抜粋上限・出力上限・応答内共有の不足テストを追加 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#67](https://github.com/qmu/hrns/pull/67) | Pin current-Standard multifile-v2 observation to its raw report (review of #65) | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#66](https://github.com/qmu/hrns/pull/66) | 宣言された引数の境界を強制するか、登録時に拒否する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#64](https://github.com/qmu/hrns/pull/64) | .hrns の同一性固定に失敗したとき fail-open になるのを直す（#46 のレビュー） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#63](https://github.com/qmu/hrns/pull/63) | #57 のレビュー指摘: 受理側フレーム境界の固定とワイヤ互換性・ドキュメントの整合 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#62](https://github.com/qmu/hrns/pull/62) | test: #48 の SIGKILL 検証を PID 再利用に対して安全にする | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#61](https://github.com/qmu/hrns/pull/61) | 監査ログ節に標準エラーのイベント出力を追記（#52 向け修正） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#60](https://github.com/qmu/hrns/pull/60) | #45 の終局受領が上書き・二重化・番号再利用されないようにする | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#59](https://github.com/qmu/hrns/pull/59) | 検索予算のテスト引数漏れを修正し、UTF-8・大量一致・応答内共有を検証 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#58](https://github.com/qmu/hrns/pull/58) | ワークスペースパスの長さと深さをRust側で境界づける | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#57](https://github.com/qmu/hrns/pull/57) | ネイティブ推論ブローカーで長さ0のリクエストフレームを事前に拒否する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#56](https://github.com/qmu/hrns/pull/56) | ローカル exec の相対プログラムパスをワークスペース root に固定する（プラットフォーム差分の除去） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#55](https://github.com/qmu/hrns/pull/55) | ホストのJSON変換でLuaテーブルの入れ子深さを境界づける | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#54](https://github.com/qmu/hrns/pull/54) | プロセスグループから離脱したローカル exec の子孫を停止・回収する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#53](https://github.com/qmu/hrns/pull/53) | 未知のフックイベント名を黙って無効化せず拒否する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#52](https://github.com/qmu/hrns/pull/52) | 監査ログとイベントストリームの秘密取り扱いをSECURITY.mdに明文化 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#51](https://github.com/qmu/hrns/pull/51) | Unix ソケットの対向を接続時の実効ユーザーで認証する | 優先レビュー。現行の src/unix_transport.rs の connect が接続後に対向 UID を検証する処理は確認できない。executor と credential broker が同じ関数を使用。 |
| [#50](https://github.com/qmu/hrns/pull/50) | 委譲ワーカーの出力終了後の終了待ちを猶予で境界づけ、回収前にグループを停止する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#49](https://github.com/qmu/hrns/pull/49) | 非有限なLua数値をJSONのnullに変換せず拒否する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#48](https://github.com/qmu/hrns/pull/48) | ワーカー自身が SIGKILL されてもローカルコマンドと委譲ワーカーを残さない | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#47](https://github.com/qmu/hrns/pull/47) | 完了エンベロープの output も未確定項目を拒否し、ツール実行を許可しない | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#46](https://github.com/qmu/hrns/pull/46) | 私的状態ディレクトリ .hrns を名前ではなく inode 同一性で除外する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#45](https://github.com/qmu/hrns/pull/45) | 課金済みの各推論要求に帰属可能な終局受領記録を残す | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#44](https://github.com/qmu/hrns/pull/44) | 検索が1推論で読み出せるバイト数を境界づける（search_bytes） | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#43](https://github.com/qmu/hrns/pull/43) | 組み込み拡張の構成を単一の真実源に集約し構成ドリフトを回帰テストで防ぐ | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#42](https://github.com/qmu/hrns/pull/42) | 信頼された Lua ソース（--plugin / --lua-dir）をロード時にファイル権限で検証する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#41](https://github.com/qmu/hrns/pull/41) | stdio の往復が途中で失敗したら以後の要求を拒否し、遅れた応答を次の要求に対応づけない | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#40](https://github.com/qmu/hrns/pull/40) | before_tool フックに文書どおりセッション状態を渡す | 目的を取り込み済み。lua/core.lua の before_tool_allowed は call と state をコールバックに渡す。旧差分全体のマージは不要。 |
| [#39](https://github.com/qmu/hrns/pull/39) | Responses のモデル選択肢を設定読み込み時に検証し、reasoning_effort の値検査を揃える | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#38](https://github.com/qmu/hrns/pull/38) | SIGHUP と SIGQUIT も協調キャンセルとして扱い子プロセスを孤児にしない | 今も必要。src/main.rs のシグナル登録に SIGHUP はあるが SIGQUIT がない。残る要件を独立して扱う。 |
| [#37](https://github.com/qmu/hrns/pull/37) | --extensions の一覧に parent_artifacts を追記し、文書と実装のずれを回帰テストで固定する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#36](https://github.com/qmu/hrns/pull/36) | 終了状態を返さないコマンドも失敗した検証として扱う | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#35](https://github.com/qmu/hrns/pull/35) | before_tool フックが書き換えた引数を宣言スキーマで再検証する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#34](https://github.com/qmu/hrns/pull/34) | 監査イベントに毎追記で単調増加する seq を採番する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#33](https://github.com/qmu/hrns/pull/33) | 同時実行上限の公平なキューとキャンセル済み待機者除去 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#32](https://github.com/qmu/hrns/pull/32) | 原子的書き込みの一時ファイル名を予測不能にする | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#31](https://github.com/qmu/hrns/pull/31) | Refuse set-id execution in the main hrns binary | 要再検証。src/control/store.rs に set-id 拒否がある。全エントリーポイントに効くかを照合してから判断。 |
| [#30](https://github.com/qmu/hrns/pull/30) | ネイティブ推論ブローカーのaccept(2)でクライアント切断を許容する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#29](https://github.com/qmu/hrns/pull/29) | 子プロセス引数リストをプログラムパス長と NUL で境界づける | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#28](https://github.com/qmu/hrns/pull/28) | CPU時間上限に達した終了を固有の終了状態と通知として報告する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#27](https://github.com/qmu/hrns/pull/27) | 新規セッション監査ログの dirent をローテーション境界で永続化する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#26](https://github.com/qmu/hrns/pull/26) | Verify config file permissions and ownership before loading | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#25](https://github.com/qmu/hrns/pull/25) | 文脈超過からの復旧でも拡張・助言のオーバーヘッドを予約する (H102) | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#24](https://github.com/qmu/hrns/pull/24) | Lua命令数の上限超過をpcallで握り潰せないようにする | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#23](https://github.com/qmu/hrns/pull/23) | MCPツール終了処理のPID再利用による誤停止を防ぐ | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#22](https://github.com/qmu/hrns/pull/22) | 完了した Unix 転送を期限の再確認で誤って失敗させない | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#21](https://github.com/qmu/hrns/pull/21) | edit ツールで重なり合う一致も曖昧として拒否する (H101) | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#20](https://github.com/qmu/hrns/pull/20) | ローカル exec の子プロセスから継承した補助グループを exec 前に落とす | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#19](https://github.com/qmu/hrns/pull/19) | 子プロセスへの不要なファイル記述子の継承を防ぐ | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#18](https://github.com/qmu/hrns/pull/18) | 起動時にumaskを厳格化して子プロセスまで所有者限定を既定にする | 要再検証。umask はサーバー初期化の一部だけ。起動全体への適用はセッションファイルと子プロセスの互換性を再評価。 |
| [#17](https://github.com/qmu/hrns/pull/17) | 委譲時に信頼された Lua ソースを書き込み可能ワークスペース外へ強制する (H05) | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#16](https://github.com/qmu/hrns/pull/16) | Enforce socket ownership, mode and identity in executor service | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#15](https://github.com/qmu/hrns/pull/15) | VM グレーダーの権限降格後に root へ復帰できないことを exec 前に確認する | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#14](https://github.com/qmu/hrns/pull/14) | 受信した agent プロトコルフレームの重複 JSON キーを拒否する (H13) | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#13](https://github.com/qmu/hrns/pull/13) | ゲートウェイの認可前入力をヘッダ予算 16 KiB に制限する | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#12](https://github.com/qmu/hrns/pull/12) | H01: セッションイベントログの追記ごとの末尾再読込をやめる | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#11](https://github.com/qmu/hrns/pull/11) | ワークスペース内のマウントポイント越えアクセスを拒否する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#10](https://github.com/qmu/hrns/pull/10) | exec/write の事前バリデーション失敗で擬似的な unknown 証跡を残さない | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#9](https://github.com/qmu/hrns/pull/9) | 子プロセスに RLIMIT_CPU と RLIMIT_FSIZE を設定 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#8](https://github.com/qmu/hrns/pull/8) | 中断で残った原子的書き込みの一時ファイルを後始末する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#7](https://github.com/qmu/hrns/pull/7) | エージェント入出力フレームを厳密な UTF-8 として復号し、無限大を受け付けない | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#6](https://github.com/qmu/hrns/pull/6) | Dockerfile の Standard バンドルに parent_artifacts.lua が欠落している不具合を修正 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#5](https://github.com/qmu/hrns/pull/5) | 終了理由を分類したrun_end監査イベントで各ルート実行を締める | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#4](https://github.com/qmu/hrns/pull/4) | broker.py: SIGTERMでソケットを適切にクリーンアップ | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#3](https://github.com/qmu/hrns/pull/3) | max_total_tokens と lua_instructions に上限検証を追加 | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |
| [#2](https://github.com/qmu/hrns/pull/2) | 同一ワークスペースでの executor の同時実行を排他する | 要再検証。試行マージで実差分あり。現在の実装との機能照合が必要。 |
| [#1](https://github.com/qmu/hrns/pull/1) | ローカルexecの子プロセス群を親の回収前に停止する | 要再検証。試行マージで競合。変更の目的を現行実装と再照合。 |

## ローカル検証結果

Darwin arm64 で Minimum、Standard、Full の順に Cargo テストを実行し、193件、418件、1,189件が通過した。失敗0件。Full の30件は ignored。端末テストの初回は185件中182件通過。ログイン後のエフォート確定、履歴の英語ツール名、キューの親に渡すエフォートの3件を修正後、2ee0585b0 のテスト一式をインストール済み Full で実行し185件すべて通過した。インストール版のビルド元は 5fb331757、SHA-256 は 9c2a2727cfac6555aeaefc74dbf77df3fe8b72a0acc0c5f55e7199fef239f37f。Linux の実行結果は引き続き未取得。
