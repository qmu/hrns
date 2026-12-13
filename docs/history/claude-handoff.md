# Claude Codeへの引継ぎ（2026-10-31）

ユーザーの「claude codeへの引き継ぎを用意して終了」によりCodexの開発を停止。
goal **`docs/full-v1-development-plan-20261030.md の完了`** は **paused・未達**。
ユーザーがClaudeへ継続を依頼した時に、この範囲を維持して引き継ぐ。
文書の作成だけ、P6の中間成果、fixture成功をgoal完了へ読み替えない。

## 最初に読むもの

1. [AGENTS.md](../../AGENTS.md) と [CLAUDE.md](../CLAUDE.md)。会話は日本語。
2. [Codex現在の引継ぎ](../codex-handoff.md) の operating summary、最新P6 checkpoint、
   `Remaining work, in order`。長い履歴は必要箇所だけ検索する。
3. [元の開発・達成判定計画](../full-v1-development-plan-20261030.md) の§1–5と最新追記。
4. [製品要件](../product-requirements.md)、[分散所有権設計](../distributed-owner-design.md)。

旧Claude資料は [2026-10-22の履歴](claude-handoff-20261022-history.md) へ内容を変えず保存。
**旧資料の「headlessのみ・TUIなし」は現在の要件ではない。** 現在は通常の人向けFull TUIと
Web editor、corpd向けheadless `-p`、独立したMinimum/Standardを維持する。
Rustが権限・永続化・実行境界を、組み込みLuaが方針を担当。Pythonは評価・ビルドdriverのみ。

## 現在の作業場所・コミット

- repo: `/Users/user/projects/hrns`
- branch: `eval/multifile-v2-current-standard`
- 最新の製品source: **`b75f25f8ed0b057463a5a2075a3f17d8f1a6f1e4`**。
- 実SSH試験の固定plan: **`815bf9d`**。引継ぎ保存commitはこの後に追加。
- 今回新しいworktreeは作成していない。所有する検証プロセスはすべて終了。
- 未追跡の次の二領域は以前から存在する無関係な成果。**変更・削除・一括addしない**。
  `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/inference/`
  `eval/evidence/frontend-memory-compare-development-1-runs/cell-0-hrns-spec-registry-12/source/`

直近の製品変更:

| commit | 内容 |
| --- | --- |
| `4217b66` | 固定したnative binding文書から私有v3登録を生成。既存出力は置換しない |
| `72b46a8` | 親が準備したgeneration/client/authorityを通常runtimeで採用 |
| `6d78426` | 採用情報を実行中のnative効果入口で照合。失敗をinvocation内でラッチ |
| `fa4e869` | profileに結び付けた認証済みleaseの取得・更新、スリープを含む時計 |
| `6ad2201` | lease intent/送信前にも既存のキュー所有権を照合 |
| `b75f25f` | local authorityを持たない`{generation,client}`採用。認証先のlease証拠を必須化 |

## 最新の実装とその境界

私有`deployment_client`は従来の`{root,config}`、ローカル用の
`{generation,client,authority}`に加え、`{generation,client}`を受け付ける。
最後の形式は私有`deployment_lease={lease_ms,minimum_generation}`が必須。
lease方針はv3実行方針へ固定し、モデル・Lua・委譲子の設定には出さず、信頼するworkerの
再読込には保持する。キュー親は開始後の参照・lease方針変更をdispatch前に拒否する。

workerは自身の追跡済みclient、公開物、素材と実行方針を確認する。local authorityを省略した
形式ではサービスのregistry・他ノードの鍵・queue/readinessを読み込まない。
Luaのindexed pluginを渡す前に、認証先が正しい`profile_sha256`の取得要求を受理した証拠を
必須にする。policy省略、null authority、未追跡client、相手profile不一致、issued状態から
未認証・ローカル採用へfallbackしない。

leaseはnative親で取得し、既存の効果入口で保守的な期間の半分を過ぎたら更新する。
世代/tokenはnativeメモリのみ。ローカル時計は要求準備前から計り、通信・再検証時間を含める。
macOSはCLOCK_MONOTONIC、LinuxはCLOCK_BOOTTIME。期限切れを再取得で救済しない。
client counterのロック内でもissuedを拒否し、intent前・送信前に期限とローカル所有権を確認。
応答不明を再送・カウンタ初期化で解消しない。

**まだないもの:** 背景更新、終了時の自動release/RPC、ジョブ間で共有する親のlease、
実際の遠隔queue/worker dispatch、二worker takeover、外部送信との原子的fencing。
送信済み効果は継続・unknownになり得る。local owner失効をlease RPC各境界へ注入する
専用process controlも未実施。物理スリープ・時計速度・ネットワーク分断は未検証。

関係するsource:
`src/deployment_enrollment.rs`、`src/coordinator_client.rs`、`src/runtime_lease.rs`、
`src/coordinator_rpc.rs`、`src/runtime.rs`、`src/config.rs`、`src/daemon.rs`。
使い方は`docs/lua-recipes{,.ja}.md`の配備・lease節。

## 最後に確認した検証

同じ最終Rust sourceで以下が成功。引継ぎ作成時の再実行はしていない。

- `cargo build --all-features`
- `cargo test --all-features --bin hrns -- --test-threads=1`: **349成功・8 ignored**
- 上記終了後の`cargo test --no-default-features --bin hrns`: **86成功**
- `cargo clippy --all-features --all-targets -- -D warnings`
- `eval/test_native_remote_adoption.py`: **7成功**（同一user/hostの別service領域/process）
- `test_native_grant_adoption.py`の既存local grant・使用済みcounter保持: **1成功**
- pinned Linux Full buildと実時計unit **1成功**、33.596秒、所有containerの回収確認済み。
  Linuxで新しい採用process suiteを実行したとは主張しない。

証拠は`eval/evidence/native-remote-adoption-development-1.json`と同名Linux記録。
以前のtimeout・互換性期待値の変更・モデル失敗は各checkpoint/evidenceに保存済み。
並列Fullで繰り返すworkspace-lock failureは原因未確定。Cargo feature構成は必ず順番に実行。

## 実SSHの登録済み一回試験は未達

`eval/evidence/native-remote-adoption-real-ssh-plan-1.json`をcommit `815bf9d`で固定し、
`eval/validate_remote_adoption_real_ssh.py`を一度だけ実行した。

- 通常の既存aliasを使うSSH/unameは成功し、Piがaarch64であることを確認。
- ただし明示したdisk identity/host pin/native optionsのpreflightは **0.101秒で停止**。
- **native RPC、worker/model実行、Pi上の一時namespace作成には未到達**。
- resultは`native-remote-adoption-real-ssh-development-1.json`の`passed:false`。
- driverはSSH exitとuname出力の不一致を一つのRuntimeErrorへまとめており、sanitizedな
  stderr分類を保存していない。**原因は未確定**。agent-only認証・鍵不良・pin不良と断定しない。
- 同じ条件を再実行・再採点していない。別のidentityへfallbackもしていない。
- 実SSHアカウント、鍵、authorized_keys、service、package、swap、governorは変更していない。

失敗入力のpublic pinsとprivateな接続参照は、親側の
`/tmp/hrns-remote-adoption-controller-hgwsq9qd/` に0700/0600で保存。
`retention.json`と`ssh-metadata.json`がある。**後者の内容をモデル・repo・報告へ貼らない**。
実identityのprivate bytesはコピーしていない。反映済み一時host binaryはhash確認後に削除済み。
Pi namespaceは未作成なので、Pi側の削除対象はない。通常の接続成功をnative採用成功へ読み替えない。

再開時は別の診断条件で厳格なSSH方式の成立と失敗分類を確認する。凍結した一回試験の
source/期待値を書き換えて再実行し、元の失敗を消すことはしない。

## 全体goalの未達事項と再開順

1. **最優先はFullの自己開発完遂と独立品質評価。** 以前のgLINE課題は6 requests/
   52,354 tokens、F逆検索は9 requests/90,096 tokensで編集なし・partial。凍結条件を
   再試行・再採点しない。C1–C6/R1–R2と同モデルCodex/OpenCode比較は未完。
2. 実モデル評価は固定task/grader/source/model/budgetを**commitしてpush成功後**に一回実行。
   push認証不備（以前のupstream `72dc679`）、費用基準未確認が残る。変更の証拠がなければ
   同じ認証失敗を反復せず、未確認の費用を仮定しない。新しい実モデル推論は行っていない。
3. P6は厳格SSH modeの別診断、lease-specific owner loss故障注入、親のジョブ間所有権、
   遠隔queue/worker接続、二物理hostの独立検証・fencing/takeoverへ進む。
4. P5の実アカウント6工程と障害復旧、P7の全topology CPU/memory/費用、workspaceの
   hard byte/inode quota、Python-free配布、Pi全体測定を完了する。fixtureや起動確認で代替しない。
5. 元の計画の全P0–P7必須gateを要求ごとに監査してからのみgoal completeにする。
   test件数を達成率へ換算しない。fail/inconclusive/not_exercisedは未達のまま保持。

## 運用上の注意

- credentialsは既存の信頼する親/controllerに保持。候補・モデル・evidenceへ印字/コピーしない。
- `secret_broker`の予約済み校正箇所`validate_unknown_history` / `retain_unknown`を触らない。
- Rust errorは`crate::error::{Result,Context}`と`bail!`/`err!`。anyhow依存はない。
- sourceの最後の変更後に対象featureをbuildしてからcompile成功を主張する。
- testは`src/`、`tests/`だけでなく`eval/test_native_*.py`にもある。
- 新規使い捨てworktreeは`~/Library/Caches/agent-worktrees/hrns/`。既存作業領域を先に確認。
  完了時にprocess/未反映成果を確認し、利用中・未保存の履歴を消さない。
- Pi/Dockerの無関係なprocessや設定へ干渉しない。global pruneしない。
- ユーザーは反復の確認待ちを嫌う。既存の許可範囲で進め、別途依頼されていない送信や
  課金・評価条件変更を推測で行わない。

## Claude Code再開後の追記（2026-10-31）

- 計画 `0f34fc6`（push済み）で読み取り専用のstrict SSH preflight診断を一回だけ実行。
  結果 `eval/evidence/native-remote-adoption-ssh-preflight-diagnostic-1.json`。凍結結果は不変。
- 両probeともssh exit 255・分類は`auth_rejected`のみ。host key不一致/ネットワーク分類なし
  （pin済みhost keyで認証段階まで到達）。
- 選ばれた唯一の所有private identityは**passphrase無しでは読めない**ため、
  `IdentityAgent=none`+BatchModeの凍結方式は構造的に成立しない。
- さらにagentを許し同identityに限定しても拒否された。通常aliasの成功は
  **このidentity以外**の認証によると考えられる（どの鍵かは記録していない）。
- 次の実SSH制御は、親が保持するidentity選択（agent保持鍵の公開指紋固定など）を別途設計し、
  新しい計画をcommit・push後に一回実行する。同じ凍結条件の再実行はしない。
- 実SSH: 本セッション環境では通常aliasも`Permission denied (publickey)`。設定の`id_rsa`は
  Piに拒否され、launchd agentは空。以前の成功は別環境のagent鍵によると見られる。
  鍵・authorized_keysは変更しない。**再開にはユーザーが正しい鍵をagentへ載せる必要がある。**
- P6: lease RPCの3境界（入口・counter使用前・issued記録後の送信前）で所有権喪失を注入する
  unit testを追加。送信・counter初期化・再送なし、issued後は`transport_unknown`で拒否。
  all-features 350成功/8 ignored、no-default 86成功、clippy成功（順番に実行）。
- Docker実機opt-in 8件（image `sha256:fbc97f48…`）を実行。初回7成功・1失敗:
  mountless化(`c207454`)以降、exec timeoutが常に`Docker command outcome unknown`になっていた。
  修正: timeout時は所有容器の削除確認後に`timed_out:true`/`workspace_writeback:"discarded"`を返す
  （cancel・truncatedは従来どおりunknown）。cancelテストのhost marker待ちは現設計で成立しないため、
  「6秒後cancel→20秒未満でエラー・部分効果非書戻し」へ更新。修正後8成功、残存容器なし。
- native Python制御（`PYTHONPATH=eval:eval/legacy_control`必須）を全121本走査。
  初回の大量失敗は`target/debug/hrns`と`target/full-interactive/release/hrns`が10/26の古いbuild
  だったことが主因（例: `external_effects`未対応）。`cargo build --release --all-features
  --target-dir target/full-interactive`で再build後、remote_adoption・runtime_leaseは成功。
- 未解決（再build後も失敗）: cloud_pipeline 21（`unknown`≠`effect_unverified`、TUI文言等）、
  daemon_pipeline_recovery 6、builder_deployment 8、opencode_profiles 4、codex_profile 2。
  codex_profileの2件は`codex-native-v1`のsubclassがhrns-strict本文の親testを継承し、
  方針拒否400を受けるもの（単体では401成功）。製品回帰かtest陳腐化かは各件の確認待ち。
  一時ENOSPCで`parent_enrollment`が停止、残16本未実行。
- 回帰修正: `8482c9a`で子usageに`cumulative_token_overflow`が増え9項目になったが、
  supervisorは8項目を要求し委譲結果を拒否→pipeline stepが`unknown`化。9項目と
  「overflowならestimated必須」を検証するよう修正。builder_deployment 8件・cloud_pipeline・
  daemon_pipeline_recoveryがすべて成功へ（bisectで特定）。
- test修正: `b2da9ec`で共通gateway testにstrict用`max_output_tokens`を追加し、それを拒否する
  Codex/OpenCode native profileのsubclassが400で失敗していた（bisectで特定）。製品方針は正しいため
  strict profileのみ付与。http_gateway/codex/opencode成功。
- native Python全走査の残り: import失敗9本は`PyJWT`/`requests`導入venvで全成功（環境依存）。
  `secret_broker` 2件は`0abbb1b`で起動時に空journalを保存する意図的変更→「sequence 0のみ許容」に更新。
  `daemon` token予約は`c8e6101`の保守的floor（推定usageは予約を引き上げ・払戻しなし）→期待を更新。
  基準`b59d763`でも失敗する既存/環境依存: daemon idle standby、mcp_docker 3（Docker daemon
  identity unavailable）、repaired_six_stage_grade、confined_repair。未修正・未達のまま保持。
- TUI: 英語化(`0a3ce6a`)で`/help`から`Delete/Ctrl+D`説明が欠落→復元。help先頭は24行PTYで
  流れるためcomposer testは`Other: /login`を待つ。terminal suiteは18失敗→4失敗:
  旧日本語footer待ちを英語へ、cargoを使うtestは合成HOMEへ既存`~/.rustup`/`~/.cargo`をlink
  （workspace外書込み拒否のため）、HOME重複は`72dc679`の起動前拒否へ、未確認編集の初回finish保留
  (`5a42d1f`)に合わせfixtureのfinishを2回、mixed Rust/Luaは`3f21306`の組込み構文receiptで
  `completed`。残り4件（automatic broker scratch budget.json不在、budget configuration、
  headless JSON preview 16384>8192、queued parent repair未完）は未調査。
- terminal残り: headless previewは`20d28fd`のFull 16KiB結果上限へ、broker 2件は`361960a`の
  trusted-HOME durable grant台帳へ期待を更新（いずれも成功）。
- 解決（安全側既定）`test_ordinary_tui_queued_parent_trains_failed_pipeline_without_replay`:
  通常`queue_job`で学習した修復計画は`repair_chain_outcome`がnullのため、`4bf6c3d`の
  「`plan_ready`のreturned repair jobのみ後続投入可」規則で拒否される。testは投入成功を期待。
  通常jobの記録済み計画を許すべきか（製品方針）未判断のため、製品・testとも変更せず保持。
  → 製品の厳格規則を維持し、testを「通常jobの計画投入は拒否・後続jobなし」へ変更（ユーザー未確認の既定）。

## 2026-11-01 native control sweep after Docker restart

Docker Desktop was hung (stale backend from 10/31); restarted (28.1.1). With
Docker and playwright (scratch venv) available, the previously failing native
controls now pass: test_native_mcp_docker (4/4, after aligning restart tests with
mountless tmpfs staging and sharing the owner's TMPDIR with the evaluator
cleanup client, 697c803), daemon idle standby (accepts the typed
pipeline-recovery job from 2afb08d, ec43606), repaired_six_stage_grade,
confined_repair and web_parent_recovery_ui (unchanged).
