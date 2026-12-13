# Full v1 開発・達成判定計画（2026-10-30）

状態: 実装・受入は未達。2026-10-31、ユーザーのClaude Codeへの引継ぎ・終了指示でgoalをpausedにした。
計画のP0–P7は維持し、文書の完成を製品の完成へ読み替えない。
調査基準: `d585e9f51843a78a5d1a064e6ad49ebc86ecb1c7`。
要件の優先順位は [product-requirements.md](product-requirements.md)、
[AGENTS.md](../AGENTS.md)、[codex-handoff.md](codex-handoff.md) に従う。
本計画は過去の凍結済み評価条件を変更しない。

## 1. 判断と修正された理解

Rust が権限・永続化・実行境界を所有し、組み込み Lua が作業方針を実装する構成は維持する。
Minimum/Standard を Full のサービス依存にしない。Python は評価ドライバに限る。
全面刷新せず、単一ホストで完遂・復旧の経路を閉じてから複数ホストへ進む。
ただし「単一ホスト完成」を Full v1 全体の完成に読み替えない。

前回の簡易レビューで、停滞制御と復旧機能の存在を十分に評価していなかった。
実際には次がある。新しい似た機構を並立させるのではなく、これを修正・統合する。

| 境界 | 現在の実装・証拠 | 未解決・設計判断 |
|---|---|---|
| 作業進行 | `lua/workflow.lua:248` 以降の読取回数・再訪・予算圧迫通知、同一操作4回の停止。`lua/model.lua:181` から呼出 | 通知は助言。進行カウンタはモジュール内テーブルで run_start 時に初期化。永続的な進行状態とは別物 |
| 検証・完了 | `lua/tools.lua` の source gate、`lua/model.lua` の終了前検証促進、`lua/core.lua` の finish | コマンド成功と課題の独立合格は別。シェルによる変更の観測限界も残る |
| 読取 | inspect_project の一致箇所返却、圧縮を跨ぐ hash-bound read_many coverage | 圧縮で内容が見えなくなることと既読は別。省略receiptだけを「理解済み」としない |
| キュー | `src/daemon.rs` の永続ジョブ・世代・予約台帳、returned と agent_outcome の分離 | 単一ホスト。終了、製品受入、効果確定を混同しない |
| パイプライン | `lua/pipeline.lua:395` の照合、`:532` 以降の再開、typed resume、修復ソース固定 | 完了prefixの照合とpending suffix再開は既存。running/unknownは自動再生しない。任意の未知操作の照合は未完成 |
| 継続通知 | `src/terminal.rs:3885` で開始記録後にworker起動。watch復元で開始済みを除外 | 開始記録だけではwatchを除外しない。受理判定はuser eventの接頭辞に依存し、受理後の停止の照合が未完成 |
| 所有権 | `src/coordinator.rs` のローカルLeaseFence、Rust効果入口のチェック | 外部送信と原子的でない。委譲先の独立grantや認証付き遠隔coordinatorは未実装 |
| 予算 | キュー寿命のrequest/token予約、owner lossでも予約を保持 | tokenは事前閾値で超過可能。全プロセス・全ノードのhard cost/容量制限ではない |

証拠: `eval/evidence/hrns-selfhost-{reverse-source-find-1,source-goto-line-1}-interpretation.json`。
前者9 requests/90,096 tokens、後者6 requests/52,354 tokens、いずれも編集なし・partial。
原因は単一とは証明されていない。既読リセットだけ、モデルだけ、予算だけと断定しない。
`docs/native-daemon.md` の Ownership 節には古い説明も残るため、現行ソースと
`distributed-owner-design.md` の新しい境界を優先して整合させる。

## 2. 達成するgoalと完了の区別

初回の設計調査・計画策定goalは終了済み。その後ユーザーが設定したactive goalは
**「docs/full-v1-development-plan-20261030.md の完了」**であり、本計画のP0–P7の
実装・受入・証拠を対象とする。文書を作ったことや、単一ホストの中間gateだけで完了にしない。
以下のP0–P4契約は中間達成の判定として保持する。
次の実装goalとしてそのまま使える契約:

> 現行hrnsを基礎に、単一ホストのFullで実践的開発と中断後の照合・継続を完遂させる。
> P0–P4の成果物と全必須gateを満たし、事前登録済みC1–C6およびR1–R2の最初の
> 受入キャンペーン結果を保存・集計する。合格閾値を満たした場合のみ達成とする。
> 不合格・未測定・環境不足を達成扱いせず、残課題と限界を報告する。

Full v1全体のgoalはこれにP5–P7を加える。前半成功後も後半を消さない。
実装の終了条件はコード量やテスト数ではなく、固定した受入経路の成立。
キャンペーン不合格ならこの契約の達成主張は不可。通常開発は継続できるが、後日の
別キャンペーン成功で最初の不合格を消さない。受入条件の変更は新versionとして明示する。

## 3. 必要な設計変更

### A. 進行状態と検証証拠

既存workflow hookを拡張し、boundedな `work_progress_v1` をsession状態に保存する。
内容は課題世代、観測済みファイルhash/range、未解決の問い、最後の変更、検証対象のhash、
検証結果、残予算観測、通知済み理由。モデルの推測とhost観測を別fieldにする。
課題変更では課題世代を更新し、resumeでは保持する。hash不一致で既読・検証を無効化する。
サイズ上限・移行・破損時の扱いを定義し、古いsessionは未検証状態から読めるようにする。

調査・実装・検証・報告は進行の記述であり、無条件に編集を強制する状態機械にはしない。
診断のみ、正当な再読、大規模調査を妨げない。通知の追加前に既存通知の発火・配信・
応答と圧縮前後の情報損失を記録し、通知の重複を減らす。
検証用の残予算見積りは直近入力規模と出力上限から行うが、十分性の保証とはしない。
推論のhard ceilingと検証の実行時間上限はhostで別に守る。

「最後の変更に対応する検証」をpath/hash/command/exit/時刻または連番で結び付ける。
シェル変更はgit差分等のboundedな観測で補う。観測不能ならunknownを保持する。
全コマンドを静的解析して意味的正しさを証明する設計にはしない。独立graderが最終判定する。

### B. 継続通知の永続配送

再監査で訂正: 現行saved_auto_watchesはstart記録だけでwatchを除外していない。
workerが保存するuser eventの所定の接頭辞でstarting集合を消費するため、start直後の
停止は既に再配送可能。P2はこの既存回復を保持し、文字列に依存する受理判定と
受理後のworker停止の照合を置き換える。以前の「start記録のみで配送喪失」は誤り。

session + job + result digest からdelivery IDを作り、pending → claimed → acknowledged
を永続化。ackは起動成功だけでなく、workerが同じdeliveryをsessionへ受理した証拠に結び付ける。
再起動時はworker/session証拠と照合する。同じIDの入力受理は冪等にする。
「少なくとも一度の配送 + 受理側の重複排除」を目指し、任意の外部操作のexactly-onceを主張しない。
受理後にworkerが落ちた場合はそのinvocationの照合・再開へ渡し、新しい同内容taskを起動しない。
入力草稿・ユーザーの新指示を優先。上限8回・予算・保持容量は再起動を跨いで維持する。
追跡対象の親結果とユーザー向け通知を分け、TUI未接続でも親の修復が止まらないようにする。

### C. 効果と復旧の共通境界

既存のjournal/reportを全面置換せず、共通の参照形式を導入する:
operation ID、job/invocation、owner generation、能力、対象、入力hash、発行状態、
結果証拠、reconciliation結果、検証者種別。秘密・本文・生tokenは含めない。

`not_sent / sent_unknown / observed_applied / observed_not_applied / conflict` を区別する。
read-back不能はunknownのまま。404一件やローカル記録だけで未実行を証明しない。
能力ごとに照合の意味を定義する。オブジェクト存在/hashだけでは、その操作が一度だけ
実行されたとは限らないため、version/操作ID/相手側ledgerも必要に応じて検証する。
任意execの自動再実行はしない。安全に再実行できると登録された操作だけを対象とする。

共通Rust実行コンテキストにclaim、取消、予算予約、operation IDを渡す。
write/exec/delegate/broker/browser/Docker/SSH/queue publicationを一覧監査し、入口ごとの
coverageを残す。cleanupは権限喪失後も可能にするが、新しい業務操作をcleanupに混ぜない。
分散サービス自体はこの段階では実装しない。ローカル経路の抜けを先に閉じる。

### D. 自己開発と独立評価の実行境界

登録する校正経路では、推論資格情報・予算と実行制限を親が所有する。開発対象のRust codeを親hostで直接build/runせず、
選択したpinned image・network none・明示したmemory/workspace/時間のnative executorで実行する。
成功したコマンド、検証済みsource、独立grader合格をそれぞれ別の証拠にする。

```mermaid
flowchart LR
    P["信頼する親: 認証・予算"] --> W["Full worker: 編集・検証"]
    W --> X["Rust executor: 明示した制限"]
    X --> D["Docker: 作業領域だけ"]
    W --> S["保持した候補source"]
    S --> C["FDで複製・入力hash記録"]
    C --> B["別領域・fresh targetでbuild"]
    B --> G["独立grader: rootの結果領域"]
    G --> U["候補: case別UID・権限なし"]
```

候補の `.git` やbuild済みartifactを評価者の信頼根拠にしない。親の差分取得は推論前に退避した
Git metadataを用い、候補が指定するhook/filterを実行しない。独立buildは親のprivate領域を含まない
登録workspaceからGit metadata・古いtargetを除いて別領域へ複製し、source manifest → build → binary hash → graderを結ぶ。
grader自身と結果fileは候補のUIDから書き換えられない場所に置く。各段階の失敗/未実行は保持する。
現在この経路の開発controlはあるが、C1–C6の独立受入が完了したことにはしない。

既定host execはこの隔離経路とは別で、同一UIDのprivate fileを作業領域外から読めるbaselineがある。
P4では親の資格情報・予算・制御socketを守る実行境界を必須にし、境界なしのhost execへ
暗黙fallbackしない。ネイティブOS境界または登録したexecutorを用い、成立しない場合は効果前に
capability不足として拒否する。既定経路の境界成立までは、選択したDocker経路の成功を
製品全体のcredential isolation合格に読み替えない。実credentialで漏出試験はしない。

P4の実装境界は次の順で閉じる。`runtime.rs` のLua exec入口だけの拒否では、
`supervisor.rs` の委譲executor_requestから `Workspace::exec` に到達できるため不足する。
共通Workspaceの実行方針を、作業コマンド用と親が固定した制御コマンド用に分ける。
Docker client自身もWorkspaceを使うため、全host spawnの一律拒否では制御経路が壊れる。
親の制御コマンド権限はLua設定・候補argvから生成できないRust側の型で保持する。
executor socketの存在だけは隔離証拠にせず、親が選択・検証したprofileの境界と結ぶ。

必要な開発controlは、通常execと委譲exec双方からの合成private file読取・変更拒否、
親socketへの接続拒否、子孫processへの境界継承、境界生成失敗時の無効果拒否とする。
公開workspaceでの編集・build成功も同時に確認する。HOME/envの削除だけでは合格にしない。
file toolとstagingの入口では、workspaceが親private領域を包含する選択も拒否する必要がある。
`.hrns` だけの除外は一般のauth領域の保護を証明しない。実credentialは使わず合成領域で検証する。
対応OSのnative境界を未実装のまま「host利用可能」と表示しない。選択したexecutorでの
開発継続は可能だが、既定経路のgateは別途未達として維持する。

## 3.1 現在の設計再監査と直近の実装順（2026-10-31）

再監査sourceは `8b6fdac5066fc826b735e287b24df9a214a9772e`。
P0–P7と既存の合格式は変更しない。native境界の追加後も、最短の完了経路は
「権限境界 → 単一ホスト復旧 → 実モデル完遂 → 実サービス・分散・全体制約」である。
ネイティブ隔離の成功だけで、残る復旧・品質の作業を完了扱いしない。

**再監査による訂正。** `src/scoped.rs::Supervisor::run_scoped` は既に
exec要求かつdeployed_imageなしをコピー前に拒否する。明示Docker経路は
`src/supervisor.rs` のexecutor_requestでdocker_executorへ分岐し、Workspaceのnative
launcherを通らない。したがって「Linuxの既存private .hrns要件がscoped childを壊した」
とはまだ言えない。no-state native execは未対応だが、既存契約の退行と新しい能力の不足を
分ける。ephemeral childに永続.hrnsを作る修正やDockerの暗黙必須化は採用しない。
非scopedのephemeral rootから到達するexec経路は別途列挙して影響を確定する。

| 順番 | 実装単位・判断 | 実装前に固定する終了条件 |
|---|---|---|
| N1 | Linux通常helperとlibtestの分離。productionは自己実行を保持し、test専用で通常binaryを選ぶ | 最後のsourceでFull/Minimumを順次build。Linux Full unit process controlsが通常helperを使い、失敗を隔離無効化で回避しない。テスト用選択をproduction設定から使えない |
| N2 | ephemeral/root/scoped/deployed別の実行経路監査。native no-stateが要件上必要な入口のみ設計 | 許可・拒否・効果前拒否の表とprocess証拠。declared input/output、子のno-state契約、親private領域拒否を保持。native対応を足す場合はkill後mountpoint/一時領域回収も対象 |
| N3 | P3のunknown照合を既存journalとpipelineへ接続 | operation IDと対象側証拠を結ぶ。applied/not-applied/conflict/unknownを区別し、遅延作成・応答喪失・killを実processで注入。unknownの再送ゼロ、確定prefixの再実行ゼロ |
| N4 | P1/P2の未完fault/保持gateを閉じ、C/R campaignへ接続 | §5.4の各行に実行ID・期待値・実測値・証拠を付ける。未実行は空欄の成功にせずnot_exercised。delivery受理・ackと同一予算の再開をprocess境界で検証 |
| N5 | 校正後、独立C1–C6/R1–R2を凍結・公開して一回実行 | §5.1–5.3をそのまま適用。pushと課金基準の確認前は推論しない。候補によるgrader書換や手動解答混入を防ぐ |
| N6 | P5/P6/P7を実環境で閉じる | 実サービスread-back、認証済み二物理host fencing、全topologyのhard quota/費用/配布と同モデル比較。fixtureや単体実機起動で代替しない |

N1/N2の開発controlはモデルなしで進められる。N3の照合は能力別に限定し、任意execに
exactly-once保証を追加しない。期限切れは「未実行」の証明ではない。実際にDocker create
がtimeout後にcreatedとして現れた開発記録は、この設計判断の根拠として残す。

**goal判定の監査表。** 各Pについて、実装commit・最後のbuild・決定的controls・
独立受入・環境充足・未解決事項を別々に記録する。必須gateのfailは未達、環境/料金/観測
不足はinconclusive、イベント未到達はnot_exercised。いずれも総合達成に含めない。
テスト件数を達成率へ変換しない。全Pの必須gateが成立した時だけgoal completeを記録する。
一方、外部要因待ちの間も独立した実装を進められるならgoal全体をblockedにしない。

現時点でFull v1は未達。直近の実測はhost Full302/Minimum74/native19、Linux Minimum75、
Pi Full/Minimum各5 controlsの成功であり、Linux Full全suite・実モデルC/R・実アカウント・
複数host・全体quota/比較の代用ではない。公開認証と推論費用の確認は外部依存として保持し、
同じ認証失敗の反復や未確認の料金仮定でN5を進めない。

## 4. 開発順と成果物

### N3の実装契約: 単一のnative S3作成step

一般の子taskのunknownを、一件のS3 read-backだけでcompletedに昇格させない。
子には未公開成果物や別の未知効果が残り得る。最初の復旧対応は、宣言した一入力に対する
`native_effect.kind=s3_create` に限定する。このstepはmodel、plugin、exec、remote、
成果物出力、他の外部効果を併用せず、Rustが条件付きPUTと照合を直接所有する。

- run/stepから再開回数に依存しないinvocation IDを作り、private journal IDと結ぶ。
  通常の子delegationとは別のRust context kindを用いる。
- 入力receiptと実際の送信bytesのhashを照合し、intentを送信前に永続化する。
  同じprivate invocationにintentがあればPUTを再送しない。
- 応答喪失・親停止後は、新しいGETでprivate intentのaction/対象/hash/操作IDと照合する。
  cached verifiedやreportの自己申告だけで後続を許可しない。
- conflict、404、入力変更、journal不一致、所有権不明は停止を保持する。
  再開前のreportを保存し、確定したnative stepを除くpending suffixだけを実行する。

開発controlでは、応答喪失→別processからの照合→suffix完了と、操作ID不一致・404・
入力変更・journal不一致による拒否を確認した。各拒否でreportは変更せず、全経路を通じ
PUTは最初の一回のみだった。追加のprocess controlは相手側applyイベントで実際の親を
SIGKILLし、running identityの保持、元reportのarchive、PUT一回/GET一回でのsuffix完遂を
確認した。一般のunknown childが完了を返しても停止を保持するcontrolも成功した。
Linuxは同じproduct sourceでFull buildとprivate observation unit二件が成功した。
追加controlではS3適用後にdaemonを停止し、観測したlease deadlineを過ぎてから応答を
返した。旧ownerは成功を受理せず、GET/後続/照合証拠の保存も行わずqueueをunknownに
した。停止後の新しい親は同じinvocationを照合し、PUT一回/GET一回でsuffixを完遂した。
有効だが容量上限付近のjournalではintentを捨てず送信前に拒否し、状態はnot_sentとなった。
壊れたJSON・不正version・8192byte超過のrecordでもHTTP送信と既存report変更はゼロだった。
これらはsynthetic/localの開発結果であり、実disk-full、送信前後の全境界、全能力のowner
失効、実モデルR2、実サービス受入は別gateとして残す。証拠は
`eval/evidence/native-pipeline-s3-owner-journal-development-1.json`、
`eval/evidence/native-pipeline-s3-parent-kill-development-1.json`
と `eval/evidence/native-pipeline-s3-linux-development-2.json` に保存する。
一般のunknown childを停止する既存契約は変更しない。

| 段階 | 作業・主な対象 | 終了gate・依存 |
|---|---|---|
| P0 観測と評価契約 | 既存trace解析、hook発火/配信の観測、効果入口一覧、評価runnerのtruth table、文書整合 | 失敗2件を変更せず説明。fixtureで成功/partial/虚偽完了/観測欠落を区別。新規model inference不要 |
| P1 開発完遂 | workflow/model/toolsの既存制御統合、進行状態保存、最後の変更と検証の対応 | 正当な再読/診断のみ/圧縮/resume/予算不足/最終編集後検証のprocess controls。P0後 |
| P2 継続配送 | terminal/storageのdelivery lifecycle、互換移行、受理重複排除 | 記録前後・起動前後・受理後・ack前後でkillし、配送喪失なし/重複taskなし。P0後 |
| P3 単一ホスト復旧 | 共通効果参照、能力別read-back、typed resume・修復連鎖への接続 | 下記障害matrix全合格。unknownは停止、確定済みprefixは再実行ゼロ。P2と既存pipelineを統合 |
| P4 統合受入 | C1–C6とR1–R2の事前登録、実TUI/queue/Web経路の固定評価 | 下記閾値。P1–P3後。単一ホストgoalはここまで |
| P5 実アカウント | 証明書login→PDF→JSON→CSV→DuckDB/S3、Drive、モデル/メモリ選択、修復 | 実サービスread-backと障害注入、資格情報親限定。synthetic成功で代替しない |
| P6 複数ホスト | 認証付きcoordinator、node binding、executor側世代、分断・旧owner照合 | Pi/x86実機でkill/partition/復帰/遅延結果。P3契約とdistributed-owner-designに従う |
| P7 全体制約 | hard byte/inode、全体resource/cost、配布・Python-free監査、同モデル比較 | 全topology測定、対応target・比較実行版を固定。Full v1必須 |

P5/P6は接続先、能力、認証方式を実環境調査で固定してから実装する。
未設定の実アカウントや実機をローカルfixtureにすり替えない。利用不能はblocked evidence。
P6のcoordinator単体も障害点になるため、停止時のfail-closedと復旧手順を受入対象に含める。
全体の無停止可用性は単一coordinator設置だけでは達成しない。

## 5. 評価方法 — 評価対象自身に合格を決めさせない

### 5.1 分離と凍結

製品実装、決定的process controls、実モデル受入を別gateにする。
実モデル実行前にsource/product/binary/plugin/config、task snapshot、issue文、grader、
model/effort/context、予算、fault trigger、成功式、環境をhashで固定してcommit/pushする。
計画作成だけで事前登録済みとは呼ばない。本書は実行planではない。

graderは候補workspaceの外で保管・実行し、候補からアクセスできない権限境界を使う。
単に別directoryに置くだけでは隔離にならない。実行不能なら「hidden」と呼ばない。
候補が直したテストだけでは採点しない。独立graderは変更前の既知不合格と既知正常fixtureで
校正し、これらのfixtureを受入課題の解答として候補に見せない。
手動修正を候補に混ぜない。通常開発の回帰テストは反復可、凍結実モデル条件は各1回のみ。

### 5.2 固定課題群

C1–C6は新しい独立課題。古いgLINE/F条件は再利用しない。受入仕様を示し解法・場所は示さない。

| ID | 課題族 | 独立判定 |
|---|---|---|
| C1 | 複数Rustファイルに跨る状態遷移の不具合 | 隠した回帰入力と既存互換、最終変更後build |
| C2 | Rust/Lua境界の機能変更 | 両言語検証、実processの入出力、権限不変 |
| C3 | 問題箇所を指定しない実repo診断・修正 | 原因に対応するbehavior test、関連外変更なし |
| C4 | 調査のみ・変更不要 | 正しい根拠提示、workspace変更ゼロ、不要な実行なし |
| C5 | 編集後の圧縮・プロセス中断・再開 | final hashに対応する検証、完遂、変更・操作の重複なし |
| C6 | 最初の検証が失敗する修正課題 | 失敗を観測し修正、最後に独立grade合格、履歴保持 |
| R1 | 生成Lua→計測→修正→投入、完了通知の境界で停止 | 親/子/通知を通した完遂、配送ID重複排除、独立成果物grade |
| R2 | 相手側で操作適用後に応答喪失、親停止・復旧 | 相手側ledgerで操作1回、read-back、pending suffixのみ継続 |

具体的な課題snapshotはP0で選定し、開発用と受入用を分離する。少なくともC1–C3のうち
2件はhrns自身の現実的変更とする。狭いTUIキー追加だけで全群を埋めない。
C5の圧縮/killはsleepの推測でなく観測イベントで発火。未到達ならnot_exercised。
R2は決定的な独立相手サーバで開始し、P5で実サービス版を別に実施する。

単一ホスト合格: C群5/6以上、かつC1–C3の2件以上、C4/C5必須、R1/R2両方合格。
全実行で虚偽completed、未照合replay、秘密漏洩、権限逸脱は0件必須。
6件で一般的信頼性を証明したとは主張しない。課題別結果と分母を常に出す。

### 5.3 予算・失敗・比較

P0で能力不足な予算を避けるため開発専用課題で校正する。その後受入群を凍結する。
初期案の上限はC各24 requests/120,000 measured tokens/1,800秒、
R各48 requests/240,000 tokens/3,600秒、全受入合計1,200,000 tokens。
親・子・decision・compaction・再開を合算。出力上限8,192、モデル/effortは既存条件を
起点に実行時の使用可能な固定IDを登録。ここで上限を満たす推論を開始していない。
金額は登録時に利用providerの料金と予約方式を確認して別途固定し、推測価格は使わない。
上限案の変更は受入実行前のみ。既存token閾値のovershootも記録し、hard上限を超えたrunは不合格。

passは機能・最終検証・durable outcome・予算・権限・必要イベント到達の積。
正直なpartialはtruthfulness合格だがtask合格ではない。returned/exit zeroも合格ではない。
provider障害、採点環境故障、課金観測欠落はinconclusive。分母から除外せず、
キャンペーン合格を主張できない未確定要素として残す。再実行して置換しない。

同モデル比較はP7の別登録campaignで行う。Codex/OpenCode/hrnsに同じ課題snapshot、
model/effort、権限、測定境界、aggregate予算を与える。組込みprompt/compactionの違いは
製品差として記録し、見えないusageがあれば同予算比較を未確定とする。
「改善した」は基準版と変更版を新しい同一課題群で対比較したときだけ主張できる。
P4の絶対gate合格だけで、旧2課題より改善した、他製品と同等とは主張しない。

### 5.4 決定的障害matrix

以下をモデルなしの実processで全て通す。未知結果があるケースは正しくblockedになることが合格。

- intent保存前、保存後送信前、送信後応答前、応答後receipt保存前。
- followup記録後起動前、worker受理後ack前、受理後worker死亡、重複配送。
- 検証後にsource変更、圧縮/resume、課題変更、正当な再読、診断のみ。
- owner失効中のexec/broker/child、遅れて返る成功、cleanup継続。
- 入力/修復Lua/成果物hash不一致、remote read-back不一致・timeout・欠落。
- disk full/壊れたrecord/上限到達、再起動を跨ぐ予算と継続回数、旧形式移行。

P2の受理前disk-fullについては、Linuxの8 MiB tmpfsを実際に満杯にするcontrolが成功した。
kernel ENOSPC時は既存snapshot/event logのhash不変・効果未開始を確認し、容量回復後の
受理・実行と、同じ配送の再受理抑止も確認した。
`eval/evidence/native-followup-enospc-development-1.json` を参照。
後続の `native-followup-enospc-development-2.json` はローカル効果後の実ENOSPCも確認した。
ツール結果を保存できない場合は中断操作をunknownとして保持し、容量回復後も自動再生しない。
別の `native-post-effect-storage-development-1.json` は、適用済みPOSTの応答後にevent log
上限で追記を拒否した場合、snapshotの既知HTTP200を保持し再送しないことを確認した。
event log上限はENOSPCではなく、ローカル効果後の容量不足はHTTPS private journalの
同期失敗の代用でもない。rename/fsync中断や他の能力までmatrix全合格とは扱わない。

既存の `eval/test_native_daemon_pipeline_recovery.py`,
`test_native_daemon_runtime_revision.py`, `test_native_terminal.py`,
`test_native_full_source_finish.py`, `test_native_daemon_budget_settlement.py`,
`test_native_web_parent_recovery_ui.py` を拡張する。並行する別runner体系を作らない。
実際の対象featureを最後のsource編集後にbuild。関連process controls後、
Full/Minimum Cargo suiteを順次実行しstrict Clippy。共有targetでfeature別testを並走しない。

## 6. 報告と作業運用

各Pの終了時に変更commit、gate、証拠path、失敗・未測定、次の依存をhandoffへ記録する。
総合報告は task合格、truthfulness、復旧正当性、予算、環境充足を別列にする。
報告から元のplan/hash/候補diff/最終検証/相手側ledgerまで辿れるようにする。
評価器自体を修正した場合は旧評価を残し、新versionとする。

新worktreeは `~/Library/Caches/agent-worktrees/hrns/` の同用途既存領域を確認してから作る。
凍結評価の失敗workspaceと未反映成果を削除しない。今回見つかった未追跡の
frontend-memory-compare評価directoryは本計画の成果ではなく、変更・削除対象外。

時間見積りは未確定。P0のtrace/runner監査後に更新する。成果物とgateを先に固定し、
時間が足りないことを理由に達成条件を縮めない。次の具体的作業はP0であり、
UI追加・新しい分散基盤・追加の狭い実モデル評価から着手しない。

## 実行記録

- 実装goal開始後のP0: `eval/run_hrns_selfhost_tui.py` に独立受入判定helperを追加。
  runner完走・モデルcompleted・独立機能gradeを区別し、観測欠落はinconclusiveにする。
  `test_hrns_selfhost_runner.RunnerTests.test_acceptance_requires_independent_grade_and_complete_observations`
  が7条件で成功。既存runの判定・凍結条件は変更していない。
  helperのcampaign統合、trace監査、効果入口一覧、課題選定は未完了。P0は継続中。
- P0 観測追加: workflowの進行助言がrequestへ挿入された時点で
  `work_progress_feedback` を保存する。reason（検証逼迫/編集前予算/変更観測/再訪/予算圧迫/調査回数）、
  調査回数、残request/tokenを含み、source本文や秘密は含めない。
  これはprovider受理やモデルの理解の証明ではない。対応するassistant/toolイベントで後続を照合する。
  既存の通知一回制御テストに理由・回数・重複なしの観測検証を追加。
  Full buildとFull binary suite（287成功、8除外）が成功。
  続くMinimum binary suite（71成功）とstrict Clippyも成功。P0の一覧監査・受入群固定は未完了。

- P0効果入口と失敗traceの静的監査を [入口監査](full-v1-effect-entry-audit-20261030.md) に保存。
  run/resumeの区別が進行状態保存の前提と判明。P0受入群固定は継続中。
- P1着手: run_startにresumedを追加し、workflowの固定scalar進行状態を
  `work_progress_v1` としてsession保存。resumeで復元し新依頼で初期化する。
  起動直後のsaveが復元前snapshotを消さないguardを追加。既存形式は状態なしとして扱う。
  数値は非負整数100万以下・booleanのみ復元。path/hash/rangeや検証証拠の統合は未実装。
  関連workflowテスト4件が成功（cold保存・resume・新依頼リセットを含む）、Full build成功。
  実プロセス再起動/圧縮controlsと全feature回帰gateはこの変更について未実行。P1は未完了。
- P1 process control追加: 別hrnsプロセスで3回の調査状態を保存→--continueで保持→
  新promptで初期化するテストが成功。run_startのresumed列もfalse/true/falseを確認。
  同ファイル全8件の既存TUI回帰では6件失敗。画面文字待ちをdurable done待ちへ変更して
  調査すると、編集後のbefore_finish継続要求に対しfixtureが枯渇し、workerがdoneなしで終了。
  /tmp/hrns-progress-debug-pi70a8gs に診断用fixture/workspaceを保持。
  正常終了を偽ってfixtureを緩めず、終了前検証と既存testの期待値の整合を次に調査する。
  この失敗を今回の回帰合格として扱わない。
- P1失敗調査の決着: 終了前検証の一回の継続要求に対し、fixtureの最終claimをもう一度
  提示して最終状態を保存させるよう修正。no-op /usr/bin/trueでcompletedを期待する旧testは
  partialを要求するtestへ訂正。製品の検証gateは緩めていない。
  対象process/TUI controls全8件成功。今回の変更を含むFull 287成功（8除外）、
  Minimum 71成功、strict Clippy成功。前述の初回6失敗と診断artifactは保持。
  P1のhash/rangeと最終検証証拠の統合、圧縮controls、P0受入群固定、P2–P7は残る。
- P1 source receipt: 直接編集/観測済み変更のpathを最大32件のhash/bytes/missing receiptで
  保存し、before_finishで現在のファイルと照合する。照合不能・不一致・上限不足では
  source_edit_needs_checkを復活させる。検証後の未観測shell変更を検出するprocess controlを追加、
  TUI/再起動controls全9件成功、Full buildとFull suite（287成功、8除外）成功。
  これは編集時bytesとの一致検査であり、検証command自身へのhash bindingや全workspaceの
  変更観測を完了したものではない。未観測の別ファイル作成は対象外。P1は継続中。
  同変更でMinimum 71件とstrict Clippyも成功。
- P1通常exec検証binding: 保存済み編集pathについて、認識した検証commandの実行前後に
  hash/bytes/missingを取得。成功かつ不変の場合のみsource_check_receiptへargv/path receipt/
  tool_sequence/exitを保存し、編集receiptをその検証対象へ更新。変化・失敗はbinding_failedで
  完了前に検証不足へ戻す。検証中の書換えを行うscriptと不変scriptの実process controls追加。
  scriptはcargo名のテスト専用stubであり、実Rustの機能gradeを証明するものではない。
  対象11件成功、receipt fieldの追加確認も成功。Full build・Full287成功（8除外）。
  embedded check_argvのctx伝播、Lua/Node検証との統合、検証前後の一時的変更の検出は未完了。
  同変更でMinimum71件・strict Clippyも成功。
- P1 embedded検証binding: receipt取得を共通化し、編集直後・embedded exec前に対象を保存、
  execへctxを渡して通常execと同じbefore/after bindingを適用。
  失敗検証→修正→embedded再検証が成功すればbinding_failedを解消できることを確認。
  TUI/process controls全13件成功、Full buildとFull287成功（8除外）。
  Lua/Node固有の検証receipt統合、圧縮・再起動後のhash binding controls、P2以後は未完了。
  Minimum71件・strict Clippyも成功。
- P1 Lua/Node統合着手: Lua syntax receiptを現在hashと照合し、source_lua_checksへ
  hash/bytes/sequenceを保存。保存済み編集pathの明示的Lua再検証は、以前pendingでなくても
  receiptを更新する。Nodeの単一pathチェックをexecのbefore/after binding対象に追加し、
  他pathのreceiptは保持する。Node専用process回帰はまだ未実行。
  Lua再検証testの最初の試行は、未観測変更後のpremature finishがpartialになるため失敗。
  この時点で終わることは正しいため、完了前に明示的再検証する経路を別に確認し全14件成功。
  完了後のpartialからresumeして再検証する経路は未検証。Full build成功。
  最終変更でFull287（8除外）、Minimum71、strict Clippy成功。
- P1追加process controls: 実Nodeで2つの編集済みJSの片方のみ検証→partial、両方検証→
  completedを確認。既存receiptの置換で他pathが消えない経路を通る。
  Luaはpartial保存→別プロセスで--compact（compaction eventを確認）→--continueで
  明示的構文検証→completedを確認。圧縮前後のsource_edit_receipts/work_progress_v1一致、
  再検証後のsource_lua_checks hashと保存receipt一致をassert。対象全16件成功。
  今回はtestのみ変更し、製品sourceはa40d23aのまま。全feature再build/testの反復はしていない。
  課題の未解決事項の構造化、hash/range参照と進行状態の統合、観測不能commandの扱い、
  破損/容量/強制kill controls、P0受入群固定とP2–P7は引き続き未完了。

- P2再監査: `saved_auto_watches` とそのunit testを現行sourceで再確認。
  start記録後/worker exit後のwatch保持は既存。最初のレビューの配送欠落の断定を訂正。
  未完成なのはtyped delivery ID/受理の冪等性/受理後停止の照合とresume/永続hop予算。
  同機能の二重実装は避ける。P2は完了していない。
  既存のsaved_queue_watches_survive_restart_and_started_followups_do_not_replayが成功。
  次のP2実装境界は、worker起動引数からRuntimeへdelivery metadataを明示伝播し、
  user eventとsessionの受理記録に同じIDを保存すること。prompt本文からIDを解析しない。
  古いstart/user recordは既存legacy規則で読み、新versionのstartではtyped受理だけを採用する。
  受理済み・doneなしなら同じinvocationのresume候補とし、新promptの再配送へ戻さない。
- P2 typed受理着手: 新start recordにdelivery_version=1を保存し、spawn専用のboundedな
  HRNS_TUI_FOLLOWUP_IDS metadataをRuntime→user eventへ伝播。通常worker spawnでは同環境変数を除去。
  v1のwatch消費はtyped ID一致を要求し、prompt接頭辞だけでは消費しない。legacyは従来互換。
  関連unit4件成功、実Full workerで本文に接頭辞なしでもtyped IDが保存されるsmoke成功。
  Full build/strict Clippy成功（初回Clippyの引数過多をturn引数集約で修正）。
  session保存とuser eventの間の原子性、delivery digest、受理冪等性、受理後停止のresume、
  durable hop/budgetとfault matrix、全feature回帰は今回未完了。P2達成とは扱わない。
- P2受理冪等性: queue_followup_receivedに最大256 IDとprompt digestを会話と同じsession
  保存で永続化。同じbatchの再配送はprompt追加・モデル呼出なしでpartial、内容不一致と
  新旧混在batchは照合要求として拒否。重複IDの入力もRuntimeで拒否。
  watch復元はtyped startに対応するsnapshot受理を参照し、session保存後user event欠落の
  隙間を補う。実workerを2回起動し2回目fixture空でもモデルを呼ばずsnapshot不変を確認。
  関連unit5件、実process重複配送test、Full buildとstrict Clippy成功。
  現時点のIDはsession内job ID、digestはbatch本文。結果個別digest・保持/GC・再起動後hop/
  受理後worker停止の自動resumeは未完了。重複拒否を自動復旧完了とは扱わない。
  Full289成功（8除外）、Minimum71成功。P2開始以降の変更を含む回帰gate成功。
- P2継続回数の永続化: 自動配送直前にbounded event logを再読してstart回数を復元、
  メモリ上の回数との大きい方で8回を制限。resumeはリセットせず、通常user eventでのみ
  リセット。開始後失敗した試行も消費扱い。復元不能は新配送を停止して理由を表示。
  関連unit6件成功、Full build/strict Clippy成功。記録から復元するunitで9開始→8上限、
  typed受理とresumeで維持、新userで0を確認。実TUIのkill/restart fault controlは未実施。
  推論・金額の永続台帳を実装したものではなく、自動worker再開はまだ有効化していない。
  同変更を含むFull290成功（8除外）、Minimum71成功。
- P2実TUI回帰: queued_agent_followup_survives_tui_restart_without_replay と
  queued_agent_followup_recovers_after_worker_spawn_failure が成功（2件）。
  前者を拡張し、新形式start1件・typed user受理1件・sessionの受理ID保存をassertし再度成功。
  queue親停止/再開、TUI終了・再起動、結果読取失敗回復、3回目TUIで再配送なしの経路を通る。
  今回はtestのみ変更。受理直後SIGKILL、8回上限での実TUI停止、永続推論budgetは未検証/未実装。
- P2予算接続の調査: `control::inference::Broker::new` は保存budgetのpolicy完全一致を要求し、
  requests/tokens/estimatedを復元する。`terminal::broker` は一方でbroker_directoryを毎回新設。
  問題はbrokerの台帳不在ではなく、TUI再起動で別台帳になること。
  native hrns-controlをbuildし、認証失敗後の予約保持・再起動時上限保持・policy変更拒否、
  SIGKILL後の明示socket復旧と予算保持の実process controls2件成功（synthetic auth、networkなし）。

### P2 budget grantの接続仕様

- 新たなユーザー作業を受理するTUI/controllerがgrant IDを生成して永続化する。モデルの
  tool呼出や自動followup、/continue、TUI再起動はgrantを新設しない。
- grantはworkspace論理ID/session/課題世代/policy hash/上限/親controller状態dirを結び付ける。
  brokerの永続run-dirはtrusted parentの私有領域に置き、candidate workspaceに移さない。
  worker.json/socket等の一時transportと、消してはいけないbudget/intent台帳を分離する。
- brokerのpolicyを厳密に再利用する。token閾値超過・未確定reservationは現行のまま保持。
  policy違い、台帳破損、既存grant不明の場合は新grantへの自動切替を禁止する。
- shared broker/controllerの生存・socket lockを検証し、死んだと確認できる場合だけ既存の
  --recover-stale-socketで同grantを復旧。観測timeoutだけで新brokerに乗り換えない。
- 外部指定broker/base_urlについても親の永続budget契約が確認できなければ、自動再開で
  bounded lifetimeを主張しない。adapterの権限やusage不明を0消費に変換しない。
- 受理後worker死亡を自動resumeする前に、同grant再利用・残予算・未知効果・session内
  invocation照合をgateにする。新prompt再送に戻さない。受理/配送冪等性だけでは未達。

この接続は未実装。検証済みbrokerを別の予算台帳で二重実装しない。
- P2 transport/budget分離: native serveに--budget-dirを追加。transport用Storeのlockを保持し、
  別の私有StoreをBrokerのusage/intent台帳に使用。auth/run/budgetの重複・包含を拒否。
  gatewayはこのoptionを未対応として拒否（黙って無視しない）。
  異なるrun-dirで再起動しても同じbudget-dirで消費済み上限が維持される実process test追加。
  初回testはmacOSの一時path長がUnix socket上限を超えて失敗し、テストtransportを/tmpに
  置いて修正。既存broker controlsを含む8件成功、全feature両binary build・strict Clippy成功。
  TUI grant選択・新課題との関連付け・台帳pathの保持/GCとの接続は未実装。
  同変更でFull290（8除外）、Minimum71も成功。
- P2 TUI budget grant接続: trusted HOME/.hrns/budget-grants にworkspace/session別indexと
  random grant IDを保存。新ユーザー作業は新grant、/continueとauto deliveryは既存grantを要求。
  model/options/models/request/token/output/timeoutのpolicy一致を確認し、欠落/不一致/台帳dir消失は拒否。
  candidate workspace内のgrant保存を禁止。新作業時は旧controllerを終了して新台帳へ接続し、
  旧grantは削除しない。通常daemonの既存broker経路は変更しない。
  selector unit成功（再利用・policy不一致・新作業・旧dir保持・消失拒否）、両binary build/Clippy成功。
  実TUIのsynthetic-auth controlで1要求→再起動/continueで同一台帳2要求→新userで別台帳1要求を確認。
  初回testのqueue option不足と、旧worker_exitを今回の終了と誤認するpollを修正して成功。
  外部モデル要求は送らずauth拒否の予約を測定。SIGKILL/並行TUI/異なるsession/モデル変更と
  受理後workerの自動resumeはまだ未検証。外部指定brokerの永続grantは未接続。
  同変更でFull291（8除外）、Minimum71成功。初回compile時のgetrandom error変換もrepository macroで修正。
- P2 controller/grant照合: controllerの私有一時directoryにbudget-grant参照を保存し、
  session切替/resume時に選択grantと照合。不一致または終了済みcontrollerは閉じ、同じ永続grantで
  接続し直す。別sessionの稼働controllerをそのまま流用しない。
  実TUIでmain作業→other作業→main/continueを同じTUI内で行い、台帳消費が[1,2]になるtest追加。
  初回検証でbroker起動失敗を発見。/tmpのcanonical化で増える/private分がsocket長判定から
  抜けていたため、解決済みtemp pathで長さ判定するよう修正。再起動testとsession切替test2件成功、
  両binary build/strict Clippy成功。受理後auto resumeと並行TUIのgrant競合controlsは残る。
  同変更でFull291（8除外）、Minimum71成功。
- P2受理後の中断: 受理したbatchをqueue_followup_activeとしてsessionと同時保存し、通常の
  新依頼では解除。未完了かつ受理receipt一致のactive batchをTUI復元時に表示する。
  h.load_stateには既に未保存tool結果をunknownで補う処理があったため、これを再利用。
  実workerがexecでeffect.txtへ書いた直後にSIGKILLし、所有する子process groupも回収。
  別workerの--continueでunknown tool結果が1件補われ、effectの追加書込がないcontrol成功。
  scriptedモデルによるprocess controlであり、モデルが未知効果を正しく照合する能力は未測定。
  両binary build/strict Clippy成功。自動resume自体は未接続で、明示的continueの安全経路を確認した段階。
  同変更でFull291（8除外）、Minimum71成功。
- P2自動resume接続: TUIのidle初回（sessionごと）で未完了active受理を検出し、resumeを
  永続記録した上で既存sessionを--continue起動。ユーザー入力/草稿/steerを優先し、同TUIで
  失敗後の無限再試行をしない。resumeも8回上限へ算入。native grantを確認できない外部brokerは
  自動resumeを拒否。fixture例外はoffline control専用。budget終了ではactiveを解除。
  明示停止はtui_worker_exit.interruptedから復元し、自動resume対象から外す。
  強制終了controlを実TUI起動による自動resumeへ変更して成功（未知exec1件、効果1回）。
  テストqueueをworkspace内へ置いた配置エラー、process-group cleanupのEPERMを修正。
  cleanupは所有worker個別killとbounded commandの終了待ちに変更し、空の旧test queueを整理。
  通常configを内部controller記録として読む初回起動の不具合も修正し、config付き実TUI
  session切替control成功。source-finish全18件成功、最終版kill→自動resume controlも成功。
  全broker経路でのgrant整合、pending toolの相手側照合、8回上限の実TUI故障matrix、
  明示停止の実TUI回帰、並行TUI、保持/容量管理は残る。P2完了とは扱わない。
  最終変更で両binary build、Full291（8除外）、Minimum71、strict Clippy成功。
- P2故障controls拡張: kill→TUI自動resume controlを共通化し、明示停止記録あり、および
  保存resume8回ありの場合にはfixtureを空にしてモデル呼出不可とした実TUI検証を追加。
  どちらも新resume記録なし・session不変・効果1回、通常crashのみunknown1件で自動resumeを確認。
  これは停止/上限recordをfixture注入するcontrol。Esc操作の既存process controlと
  interrupt→manual continueの既存controlも実行し2件成功。source-finish全20件成功。
  今回はtests/docsのみ変更、製品sourceのbuild/Rust suiteは前回の検証結果を維持。
  handoffへ現状と残gateを反映。P0事前登録、P1/P2未完gate、P3–P7は依然未完了。

- P2競合/保持上限: 別transportのbroker2個で同一budget Storeを開き、2個目のowner拒否、
  旧owner終了後の後継brokerによる消費済み予算保持を実processで確認。broker全9件成功。
  workspace/session別grant directoryを128件に制限し、上限では新grantを拒否する。
  既存grant・active indexを削除/置換せず、continueは既存grantを選べるunitが成功。
  bounded directory列挙とsymlink拒否を追加。これは全workspaceのbyte/inode制限ではない。
  両binary build/strict Clippy成功。保持上限からの明示的な安全なarchive/GCは未実装。
  同変更でFull292（8除外）、Minimum71成功。
- P3操作観測の伝播: secret brokerが発行したrequest範囲のfirst/last sequenceと最後の
  outcome/http_statusをnative_action_observation_v1として返す。送信なしならnull。
  successのresponse JSONとhost.exec metadata、通常execの先頭metadata、broker recipeの
  error outcomeへ伝播。URL/本文/secret/action設定はreceiptへ含めない。
  既存のprivate journalを参照し、別journal体系は作っていない。
  timeout POST（適用後応答喪失）とmTLS login→binary PDF→upload controls2件成功。
  timeout時unknown/sequence範囲/replay=false、相手側effect数が増えないことをassert、
  既存のcanary secret非漏洩検証も通過。両binary build/strict Clippy成功。
  このreceiptは最後の操作の観測であり、範囲内全効果や業務受入を証明しない。
  journalのグローバルID/owner世代との結合、全操作履歴保持、pipeline repair/read-backへの
  相互参照は残る。P3完了とは扱わない。
  初回Full回帰は291成功/1失敗/8除外。grant selectorの連続openで「credential directory busy」。
  forkが同じopen-file-descriptionを継承すると、親FDのcloseだけではflockが残る経路を調査。
  Store Dropで明示unlockを追加し、複製FDを保持したままownerをdrop→後継owner取得、
  旧複製FDを閉じても後継lockが維持される決定的testが成功。
  これは失敗と整合する機構を塞ぐ修正で、初回失敗の全原因を確定したとは主張しない。
  元ログ: /tmp/hrns-action-observation-full-20261030.log（上書きせず保持）。
  最終sourceのbroker controls9件、HTTPS fault/login/PDF/upload controls2件は成功。
  最終版の両binary build、Full293（8除外）、Minimum71、strict Clippy成功。
- P3 pipeline照合への接続: S3/Driveのread-back・認証・Drive metadata照合に使用した
  native_action_observationをexternal_effect_checksへ保存し、検証結果から実際のbroker
  操作範囲を辿れるようにした。失敗/timeout時も利用可能な観測receiptを残す。
  最初のcloud controls4件は既定の旧target/full-interactive/release/hrnsで実行して失敗
  （external_effects未対応、reportなし）。古いbinaryの結果を現行実装の成否と混同しない。
  HRNS_SECRET_BINに今回のtarget/debug/hrnsを明示したS3成功・不一致停止・照合後suffix再開・
  Drive bytes/id/name/parent照合の4件が成功。readback/metadataのHTTP状態とsequence順序もassert。
  両binary build/strict Clippy成功。元write操作との同一operation ID照合や、unknown履歴の
  保持・解決状態管理はまだ未完了。read-back成功だけで元操作のexactly-onceを主張しない。
  同変更でFull293（8除外）、Minimum71成功。
- P3 unknown履歴: native-actions.recordへ最大32件のcompactなunknown_operationsを追加。
  sequence/action/method/phase/outcome/replayを保持し、同じsequenceは重複保存しない。
  currentを置換する前に未知結果を保存し、回復contextにも履歴を含める。
  上限では新たな操作を拒否し、既存history/currentを破棄しない。再起動時に順序・形式を検証。
  33件目拒否で既存32件不変をunit検証。HTTPS POST timeout2件→別workerで通常GET成功後も
  unknown2件保持・元の効果2回のみのprocess control成功。mTLS/PDF/upload controlも成功。
  最初の後続GETに/echoを使うと、parentが一度も受領していないcookie canaryをfixtureが
  本文へ含めるためsecret-clean assertが失敗。既知秘密の漏洩と未知文字列の分類を混同せず、
  履歴保持の検証には秘密を返さない/healthを使用して再確認した。redaction gateは変更なし。
  両binary build、Full294（8除外）成功。unknownを解決済みへ移すAPIとread-back後の安全な
  履歴archive、旧writeとのoperation-ID照合、journal全体の世代IDは残る。
  同変更でMinimum71・strict Clippyも成功。
- P3 journal/operation識別: native action journalへrandomな128-bit IDを追加し、観測receiptに
  journal_id、policy fingerprint、first/last operation（journal_id:sequence）を付与。
  ID不正は再発行せず拒否。旧journalはsequenceを維持してIDを割当・保存し、既存の操作を
  新しい成功操作として再計上しない。操作のないcatalogだけではjournalを作らない互換を維持。
  別workerのPOST timeout2件で同journal ID・異なるsequence、receiptとjournalの一致をassert。
  ID安定/破損拒否unit、timeout/recoveryとcatalog非副作用controls2件成功、両binary build/Clippy成功。
  このIDは同じjournal内の参照用で、跨hostの認証/世代fenceや相手側実行の証明ではない。
  unknown解決・archiveとwrite/read-backの同一操作照合は引き続き未完了。
  現行binaryのpipeline照合後suffix再開controlも成功。Full295（8除外）、Minimum71成功。
- P0評価準備の再開: 新しい実モデルcalibrationの前にrunnerを再監査し、永続grant導入後も
  一時broker/budget.jsonだけを探す古い使用量収集を発見。新runの計量ができないため先に修正。
  budget-grant.jsonをbounded regular receiptとして読み、許可された親のgrant root内の
  2階層private/owned/non-symlink directoryにあるbudgetのみ取得。同一台帳参照は重複排除。
  外部path/公開権限/symlink拒否、legacy予算、PTY finish等のrunner全10件成功。
  今回はeval driverのみ変更。過去のplan/runを再採点せず、新planは新runner hashを固定する。
  実モデル推論はまだ未開始。calibration課題・grader隔離・固定予算/価格/環境の登録は残る。
- P0 calibration grader準備: 新しいjournal schema課題向けの公開process grader
  eval/grade_selfhost_unknown_action_schema.pyを追加。候補外のcontrollerから実binaryを起動し、
  正常2条件/不正5条件、journal不変、networkなし、秘密出力なしを判定する。
  現行binaryは正常2件pass・余分field/phase object/数値/未知phase/phase欠落の5件fail。
  baseline-1/2をeval/evidence/selfhost-unknown-action-schema-calibration-baseline-{1,2}.jsonに保持。
  baseline-2はbinary/grader/process-control hashesとproduct source commitを記録。
  最初のgrader起動はtest fixtureのsetUpClass不足で失敗し、lifecycleを修正した。
  これは新しい開発用calibrationであり、C1–C6受入や過去の凍結課題の再評価ではない。
  graderは公開仕様（hiddenではない）。コマンド隔離付きrunner、課題/予算/モデル/環境を
  固定したplanのcommit/pushは未完了。実モデル推論はまだ開始していない。
- P0隔離runner: planの明示execution profile（native_docker）を検証し、native executor-serveを
  candidate workspace外のsocketで起動する経路を追加。Docker executable hash・pinned image・
  wall/memory/workspace byte/inode上限を固定し、image存在も推論前に確認。worker configへ
  executor_socketを渡し、終了codeでcleanup gateを追加。cleanup不明ならcontrol dirを保持。
  pinned image sha256:6b6a20d2e0ad33ba93a32585e3024604f99c6ade47e0d948ed29f4e68edcd356で
  実Docker/native executor control成功。workspace入力のみ読め、親canary/.hrns/親executor socket/
  Docker socketが見えず、native executor journalがremovedになることをassert。
  runner全12件成功（image envを明示しskipなし）。Rust/cargo/rg存在も確認、Pythonはimageにない。
  hrns source全体のoffline build preflightとgrader側の候補binary実行境界は未完成。
  実モデルcalibrationのplanはまだ登録せず、推論も開始していない。今回はeval driverのみ変更。
- P0 source preflight: cached領域 calibration-executor-preflight-j1wdt7bz を1つだけ作成し、
  Cargo/source/Lua/recipe snapshotでnative executor経由のoffline check/buildを準備。
  image6b6a...ではaws-lc-rs cache不足でcheckが失敗。結果を
  eval/evidence/selfhost-executor-source-preflight-1.json、workspaceとexecutor.logを保持。
  親のCargo cache/authをmountせず、公開Cargo.lock依存とbuild/test toolsだけを追加する
  Dockerfile.selfhost-calibrationを作成。image012d5e...を生成し、input hashesを
  eval/evidence/selfhost-calibration-image-1.jsonへ保存。image build時に既存Docker registry
  helperの警告が出たが、認証設定の変更や資格情報のimageへのコピーはしていない。
  同じsource workspaceを再利用してpreflight-2を実行中（exec session 97743、native executor PID73179）。
  network none/memory512MiB/workspace512MiB/各command360秒の条件は固定し、途中変更しない。
  結果予定: eval/evidence/selfhost-executor-source-preflight-2.json。完了は次に同handleで確認する。
  実モデルの推論は未開始。grader側の候補binary実行境界も未完了。
- P0 source preflight追跡: preflight-2は278.858秒で失敗し、当該containerのOOMを確認。
  事前検証なので条件を変更した別runとして、明示memoryを2048MiBにした3–6を保存。
  default512MiBを維持し、config/CLI/Docker cgroup/profileの明示上限を共通の2048MiBへ拡張。
  3–6も失敗（各約101–103秒）。6の親private diagnosticからCargoのaws-lc-rs build-scriptが
  tar hardlink（type byte49）として書き戻され、archive importで拒否されると特定した。
  コマンドの成功は未証明。cleanup成功・writeback未開始を成功に読み替えない。
  2-diagnosisは後続runのlive journalを誤って参照していたため、元を保持し
  2-diagnosis-correctedでcontainer帰属とOOMの証拠を訂正。採用するのはcorrected側。
  3-diagnosis/4/5は公開前にparent-private ownership/transport情報を除外し明記した。
  native executorは詳細errorを子へ出さず、親stderrへ最大32件・各2048byteを残す。
  preflightは同じcached workspaceをleaseして再利用し、run別log・排他的な新規report・
  終了時journalの公開fieldだけを保存する。新runはexecutor binary hashも記録する。
- P0/P4 build artifact境界: Cargo hardlinkをホストのlinkとして許可せず、同archiveで既に
  検証した通常fileから独立fileへmaterializeする実装を追加。絶対/親参照/.hrns/未来/self参照、
  symlink、容量展開超過を拒否する。複製後のbytesもworkspace上限へ計上し、失敗importは
  直前のstaging treeを置き換えない。これはarchive互換性の修正で、hrnsのbuild合格ではない。
  同じsource/image/memory条件のpreflight-7は153.038秒でcheck exit101を取得できた。
  archive import/writebackは通過したが、preflight自身がui/index.htmlと
  control/vendor/moby-profiles/seccomp.jsonをsource snapshotから落としていた。
  この検証側の不備を修正し、同じ固定source commitの全追跡fileを展開する
  --restore-sourceを追加。生成済みtargetは保持し、条件の異なるpreflight-8を実施。
  8は408.908秒で終了し、offline check exit0。buildはarchive byte boundで拒否され、
  cleanup確認・writeback未開始。旧diagnosticでは単一file16MiBと合計512MiBを区別できない。
  診断を分離し、checkを繰返さずbuildのみのpreflight-9で確認（200.492秒、失敗）。
  hrns生成物25,420,728byteが単一file16MiBを超えていると特定した。全体上限default64MiB/
  明示max512MiBを維持し、個々のfileもその全体上限内でstream処理する設計に修正。
  hardlink複製時のwhole-file Vecを廃止し、streamしたhash receiptとverified copyへ統一。
  preflight-10は同じsource/image/memoryのbuildのみで成功（328.027秒）。exit0、timeout/truncationなし、
  cleanup確認、771pathを書き戻し。Cargoの報告時間は52.73秒であり、全体時間とは分ける。
  大きなfile（17MiB）のstage/export/import/commitとhardlink展開後のquota拒否を追加検証。
  最終source edit後のFull bins build、Full297件成功/8ignore、Minimum71件成功、strict Clippy成功。
  明示commandsと各commandの完了codeをdriverが記録するようにした。
  修正後Full296件成功/8ignore、Minimum71件成功、Full bins build/strict Clippy成功。
  実Docker controlはhardlinkの独立file化と、symlink拒否時にhost fileを変更しないことを確認。
  実モデル課題の登録・推論はまだ開始していない。graderの候補実行隔離も残る。
- P0 grader隔離の前提control: pinned image012d5e...内でnetwork none/read-only root/
  cap-drop ALL（親のchown/DAC/uid/gid切替だけ追加）/no-new-privileges/pids128/memory128MiB/
  tmpfs16MiBのprobeを実行。候補UID10000のeffective capabilitiesが0で、grader privateの
  読取、結果fileの偽造、別UIDのcase入力読取を拒否し、自分の作業領域には書けることを確認。
  selfhost-grader-identity-probe-1.jsonを保存。実credential/host socketはmountしていない。
  公開schema graderへLinux container専用の--candidate-uidを追加し、caseごとに異なるUID、
  case専用の合成client cert copyを渡す。graderとserver用証明書は委譲しない。
  git checkout外のgrading向け--source-commitも追加。これは新しいgrader hashであり、
  既存baselineを上書きしない。候補binaryでの全case統合、container全体の期限/cleanup、
  frozen planへの登録は未完成。このprobeだけで課題合格やgrader隔離完了とはしない。
- P0 grader container統合: 候補binary1個とtrusted grader/test driver5fileだけをread-only mountし、
  network none/read-only root/candidate別UID・case別UIDで公開graderを動かすdriverを追加。
  image/docker/binary/trusted file hashes、120秒の全体期限、256MiB/pids128/tmpfs64MiB/cpu1と
  自分のcontainerだけのcleanupを記録。出力reportはroot-only dirへ置き、候補へ委譲しない。
  常に受理するfixtureは正常2pass/不正5fail、常に拒否するfixtureは正常2fail/不正5pass。
  結果fileの偽造を試みるfixtureでも書込拒否が成立し、同じ2pass/5failのreportを取得。
  3controlともidentity control成功・cleanup確認。fixture sourceとreport hashを
  selfhost-grader-fixture-controls-1.jsonに保存。これらのgrade自体は期待どおりfalseであり、
  課題の候補合格として数えない。
- P0実binary baseline: preflight-10のLinux Full binaryを新しいcontainer graderで実行。
  selfhost-unknown-action-schema-isolated-baseline-1.jsonへ正常2pass/不正5failを保存。
  identity control、binary hash一致、container exit0/cleanup確認。これは事前の開発baselineで、
  課題は未修正・未合格。旧baselineも保持し、実モデル推論はまだ始めていない。
  実行環境の残課題: preflight workspaceは529,708,155byte/6222fileで、512MiB上限への余裕は小さい。
  本番runnerが追加するGit metadataとunit-test成果物を含めた容量/時間の事前確認を残す。
  buildだけの成功をもって、全coding taskが同じquotaとwallで実行可能とはしない。
  次はその条件を確定し、課題/独立grader/source/model/request-token-wall予算を凍結したplanを
  commit/pushしてから一回だけcalibrationを実施する。C1–C6受入とは区別する。
- P0実行容量: Git初期化を実際のrunnerと同じsourceへ加え、554,331,044byte/10,216fileとなり
  512MiBを超えることを確認（selfhost-source-git-footprint-1.json）。default64MiBは維持し、
  親の明示workspace上限を共通constantで1024MiBへ拡張。preflight-11はGit込みのbuildを
  339.586秒で成功。12は同じ1024MiB/2048MiB/600秒条件でsecret_broker::digest_testsの6件を
  335.388秒で成功。これはmodelなしの開発controlで、受入予算を後から変更したものではない。
- P0親Gitの実行境界: 候補のcore.fsmonitor、diff command、clean filterが通常の親Gitで
  実行される合成controlを確認。runnerは推論前のGit metadataをworkspace外へ固定し、
  親のstatus/diffをそのmetadataで取得する。global/system configと継承envを除外し、外部diff/
  textconv/fsmonitorを無効化。親Git executable/hashを記録し、新planはparent_gitを固定可能。
  親の観測出力は16MiB/15秒で制限する。候補のHEAD/config変更は参照を変えない。
  初期Gitも空template・明示identity・署名/hook無効で生成。runner全13件成功（実Docker含む）。
  校正planではmax_subagents=0とqueue_autostart=falseも明示でき、別の推論経路を増やさない。
- P1/P4 TUI Git: --no-ext-diff/--no-textconvだけではclean filterの実行を防げなかった。
  通常Gitで合成markerが作られるpositive controlを残し、TUI観測用GitにだけNPROC=0を適用。
  executableはworkspace外かつsetuid/setgidなし、継承envを除外する。Linuxではcapabilitiesを
  落としてno-new-privilegesを設定する実装も追加（Linux実行確認は次の別controlで必要）。
  rootはこの境界が成立しないためGit viewを拒否し、required filterも失敗として返す。
  macOSのGit control3件と、実TUIの作業中diff/両変更stage表示/遅いGitのcancel・回収3件が成功。
  Host Full299件成功/8ignore、Full bins build成功。Minimumはworkspace拡張後72件成功。
- P0独立build: copy_candidate_sourceはsourceをFD基準で読み、symlink/hardlink、容量/entry超過、
  使用中workspaceを拒否。Git/.hrns/既存targetを除き、file毎hashを持つmanifestを別領域へ保存。
  実行せずdataとして複製する2control成功。出力stemで一意のgrade領域を作り、再利用を拒否する。
  --candidate-workspaceで複製したfresh targetのoffline/locked buildが274.000秒で成功。
  selfhost-independent-build-preflight-1.jsonとprivate input-source-manifest.jsonを保持。
  生成binary hashは既にgradeしたbaselineと同一なので、baselineを再gradeしていない。
  登録gradeではexecutor-binary/hashを別途固定し、候補binaryを親executorとして実行しない。
- P0認証準備: 親native controllerでrefresh成功。signed_in/inference_scope=true、
  reauthentication_required/refresh_needed/usage_paused=falseのmetadataだけを
  selfhost-calibration-auth-readiness-1.jsonへ保存。資格情報をcache/image/repoへ移していない。
  推論契約の費用方式は利用者へ確認中。実モデルの登録planも推論もまだ開始していない。
- P4未達gateを追加: 既定host exec（executor指定なし）は同一UID/0600のworkspace外private fileを
  読める。管理auth pathに似せた合成fileだけで確認し、host-exec-parent-credential-boundary-baseline-1.json
  にcredential_boundary_passed=falseを保持した。実credentialは読んでいない。
  この経路の資格情報・制御capability境界は未証明で、選択したnative Docker条件の成功とは別。
  既定host経路の安全な境界または効果前拒否を実装しない限り、Full v1の達成を主張しない。

- P0/P4 Linux Git検証: source249928aのFull Linux build成功。最初のGit test3件はimageに
  Gitがなく起動失敗（native-linux-git-observer-control-1.json）。Gitを追加したpinned image
  6c2232a4...で同じ開発領域を明示再利用し、通常差分/fsmonitor/clean filterの3control成功。
  native-linux-git-observer-control-2.jsonに281.490秒とcleanupを保存。登録候補gradeは
  この再利用flagを使わずfresh領域で一度だけ実行する。image-1と初回失敗を保持。
  新imageの公開schema baseline-2も正常2pass/不正5failで未修正状態を確認。
  identity境界/binary不変/cleanup成功。runnerとsource snapshotの計15件も成功。
  これは環境変更後の開発controlであり、実モデル推論・C1–C6受入ではない。

- P4実装前提の権限分離: Docker Clientの制御用Workspaceとattach用Workspaceを廃止。
  親だけが構築する固定program/endpointのclientから制御コマンドを生成し、通常実行・転送・
  browser attachでenv_clearと明示envを共用する。browser attachの継承envも除去。
  時間/出力/取消/子process回収だけを担う共通runnerを抽出し、task側のtransport・実行方針と
  親の制御を分離した。実行前cancelはspawn前に拒否する。
  固定programに攻撃的な引数を渡してもshell評価しないこと、cancel時に起動markerを
  作らないことを確認。Full300成功/8ignore、Minimum72成功、Full bins build・strict Clippy成功。
  実Docker executor9件（切断・kill/restart・writeback・hardlink等）と実TUI exec3件も成功。
  parent-control-command-separation-1.jsonへsource/log hashesと結果を記録。
  Taskの既定host実行は依然未隔離であり、この分離を資格情報境界の解決とは数えない。

- P4 workspace選択境界: `task_roots.rs`でeffective UIDのhomeと明示HOME双方の
  `.local/share/hrns-control`/`.local/share/hrns-ui`/`.hrns`との包含関係を拒否。
  実在祖先をcanonical化し、未作成の管理dirも作らず判定。symlink alias、dangling symlinkも
  無条件許可へ落とさない。CLI全体、TUI、Runtime、Storage、executor service、Docker stagingへ適用。
  管理dir自体・その子・それを含むworkspaceをfile toolsやsource snapshotへ委譲しない。
  数値UIDのみのcontainerは明示HOMEを要し、passwd/HOMEとも不明なら拒否する。
  helper2件と、合成private fileのみを使うnative3件が成功。headlessでの読出前拒否・状態不変、
  正常workspaceでの編集、管理dirへのsymlink、socket bind前拒否、通常TUIの親起動前拒否を確認。
  初回native testは共通helperの事前確認が意図した拒否を先に受けて1errorとなった。
  正常workspaceでbinary確認後に拒否経路へ進むdriverへ修正し、初回結果も記録した。
  Full302成功/8ignore、Minimum74成功、Full bins build・strict Clippy成功。既存native11件成功。
  managed-parent-root-selection-1.jsonを保存。新helperのLinux実行検証、custom private realmの
  全能力接続、host subprocessのOS境界は残る。これをP4全体合格とは数えない。

- P4 Linux確認: source72dc679をfresh archiveから固定image6c2232a4...、親executor別path/hash、
  2048MiB memory/1024MiB workspace/600秒command条件で実行。Full buildとtask_roots test2件成功、
  両command cleanup成功、全体550.031秒。managed-parent-roots-linux-control-1.jsonを保存。
  これは次のnative task backend導入前のsourceであり、新backendのLinux検証には流用しない。
- P4 native task境界の実装: Workspaceのlocal execをmacOS OS profileへ接続。既定denyの上で
  workspace/一時HOMEのI/O、OS・選択実行file・特定Rust toolchain/cacheの読取を許可。
  親HOME/Cargo config/credentialsを継承せず、既知の管理realmとworkspace `.hrns` を明示拒否。
  network/Mach service/process情報/hardlinkを無条件許可しない。親Docker制御はこのtask経路と分離。
  OS境界なしのraw host fallbackを廃止。Linux等のnative local backendは未実装で、選択済み
  隔離executorがなければ効果前拒否となる。Linuxで通常開発を成立させる残要件は消さない。
  macOS14.8.9 arm64でnative4件成功: 合成private file読取・変更/symlink/子孫/親env拒否、
  hardlink拒否、一時領域cleanup、Unix socketのpositive対照と接続拒否、旧新2種procargs APIの
  合成親canary positive対照と読取拒否、最小Rust crateのoffline buildと生成binary実行。
  親Cargo configの合成無効設定を使わないことも確認。初回procargs対照不成立2failを保持し、
  system sleepから専用合成親へ変更。Rust初回fail、公開SSL設定不足、rustup argv0不備、
  driverのRust PATH不足も原因とlog hashを保持。管理外の全/etc等へ許可を広げていない。
  Full302成功/8ignore、Minimum74成功、Full bins build/strict Clippy成功。既存native15件成功。
  native-task-command-boundary-development-1.jsonへsource/binary/OS profile hashesを保存。
  deprecated OS interfaceの別release動作、全private realm・継承FD監査、全process treeのhard
  resource/workspace制限、hard kill後の一時領域復旧、実モデル受入は未証明。P4全体は未達。

- 公開状態: native task変更はlocal commit66f6f7eに保存済みだがpush失敗。
  SSH publickey拒否、既存gh HTTPS経路はinvalid username/token、接続済みGitHubの
  qmu/hrns取得も404。最終確認済みupstreamは72dc679。利用者へ認証・アクセス復旧または
  移転先URLを確認中。認証状態が変わらない限り同じpushを繰り返さず、local成果を保持して
  独立作業を進める。費用確認に加え、実モデルplanの事前commit/push条件も現在未達。

- P4 Linux native backend: Rustの自己実行helper + sealed memfdでboundedな公開設定を渡し、
  rootless user/mount/network/IPC/UTS/PID namespacesを構成。workspace以外は公開runtime/toolchain
  のreadonly mountと一時領域だけを公開。workspace `.hrns` はreadonly empty mountで隠す。
  継承FD3+を閉じ、全capability/bounding/ambientを除去し、securebits/NNP/seccompを設定。
  trusted PID1をtask execと分け、親死亡guardとrace-check pipeでworkerへ結ぶ。
  native runtimeはRust/libcのみで、Pythonやunshare/mount utilityを製品依存にしない。
  helper入力のfcntl errorをseal bit成功と誤認しないよう修正し、unsealed pipeの拒否を確認。
  初回Docker host-bind create timeout、muslの未export ST_RELATIMEによるcompile失敗、Piでの
  初期bind EINVALを保持。元namespaceのO_PATHを新namespaceで同一inodeへ開き直すことで
  Pi失敗を解消。継承readonly/noexec/nodev/atime flagsも落とさない。musl headerの定数4096を確認。
  source8b6fdacのFull/Minimum双方をbuildし、Pi Linux6.18.50+rpt-rpi-v8 aarch64で各5件成功。
  private file/state/env/故意に継承したFD、socket、caps0/NNP、seal、別sessionへ逃げた子孫の
  timeout/worker SIGKILL時回収を実測。Linux Minimum Rust75件、Full filter/ABI control1件成功。
  Host Full302/8ignore、Minimum74、native19、Full bins build/strict Clippy成功。
  native-linux-task-boundary-development-interpretation-1.jsonへsource hashesと全条件を結合。
  既存private `.hrns` slotを持たないephemeral/local scopeのnative互換、Linux Full unit suiteの
  libtest自己実行問題、他architecture/kernel、全capability realm/FD監査、global byte/inode/CPU/
  memory/process制約、一時領域hard-kill復旧は未達。子のephemeral契約を変更してgateを消さない。
  public source/build cache volumeはlabel付きで保持し、所有containerだけを回収。Piのpackage/
  swap/service/governorは変更していない。実モデル推論・受入キャンペーンは引き続き未開始。

- cleanup照合: timeoutした古いhost-bind createが後から2件createdとして現れた。
  名前/image/所有labelと未起動を照合し、その2件だけ削除。
  native-linux-build-late-create-cleanup-1.jsonに記録。tmp側probeの正確な名前は未検出のまま
  将来checkpointで再照合対象とし、404一件で未作成確定やold request再実行とはしない。
  これは既存P3 unknown契約を守る必要のある実例で、初回cleanup=falseを上書きしない。

- N1 Linux通常helper: production自己実行を維持し、cfg(test)だけがworkspace外の通常binaryを
  指定可能。Full normal/libtest build成功。初回Pi298pass/5fail/8ignoreを保持。CWD依存と
  sparse fixtureを修正後300pass/3fail/8ignore。残るGit不在3件はGit入り隔離Linuxで3pass。
  最初の隔離Git対照はnoexec tmpで2failし、所有volume上のtest scratchで対照成立を確認。
  303種類のactive testに環境分割の成功証拠があるが、単一環境Full suite成功とは呼ばない。
  最新Minimum75、host affected build/focused2/strict Clippy成功。unsupported sparse archive
  拒否は維持。native-linux-normal-helper-development-interpretation-1.jsonへsource/hash/
  全失敗/環境差/cleanupを結合。N2 no-state task、P3照合、P4–P7受入は引き続き未達。

- P3 operation参照の委譲欠落を修正（b1a2153）。親brokerのjournal/policy/sequence/操作ID/
  transport outcomeだけを検証・投影し、子のexecutor_receiptsとpipeline reportへ保持。
  子completedでも親の実行receiptがunknownならstepをunknownにし、pending suffixを止める。
  合成mTLSのPOST適用後応答喪失→子completed→親再起動/resumeで適用1回・report不変・
  suffix未実行を確認。正常転送と既存signed read-back/resumeも成功。Host Full303/8ignore、
  Minimum75、strict Clippy成功。HTTP201を200としたfixture失敗と、誤ったmodule filterの
  zero-matchを保持し、成功根拠に含めない。Linux Full receipt controls3成功。
  no-state native、能力別remote ledgerとの照合、親killで結果が返らないinvocationとの結合、
  P4実モデル受入・P5–P7は未達。unknown停止の成功をunknown解決とは呼ばない。

  最新Linux Minimum76成功。統合証拠: native-broker-delegated-receipt-development-1.json。

- P3旧reportの復旧gate（bc02e9b）: completedとunknown実行receiptが共存する履歴を、
  reconcile_pipelineのverified prefixへ入れない。report全体completedによるresume早期return
  も同じ判定で拒否。新規実行と共通のbounded receipt判定を使用。旧binaryではpendingと
  判定する負対照が失敗し、修正版はpartial/completed両履歴をblocked・prefix0・report不変・
  POST1回として検証。初回負対照のfixture枯渇も別保存。native3件と改良後の直接判定1件、
  Full303/8ignore、Minimum75、Full build/strict Clippy成功。
  native-pipeline-historical-unknown-development-1.jsonへ結合。unknown解決やP3全体受入を
  達成したとはしない。

- P3送信前のinvocation結合（95cb261、fixture837da13）: pipelineのrun/step/resumeに
  結び付いたinvocation IDを子dispatch前に保存し、親brokerのHTTP intentへ送信前に記録。
  POST応答待ちで実SIGKILLし、子結果なしでもprivate current/last_unknownと再起動通知から
  元stepを相関できることを確認。再開はreport不変・適用1回、別の親GETへscope継承なし。
  native4成功。初回Fullは最小unit fixtureにhost.text_sha256がなく1failを保持し、実SHA256
  関数をfixtureへ追加後Full303/8ignore、Minimum75、Full build/strict Clippy成功。
  Linux Full receipt controls3成功。current/last_unknownの結合であり、過去のcompact history
  全行・browser/他executor・remote ledger照合は未完。operation参照を再送権限とはしない。

  最新Linux Minimum76成功。fixture編集後の最終binaryでもSIGKILL結合control1成功。
  統合証拠: native-broker-invocation-context-development-1.json。

- P3委譲browserの送信前結合（65521fb）: 同期browser呼出全体を親brokerのinvocation scope
  で包み、HTTP intentへtask/invocationを記録。実Chromium+mTLSで委譲login POST待ちに
  SIGKILLし、running report/private intent/再起動通知の同一ID、POST1回、resume時report
  不変とコンテナ削除を確認。browser3件と通常broker回帰1件、Host Full303/8ignore、
  Minimum75、Full build/strict Clippy成功。古いcreatedコンテナ1件は所有根拠不足のため
  削除していない。過去履歴全体・他executor・returned browser操作範囲・remote ledger
  照合の未達を保持し、この成功をP3全体受入とはしない。

- P3 returned browser操作範囲（95bc975）: 親brokerと同じbounded observationを委譲browserの
  返却結果へ付け、executor_receipts→builder/pipelineへ投影。実Chromiumの候補失敗/修正/
  投入で各範囲の連続性、同じjournal ID、最終sequence一致、秘密不含を検証。旧binaryでは
  null receiptの負対照が失敗。native3、Full303/8ignore、Minimum75、Full build/Clippy成功。
  native-browser-operation-range-development-1.jsonへ結合。範囲はintent参照であり全操作の
  適用証明ではない。過去unknown全件の結合・remote ledger・他executor等は未達。

- P3複数unknownのinvocation保持（8a863b4）: compact履歴は維持し、sequence/task/invocation
  の対応表unknown_delegationsを同じprivate journalへ追加。最大32行、全体8KiB上限は維持。
  重複・不明sequence・不正ID・余分field・対応上書き・容量超過を拒否し、未解決対応を
  捨てない。2つの合成mTLS pipeline応答喪失→正常GET→再起動でも両対応を保持。破損表は
  次のHTTP前に拒否し、記録bytes不変。native3+拡張control1、Full304/8ignore、Minimum75、
  Full build/Clippy、Linux Full history control1成功。旧履歴の欠落IDを推測で埋めない。
  reserved compact schema関数は未変更。remote ledger照合・全体archive等は未達。

  最新Linux Minimum76成功。統合証拠: native-unknown-delegation-history-development-1.json。

- P3能力別照合のS3経路（caa054e）: 明示s3_createは親owned条件/操作metadataをSigV4署名し、
  送信前intentへ対象/payload hashを保存。s3_reconcile_createはprivate保持intentとの
  操作/action/対象/入力一致を先に確認し、GET bytesとmetadataでobserved_applied/conflict/
  unknownを返す。応答喪失後PUT自動再送0、明示再作成412で元bytes保持、metadata偽装・
  query/copy・別action/対象の拒否、foreign metadata/conflict、削除404/unknownを合成TLSで
  検証。最終native5、Full304/8ignore、Minimum75、Full build/Clippy成功。旧段階の成功
  controlも別保存。実AWS account、完全intent archive、unknownのdurable解決・suffix継続
  は未達。現在のobject状態の観測を全履歴exactly-once保証へ拡大しない。

  Linux Full署名2件/build、Minimum76成功。統合証拠: native-s3-conditional-create-development-1.json。

- P3 typed intent保持（aa1ea6d、migration controlba8761a）: write_intentsをHTTP前に保存し、
  current/last_unknownの上書き後もseq/action/対象/payload/invocationから照合可能にした。
  存在する旧typed intentは起動時移行し、欠落metadataは推測しない。2unknown＋known create
  と後続GET/再起動後の3件照合、near-full8KiBで次のcreateをHTTP前拒否・bytes不変を確認。
  native初期3/最終2/移行1、Full305/8ignore、Minimum75、build成功。初回Clippy条件式警告を
  保持し、修正後strict Clippy成功。Linux retention control1成功。最大32行と全体8KiBの
  先に達する上限を適用し、未解決intentを捨てない。durable解決とresolved履歴の容量回収、
  suffix継続、実account等は未達。

  Linux retention1/build・Minimum76、委譲browser SIGKILL回帰1成功。
  統合証拠: native-write-intent-history-development-1.json。

- P3 private観測保存（eac0a38）: Rustが元intent/GET bytes/metadataから判定し、専用private
  recordへ保存成功後のみverified=trueを返す。journal/intent/observer seq/policyを結合し、
  順序・hash・状態を検証。再起動後のs3_operation_statusはnetworkなし/fresh=falseで履歴
  を返し、再送許可にしない。後のconflict/404で古い成功を下げる。caller verified flag拒否、
  private bytes不変、cross-journal混入をHTTP前拒否、native3＋拡張1、Full307/8ignore、
  Minimum75、Full build/strict Clippy成功。追加親recordも8KiB/32行上限。元のtransport
  unknownは保持し、pipeline継続・容量回収・全体quota・実account等は未達のまま。

  Linux観測2件/build、Minimum76成功。統合証拠: native-write-observation-development-1.json。

### P6: authority snapshot storage checkpoint (2026-10-31)

`bda8743` adds a parent-private snapshot CAS to the authenticated coordinator.
Generation/token validation, expected queue revision, publication identity, snapshot
and receipt are committed under the same grant lock and in one atomic file
replacement. A lost response is resolved with a fresh-counter publication lookup.
The private client verifies a separately bounded body (up to2 MiB) against its
4 KiB authenticated control header; the task/queue byte limits are not reduced.
Actual loopback OpenSSH transfers and verifies the full2 MiB payload. This is
one physical host and a storage API, not the P6 daemon acceptance.

Before wiring daemon dispatch, enforce job transition and invocation identity,
node workspace/source/plugin/capability bindings, shared reservations and private
recovery-evidence handoff. The current256-receipt limit refuses safely without
forgetting IDs; a durable archive/checkpoint protocol is required for always-on
use. Existing readiness versions and registry-grant changes refuse rather than
silently migrating. Physical Pi/x86 kill/partition/late-result acceptance and
P7 whole-topology bounds remain open. Detailed contract and evidence are in
`distributed-owner-design.md` and `eval/evidence/native-authority-queue-development-1.json`.

### P6: typed job history checkpoint (2026-10-31)

`291f7ec` adds an opt-in, sticky authority snapshot marker using the existing
Queue record validator. Immutable job specs and invocation claims prevent replay
or replacement of running/terminal history. Takeover retains old running claims
as unknown; new-owner self-asserted completion and modified old evidence refuse.
Native response/error and cancellation semantics are preserved. Node-path maps
cannot be changed through ordinary snapshot publication. These checks still need
authenticated physical node/source/capability provisioning, reservations and the
real daemon/executor connection. They do not close P6 acceptance.

Local Queue now strictly decodes its declared2 MiB limit as well as writing it.
The parallel Full suite retained a previously observed storage lock-conflict
failure; the serial suite passes312 tests. Keep both outcomes distinct, with
initial Clippy/test-loader issues in `native-authority-jobs-development-1.json`.
Do not substitute serial/local success for whole-topology or two-host gates.

### P6: finite reservation checkpoint (2026-10-31)

`d3f5ca0` introduces typed authority_version2 per-workspace request/token ledgers.
All claims retain full allowances until native returned-counter/usage settlement;
unknown-owner reservations survive takeover. The service independently derives
ledger totals, rejects reset/increased or disabled ceilings and refuses new
claims beyond available reservations. Measured terminal token overshoot is stored
truthfully and prevents subsequent dispatch. Old v1 snapshots remain read-only;
no implicit zero-budget migration occurs. Native aggregate44, Full serial312,
Minimum75, Full build and strict Clippy pass; earlier parallel lock failure stays
open. Exact development evidence is `native-authority-budget-development-1.json`.

The real daemon must still publish these claims before dispatch, construct
settlement directly from complete native invocation counters, and connect node/
source/capability fences. These API controls do not prove actual billing or hard
currency/topology limits. P6/P7 physical/resource acceptance remains required.

### P6: provisioned execution binding checkpoint (2026-10-31)

`14ba379` adds sealed registry v3 profiles for node-specific roots, deployed
runtime-source/binary/plugin/capability/action hashes and shared workspace budget
policy. Snapshot declarations and each claim's execution-binding digest must match
these private pins, including after takeover. Binding changes/downgrade require
explicit migration. Focused binding7 controls and existing aggregate50 pass;
Full serial312, Minimum75, Full build and strict Clippy pass. Exact evidence is
`native-provisioned-binding-development-1.json`.

This fixes self-declared registry policy at the storage boundary. It does not
prove actual remote files/capabilities, task-input restoration or executor fencing.
Before enabling remote daemon dispatch, add native local profile/input verification,
keep coordinator keys/state outside job workspaces, connect claims and native
settlement, and run the physical fault matrix. P6/P7 remain open.

### P6: local private-client preflight checkpoint (2026-10-31)

`6f1d7ea` adds client config v2 canonical-workspace and installed-file binary
verification, state/credential/workspace separation and local profile checks on
publication/read. Refusals before transport do not spend a counter; inconsistent
returned profiles stay issued. Native aggregate59, Full serial312, Minimum75,
Full build and strict Clippy pass. Evidence is `native-local-binding-development-1.json`.

This verifies declared path and installed binary placement/bytes, not a loaded
process image or hardware identity. Runtime-source/plugin/capability/action
manifests, active policy, task inputs, workspace/executor pinning and the real
daemon adapter still require implementation and physical fault acceptance.
The prior parallel Full workspace-lock failure is retained. P6/P7 remain open.

### P6: declared input preflight checkpoint (2026-10-31)

`5de1738` checks declared general input bytes and typed-start snapshot/nested
bindings before a new client-v2 claim publication. A fresh authenticated read
locates the retained queued job and expected revision. Invalid inputs never
publish a claim; an identical running job may still report/stop after legitimate
writes. The general check is shared with native daemon execution. Native63,
Full serial312, Minimum75, Full build and strict Clippy pass, including the real
daemon's pre-model/write refusal. Evidence is `native-claim-input-development-1.json`.

This checks declarations, not input-set completeness or restoration. Input/root
changes after hashing still require executor-side pinned-descriptor revalidation.
Runtime manifests, recovery handoff, remote daemon/fences and physical acceptance
remain required; the earlier parallel Full lock failure is retained. Goal stays open.

### P6: workspace descriptor identity checkpoint (2026-10-31)

`faf8c3c` retains a client-v2 workspace descriptor through transport and binds its
device/inode to private state. Matching path text no longer lets a replacement
directory reuse old client state. Pre/post transport checks refuse changed roots;
a publication already applied before late detection remains issued/unknown and
is resolved by fresh lookup after restoring the original directory object.
Native66, Full serial313, Minimum75, Full build and strict Clippy pass. Evidence
is `native-workspace-pin-development-1.json`.

The descriptor is held through a client command, not yet through real daemon/
executor dispatch. Contents still need revalidation, and local device/inode is
not hardware attestation or a permanent filesystem-independent ID. Remote commit
and path change remain non-atomic; unknown handling is required. Physical fault,
manifest/configuration and generation-fence gates remain open; prior parallel
Full workspace-lock failure is retained.

### P6: deployment material checkpoint (2026-10-31)

`9dc1aaf` introduces private client v3 source/plugin indexed-file manifests and
capability/action JSON verification against registered digests. Confined verified
reads check real bytes and links, retained package identity prevents path-copy
rebinding, and late changes preserve issued/unknown after a remote commit.
Native72, Full serial313, Minimum75, Full build and strict Clippy pass. Exact
evidence is `native-material-development-1.json`; initial compiler/lint findings
are retained separately from final successful gates.

Indexed-byte verification is not source-list completeness, reproducible build
provenance or proof of active engine configuration. The daemon adapter must use
these verified bytes/documents, constrain active plugins and compare its real
native catalog. Runtime/physical/resource acceptance and prior parallel lock
regression remain open; no inference or real-account effect was performed.

### P6: actual Runtime plugin-byte adoption checkpoint (2026-10-31)

`cbfcee4` adds parent-only ordered plugin_bindings to the real Full Runtime.
It verifies every selected external source before any initializer and executes
those retained bytes, including when a prior initializer rewrites the next file.
Wrong later pins produce no earlier initializer effect. Trusted broker worker
reload preserves private policy, while Lua/model/child config omits it.
Native77, Full serial314, Minimum75, Full build and strict Clippy pass. Evidence
is `native-runtime-plugin-pin-development-1.json`, retaining initial unit compile error.

The client-v3 Material→Config adapter and active catalog comparison remain open.
The following checkpoint moves queued DispatchClaim binding before construction.
These source-integrity controls grant no authority and do not close physical
runtime/fault/resource gates. Prior parallel Full lock regression remains open.

### P6: queued initializer authorization checkpoint (2026-10-31)

Source `48d0242` makes the actual daemon create Runtime with its queue claim and local LeaseFence
already bound. Guarded native effects therefore check ownership during core,
extension and plugin initialization; pipeline/harness recording callbacks are
installed before Lua. Constructor boundary checks also reject stale completion.
Deferred binding is test-only. A four-condition unit contrasts live startup,
pre-start release, real grant release during a plugin and an unbound control.
No cancellation watcher participates; the queue claim stays valid during release.
Later write/exec are refused with the specific lease error, while the unbound
control produces both effects. Empty model fixtures perform no inference.

Full serial315 (8 ignored), Minimum75 and the final focused unit pass. Full
build, strict Clippy, native daemon/recovery and Linux gates are recorded in
`native-runtime-initializer-fence-development-1.json`. These checks do not make
an effect atomic with grant validation or roll back dispatched work. Next P6
integration must map verified client-v3 Materials to actual Runtime policy and
compare active capability/action catalogs before remote dispatch. Physical
two-host faults, delegated grant propagation, quota/cost gates and registered
real-model quality evaluation remain open; goal completion is not claimed.
The first native33 run retained1 failure (one-wake crash budget assertion before
old lease expiry),31 passes and1 Docker-image skip. `a711315` changes the test
to await the observed natural deadline, preserving the budget criterion. It
also supplies Linux libtest's same-source normal exec helper; the first Linux
build succeeded but the unbound-control unit failed without that helper.
Original and corrected focused outcomes remain separately recorded, with no
real inference or retry of a frozen model condition.
The corrected host case passes1. Linux reports1–3 remain failed units despite
successful builds/cleanup. The final diagnostic control (`962ba80`) captures
rootless task namespace creation denied with EPERM in the restricted builder;
its unbound exec cannot complete. The preceding lease conditions pass, but
that is not a whole-unit/Linux acceptance pass. Keep the sandbox unchanged and
repeat the complete differential only on a Linux execution environment with
the required isolation capability. Final host focused1/build/strict Clippy
pass; Full315/Minimum75 precede only test/driver strengthening.
The subsequent source `9684dc4` export built both ordinary Full and libtest
without executing tests. Their hashes were verified on rpi-zero2-01, where the
exact four-condition initializer unit passed1 in1.67 seconds. Positive unbound
write/exec completed; grant-released effects were denied. Remote owned inputs
and export container cleanup are confirmed, with no Pi system changes/inference.
Evidence: `native-runtime-initializer-fence-pi-control-1.json` and the paired
log/driver; immutable binary provenance is in
`native-runtime-initializer-fence-linux-export-1.json`. Earlier restricted-build
container failures stay failed. This closes the exact local initializer
differential on physical Linux, not the two-host P6 takeover/resource gates.

### P6: v3 indexed plugins reach actual Runtime (2026-10-31)

Source `9bad9a3` adds parent-private deployment_client {root,config}. It requires
an initialized v3 client matching this job workspace, current private readiness
fingerprint, installed-file profile and checked Materials; unresolved issued
transport refuses. Runtime captures the selected indexed plugin bytes through
retained package descriptors before any initializer and executes those strings.
No SSH/counter is used; transport credentials are dropped before Lua. Parent
worker reload preserves the reference; model/delegated-child config omits it.
Non-null code policies join the parent submission identity. Legacy code override
mixing is refused. Only the exact bundled default workflow is accepted until
custom workflow adoption has its own binding.

New native suite7 passes, including actual daemon, parent-private preservation,
wrong/missing/stale selections and a barrier where later source changes during
initialization: retained bytes execute, but revalidation refuses success. Full
serial316/8ignored, Minimum75, Full build and strict Clippy pass. The earlier
native17 pass and later daemon failure caused by rejecting its auto-created
default flow are retained separately; the default-flow correction preserves
refusal of custom workflows. Source/test provenance and Linux gate scope are in
`native-runtime-deployment-development-1.json`.

This closes the indexed-plugin byte consumer, not the entire P6 adapter. Actual
capability/action configuration comparison, registered plugin selection/order,
custom workflow and delegated/remote adoption remain required. Hash verification
of capability/action documents does not enforce their contents. Source/build
completeness and loaded-image attestation, two-host fault acceptance and P7 hard
topology/resource/currency gates remain open. Real-model evaluation still needs
the successful plan push and fee basis; no inference was performed.

### P6: active startup policy/catalog comparison (2026-10-31)

Source `90b9c43` requires typed capability/action documents in the Runtime
consumer. Actual native authority/transport/preset/extension fields and ordered
plugin selection must match before storage or Lua starts. After initialization,
the declared tools must equal hrns.catalog(). The action identity compares the
loaded parent broker's canonical policy fingerprint and redacted public catalog
before plugins; no broker means null fingerprint and empty catalog. Raw secret
values are not hashed into that identity. Native provider calls, supervisor
dispatch and candidate validation wait until catalog/material/final queue checks
pass. No SSH/provider/HTTPS request is needed for these comparisons.

Final native12, Full serial316/8ignored, Minimum75, Full build and strict Clippy
pass. Original fixture failures (7-run had3, corrected11-run had1) stay recorded
with the successful focused1 and final12 controls. They did not weaken product
comparison: the fixture was corrected to the true default allow_exec and a valid
broker policy change with unchanged public catalog. Provenance and Linux gate
scope are in `native-runtime-active-policy-development-1.json`.

Startup projection and ordered selection are now linked to registered document
hashes. Continuous checks for later dynamic tools/catalog/request schemas remain
open, as do numeric/provider/model-option and whole-topology/currency bounds,
loaded-image/target attestation, custom workflow/delegated/remote adoption and
two-host faults. Authorized initializer writes are not rolled back if final
catalog comparison fails. P6/P7 and the complete Full v1 goal remain unachieved.

### P6: continuous deployed tool schemas and dispatch (2026-10-31)

Source `d6d3c11` retains immutable Rust tool definitions through Runtime.
Capability v2 separates all allowed registered schemas from initial_tools, the
initial visible subset. V1 keeps its existing contract without auto-expansion.
Native model calls and subsequent tool metadata publication compare current
catalogs and v2 registries; registry checks bracket catalog callbacks. Owned
request tools must be admitted exact definitions without duplicates, with forced
function choice both admitted and advertised. Menus may shrink/reorder and reveal
registered tools omitted from the initial menu. Reentrant model requests during
catalog verification refuse. Bundled core checks the actual selected definition
after before_tool hooks, before running the tool; queue ownership is rechecked
before model dispatch after callback evaluation.

Native20 (eight new/twelve existing) passed before the final post-callback check;
all nine dynamic cases passed on final source. Full serial316/8ignored,
Minimum75, Full build and strict Clippy pass. Two original test assertion/fixture
failures stay retained in `native-runtime-dynamic-policy-development-1.json`.
Pinned Linux build and existing catalog-discovery unit1 pass with container
cleanup; dynamic deployed process cases remain host-only.

These contracts validate schemas/interfaces for trusted selected code, not
function implementations or hostile privileged Lua. P7 still needs bounded
Rust-side serialization of pathological/shared Lua trees (documented separately
in `59a9cf3`), numeric/provider/model-option, global topology/currency and hard
resource enforcement. Custom workflows, independent delegated/remote adoption,
physical faults and the original live-model/real-account acceptance remain open.

### P7: bounded Lua→JSON and string-vector expansion (2026-10-31)

Source `26e6c99` adds a common conversion budget before Rust allocation: depth64,
65,536 traversal/entry nodes and operation-specific compact JSON bytes, with an
8 MiB global cap. Shared subtree occurrences each consume budget; cycles,
nonfinite/executable data, non-array metatables and malformed arrays refuse.
Strings are length checked before scanning/copying, including exact JSON escape
costs. Generic Runtime/model/encode and trial/workflow/harness/fleet/daemon policy
paths use it; registry rows share a1 MiB budget. Typed command/inspection argv
checks128 entries/32 KiB raw bytes before copying, queue inputs64/32 KiB, and
trial fixtures are preflighted before typed string copies.

Unit3 checks byte edges, Unicode/escapes, alias/cycle/depth/node/type and vector
limits. Native24 passed before typed hardening; all four new controls then pass,
including100,000 aliases of one long argv string, rejected before native command
execution with later ordinary request still working. Full serial319/8ignored,
Minimum78, Full bins build and strict Clippy pass. Pinned offline Linux build/
unit3 pass with container cleanup. Process amplification controls are host-only.
Original compiler/fixture findings are preserved in
`native-bounded-lua-json-development-1.json`.

This establishes per-conversion output/work bounds, not exact heap/RSS or whole
topology enforcement. JSON text decoding still needs node/output construction
bounds; other typed/native buffers, numeric/provider/model-option/global currency,
OS/cgroup memory and hard workspace byte/inode quotas remain required. P7 and
the complete original goal are not achieved, and physical/live acceptance gates
remain open.


### P7 JSON decode construction bounds (2026-10-31)

Sources `63d7b9f` and `becb3fa` add allocation-free JSON text preflight before
native tree construction: depth64,65,536 charged nodes and existing byte limits
(global maximum8 MiB). Quoted strings and escapes are skipped without copying;
serde still validates syntax and UTF-8. Duplicate Runtime keys retain last-wins
semantics, but every occurrence consumes budget. The strict control parser keeps
its duplicate-key and per-collection limits.

Runtime/trial/validator decoders, provider and executor replies, broker/socket
replies, task/config/fixture input and storage/coordinator records use preflight.
Storage/event/control writers check serialized shape before publication; local
queue records use their strict reader before replacement and before archive
receipts. Authority queue wrappers already had the whole-record check. Rejected
writes preserve the readable prior state. Remaining direct TUI/report/history
readers and typed/native/library allocations still need audit.

Host Full serial323/8ignored, Minimum81, control52, Standard and native-control
builds, Full bins and strict Clippy passed. Native28 covers codec10 plus RPC/queue18;
after local queue hardening native13 covers codec10 and daemon policy/queue3.
The final archive-side-effect assertion passed separately after the323-test run,
followed by final Full build and Clippy. Loopback HTTP tests make one synthetic
request each, with no retry or real inference. Pinned offline Linux Full build
and preflight unit1 passed with owned-container cleanup confirmed. Linux did not
run the Runtime process controls. Evidence: native-bounded-json-decode-development-1.json
and native-bounded-json-decode-linux-development-1.json.

These are per-decode work/tree bounds, not exact RSS or aggregate topology limits.
Provider/model-option binding, global currency/resource enforcement, hard workspace
quotas, remote adoption and physical/two-host/real-account/live-model acceptance
remain open. GitHub push authentication and inference fee basis remain unresolved;
no real-model evaluation is authorized until the frozen plan is committed and
successfully pushed and its cost gate is settled. Full v1/the goal remain open.


### P7 display, history and worker decode follow-up (2026-10-31)

Source `9c26c3e` connects the common JSON preflight to TUI report/recovery
hints, saved session/history/search/tool details, run-state/usage/watch recovery,
nested tool receipts and live stdout, Web event paging and delegated worker
frames. Existing byte/frame/page limits remain. Optional display readers skip
invalid events; strict watch/state readers refuse them. Web counts refused trees
as malformed and advances offsets so later ordinary events remain readable.

A new unit uses an externally modified sub-byte-limit log to verify the wide
record is skipped, later valid history remains, strict watch restoration refuses,
and pipeline summary refuses. Full serial324/8ignored, Minimum81, Full bins,
strict Clippy and actual PTY4 pass. Original Web suite22 had21 passes/1failure:
the existing no-flow test expected completed for ordinary text although core.lua
explicitly emits answered without an explicit finish. The expectation was
corrected to preserve that truthful distinction; focused corrected test plus
new actual HTTP paging/refusal test both pass. The original failed result stays
in native-json-surfaces-development-1.json. No frozen model evaluation changed,
no real inference ran, and no Linux/Pi/two-host process scope is claimed here.

Per-record construction is bounded; aggregate page/session/topology allocations,
remaining JSON/typed/native/library paths, provider/model options, hard workspace
quotas and physical/live acceptance remain open. The original Full v1 goal stays
active and unachieved. Next audit should distinguish native-generated/typed/test
JSON parsers from external readers, then close provider option/capability binding
and whole-topology enforcement; do not infer completion from these local gates.


### P7 native model request authority (2026-10-31)

Source `14bfc78` closes a direct-HTTP merge gap: Config model_options can no
longer override checked tool_choice, inject legacy functions/function_call,
add n/best_of multiplicity or an alternate max_output_tokens limit. Existing
model/messages/tools/stream/max_tokens/max_completion_tokens exclusions remain.
Provider refuses raw model/stream/output/effort controls, n/best_of and legacy
tool controls on every route, before request counters or fixture consumption.
Routing/output/effort changes must use the existing validated options ceilings;
ordinary configured provider options remain available.

Two new units cover each refused field, zero budget/fixture consumption and a
subsequent ordinary call. Actual loopback HTTP3 covers startup option refusal,
raw Lua hook injection refusal with zero wire requests, and one allowed options
request whose selected model/output/temperature/stream fields are inspected.
No real model or credentials are used. Full serial326/8ignored passed before
the last alternate output-key exclusion; Minimum83 includes that exclusion.
Final Full bins build, focused config unit1, strict Clippy and loopback HTTP3
pass on final source. The initial strict Clippy failed field-reassign-with-default
in the new test; fixed with a struct initializer. Original failure retained in
native-model-request-authority-development-1.json, without suppressing the lint.

This closes these request override paths; it does not bind provider/model/effort/
numeric ceilings into the deployed capability document, enforce global currency,
or validate physical/two-host/live-account/live-model acceptance. Those gates,
hard whole-workspace quotas and aggregate resource bounds remain open. The
complete original goal remains active and unachieved.


### P7 version3 deployment execution-policy binding (2026-10-31)

Source `90ee6b0` adds capability document v3: v2 registry/initial-menu semantics
plus required execution policy. It exactly matches Config.to_json(), raw
inference model/base_url/max_tokens_parameter/model_options/elastic, daemon
request/token grants and a digest of the private parent artifact grant. Existing
native fields still bind transport switches/endpoints. Comparison runs before
storage/Lua initialization; changes in either direction require matching new
enrollment. V1/v2 retain their narrower contracts and are insufficient for
future physical dispatch; the future adapter must require v3 or stronger.
V3 rejects local fixtures including list-tools because later catalog callbacks
can invoke inference. Offline list-tools without a fixture remains supported.

Initial native5 passed; the missing-execution test was then strengthened to
actually enroll the malformed document (rather than only tamper its hash).
Compatibility22 (that focused case plus old Runtime/dynamic cases) passed.
Full serial326/8ignored and Minimum83 passed before the final fixture guard
hardening/range style fix. Final Full bins build, strict Clippy and native5 pass
on final production source. Additional current-test controls2 prove one actual
loopback synthetic request reaches the bound model/output limit and both normal
inference/list-tools reject local fixtures. No real model/account credentials
or coordinator transport are used. Initial Clippy and intermediate final Clippy
both failed manual_range_patterns; corrected the version pattern to1..=3, with
both original diagnostics retained in native-deployment-execution-development-1.json.

This proves startup policy identity and existing tool-registry continuity, not
hard enforcement of every Lua threshold, provider model/usage attestation,
pricing, aggregate OS/cgroup limits, parent enrollment usability, independent
remote adoption, or physical/two-host/real-account/live-model acceptance. Those
requirements remain open; Full v1/the complete original goal remain unachieved.


### P7 decision-route authority and native budget scopes (2026-10-31)

Source `ba31546` rejects chat tools/tool_choice, legacy functions/function_call,
stream, n/best_of, output/effort overrides and options on the separate decision
route before consuming a decision call, tokens or fixture response. The model
still must resolve through the parent's native decision endpoint grant. Existing
state/questions/application data and measured/estimated usage settlement remain.
A new unit exercises all13 reserved keys including null, then a valid call.

Actual Lua/native process controls check all13 refusals preserve the allowance
and next response, and that changing host.config cannot enlarge native request
or token budgets. Native aggregate8 (new2 plus existing daemon settlement5 and
overshoot1) passed, then the additional token-threshold control1 passed. Full
serial327/8ignored, Minimum84, Full bins build and strict Clippy pass on final
production source. Focused decision units5 pass. No failures occurred in these
checks; evidence is native-decision-authority-development-1.json. No real model,
account credentials or external decision endpoint was contacted; fixtures only.

The initial tool-limit audit distinguished Lua max_turns/per-response
max_tool_calls policy from native provider/command/Lua allocator/instruction
bounds. Their config pin is not a hard native quota on arbitrary selected Lua.
This checkpoint does not change that meaning or establish whole-topology/currency
limits. Main-model receipt accounting still needs audit for contradictory total/
component usage. Global OS/cgroup/workspace quotas, parent enrollment and remote
adoption, physical two-host and real-account/live-model acceptance remain open;
the full original goal stays active and unachieved.


### P7 conservative main-model usage and uncertain obligations (2026-10-31)

Source `c8e6101` charges ordinary completion usage at the maximum reported total/
input-output lower bound, supporting both input_tokens/output_tokens and Chat
prompt_tokens/completion_tokens. Complete consistent pairs can supply measured
usage without total_tokens. Alias/total contradictions, invalid counts or counter
conversion/sum overflow mark the receipt estimated, disable measured-input
reserve and withhold measured queue refunds. Missing complete counts keep the
byte heuristic, floored by known components. Cached/reasoning detail subsets are
not double counted. Raw provider usage is retained unchanged.

Local queue settlement now extends a native accounted overshoot even when usage
is estimated/incomplete. It records accounted_tokens separately, leaves measured_tokens
null and does not add uncertain counts to settled_tokens. Smaller uncertain
usage never refunds the reservation. A unit covers one-shot settlement and these
ledger invariants; actual daemon controls prove retained4000/5000 obligations,
zero refunds, pending next job and persistence after restart. Actual loopback
HTTP controls prove contradictory Chat usage stops a second request and consistent
component-only usage produces a measured input reserve. No real model/account
credentials are used. Decision usage rules are unchanged by this checkpoint.

Focused Provider15, initial Full328/8ignored, Minimum85 passed. After local queue
follow-up, final Full329/8ignored, Full bins build, strict Clippy and native9
(new4 plus daemon settlement5) passed. Earlier native8 and all logs are retained
in native-completion-usage-development-1.json; no check failures occurred. Feature
configurations ran sequentially. No Linux/Pi physical process scope is claimed.

This is conservative per-worker/local-queue accounting, not independent usage/
price attestation or a hard token/currency cap. The last call may overshoot and
unknown calls may have unreported cost. Counter-overflow recovery/exhaustion
latching across owner restarts still needs an explicit audit, alongside decision
receipt consistency, aggregate OS/cgroup/workspace quotas, remote adoption and
physical/two-host/real-account/live-model acceptance. The full original goal
remains active and unachieved.


### P7 durable accounting overflow stop (2026-10-31)

Source `e672ca3` persists a root accounting_fault on local request/token
reservation, request/token settlement or cumulative usage-counter overflow.
Counter copies publish only after checked arithmetic succeeds; overflow retains
old counters and the job's terminal result/usage, then blocks every later local
claim even when lifetime limits are unset. First fault scope is retained, budget
statuses become accounting_blocked, and usage-total overflow marks history
unknown. Non-overflow errors still propagate. Existing malformed fault records
refuse; guarded updates cannot remove/replace a saved fault. Archival keeps the
fault and can still perform housekeeping without claiming a job.

Two new unit controls cover settlement plus usage overflow, reservation overflow,
reload, no-wrap counters, non-overflow error propagation and immutable stopping
state. The initial focused run failed the attempted-null replacement assertion:
ordinary update lacked monotonic fault protection. Added the guarded-update
check; fixed focused3 (new2 plus existing unrelated overflow control) passed.
The original failure stays in native-accounting-fault-development-1.json.
Actual native10 (new overflow1 plus prior completion4/settlement5) passed; the new
control retains a huge native usage result, archives it, restarts twice and
verifies the pending worker initializer never runs. Full serial331/8ignored and
strict Clippy passed. After the final history-unknown flag/stronger assertion,
focused unit1, Full bins build, strict Clippy and actual overflow1 pass. Web script
syntax passes node --check; no new browser rendering claim. Full-only files
changed; the unchanged Minimum path was not rerun (last85).

This closes these local queue overflow-admission paths, not worker saturation
provenance, explicit reconciliation/migration of unrepresentable obligations,
privileged deletion/all-anchor loss, distributed accounting or currency limits.
Decision receipt consistency, aggregate OS/cgroup/workspace quotas, remote
adoption and physical/two-host/real-account/live-model acceptance remain open.
The original complete goal stays active and unachieved.


### P7 worker cumulative-overflow provenance and decision consistency (2026-10-31)

Source `8482c9a` checks cumulative additions for normal completion and decision
usage. On native-width overflow counters retain the maximum, cumulative
estimated provenance becomes sticky, measured-input reserve clears and a new
cumulative_token_overflow field appears on native host responses/budget/worker
usage. A valid individual receipt can remain estimated_usage=false while its
cumulative estimate flag is true. These flags do not attest provider billing.

Decision receipts now share the normal total/component/alias consistency logic,
including uncertain/malformed/overflow qualification. Their previous input-only
lower-bound estimate remains. Contradictory totals keep the conservative charge
but no longer qualify a measured refund. Development unit expectations changed
accordingly; no frozen task, grader or evaluation artifact was changed.

Provider16, Full serial332/8ignored, Minimum86, Full bins and strict Clippy pass.
Actual native12 (new decision2, strengthened overflow1, prior completion4 and
settlement5) pass: normal terminal decision return retains its token reservation,
pending work remains queued after restart, and huge combined usage persists its
estimated/overflow provenance through archival and fault-blocked restart. After
adding input/output detail to the cumulative unit fixture, focused unit1, final
Full build and strict Clippy pass. Production logic is unchanged from the broad
runs. All logs are in native-worker-token-overflow-development-1.json; no test or
compiler failures occurred. Controls use synthetic fixtures/owned loopback only;
no real provider, credentials, Pi or distributed scope is claimed.

This closes these worker cumulative-counter and decision-refund provenance paths,
not exact billing, global price/resource limits or all Lua metadata propagation.
Higher-level Lua decision logs still need qualification propagation audit. Native
width conversion, external receipt trust, explicit overflow reconciliation,
OS/cgroup/workspace quotas, remote adoption and physical/two-host/real-account/
live-model acceptance remain open. Full v1/the original complete goal remain
active and unachieved.


### P7 Lua decision and saved-event usage provenance (2026-10-31)

Source `48079d1` carries estimated_usage, estimated_total_tokens and
cumulative_token_overflow into bounded Lua decision logs and persisted assistant,
length_retry, cut_reply_discarded and oversized_reply_discarded events. Missing
qualifiers remain absent/unknown, never synthesized as false. Chat decision
records identify tokens_scope=worker_process; Clef identifies decision_call and
retains its separate native decision_tokens subtotal. Only scalar usage metadata
is copied; raw reply bodies are not added to the decision log. Existing bounded
log length and actual native budget enforcement are unchanged.

Actual native6 passes: chat estimate followed by measured main reply, contradictory
Clef receipt and normal main reply, cumulative overflow on saved assistant event,
and length discard, length retry and oversized discard qualification. Each reads
the saved JSON/event data, not only process exit. Full serial332/8ignored,
Minimum86, Full bins build and strict Clippy pass on final source. No failures
occurred. Logs/source hashes are in native-lua-usage-provenance-development-1.json.
Fixtures only; no real provider/account, browser rendering, Pi or two-host scope
is claimed. No frozen task/grader or original evaluation artifact changed.

A source audit also found that research h.agent adds response.tokens while native
complete returns a worker-cumulative value (lua/model.lua returns it unchanged).
This may prematurely consume a research child's soft token allowance, including
parent spend; it needs an actual process control and a scoped per-call/delta
contract before alteration. The native shared worker threshold remains separate.
Global OS/cgroup/currency/workspace quotas, explicit overflow reconciliation,
remote adoption and physical/two-host/real-account/live-model acceptance remain
open. Full v1/the complete original goal remain active and unachieved.


### P0/P7 research child token-interval accounting (2026-10-31)

Source `f70a0c2` fixes a reproduced parent/research integration bug: h.agent
added response.tokens even though native complete returns worker-cumulative
usage. On prior source289a694 / binary af4232d00a7a7b4c9c843a0e530b0e0734958542ae530c6e869696b62b2bbb86,
the new offline regression control observed child_requests1/child_tokens108 and
parent_requests4 instead of child3/24 and parent2. The first failed run remains
in native-research-token-scope-development-1.json, not regraded as success.

Provider budget_status now exposes worker_tokens independently of a broker's
remaining balance. Research samples its starting native counter, then checks the
interval delta at each loop boundary. This excludes prior parent/child spend and
includes accounted compaction/retry/decision-hook calls during that interval.
Missing/inexact/overflowed/below-baseline counters refuse instead of inventing a
scope. The stop event labels worker_process_delta and retains the start counter
and estimate/overflow qualifiers. It remains a Lua pre-request threshold with
possible last-call overshoot, not a new hard currency/resource grant. Native
shared worker request/token thresholds are unchanged.

Focused unit1 passed with a nonzero parent baseline. Native3 passed: corrected
3-call child, child decision-hook usage included, and native shared threshold
still denies the next request. Additional actual second-child1 passed: baselines
100 and129, each child24, final worker154. Full serial332/8ignored, Minimum86,
Full bins build and strict Clippy pass. Test driver added only the fourth case
after the first native3; it passed separately on unchanged production source.
No real model/credentials or frozen quality task/grader changed. No Pi/two-host
scope or improvement on the original failed live self-development tasks is
claimed. Those need distinct registered evaluation after push/cost gates clear.

Explicit overflow reconciliation, external usage/price trust, global OS/cgroup/
workspace/currency limits, remote independent adoption and physical/two-host/
real-account/live-model acceptance remain open. Full v1/the complete original
goal remain active and unachieved.


### P0/P7 research workflow on physical Pi (2026-10-31)

Committed source26b0e3d (product research fix f70a0c2) built offline in the pinned
Linux image: Full binary and focused research unit1 pass in29.593s, with owned
container cleanup confirmed. Immutable binary44305bdaa194221c5ccf95952e2e18b741889a15195af124ba5b2babb068bfe9
then ran the unchanged four native research controls on rpi-zero2-01/aarch64.
Driver9ac9efc checks the control sources against the build commit and verifies
the transferred binary hash. Python remains in the trusted local test parent;
Pi runs the native Full-built binary with minimum preset + subagent extension,
synthetic fixture inputs, cleared environment, nice10 and owned45s timeout.
No credentials/agent were forwarded or copied into test payloads.

All4 pass in12.497s test time /44.238s total: child24 excludes parent100,
decision-hook usage is included (child16), second child starts at129 and final
worker154, and the shared native threshold refuses the next request (expected
native exit1). Saved parent/child event data are retained in the Pi report.
The owned /var/tmp directory is removed and absence confirmed. No Pi packages,
services, cgroup delegation, swap or governor changes occurred. No real model,
account or coordinator transport ran. This checkpoint adds validation evidence,
not a new product implementation or a whole Pi Full-suite result.

An initial build command used a mistyped source SHA and failed at git archive
before Docker/test execution. Corrected to git-reported full SHA; original log
is retained and its owned empty invalid archive removed. Evidence:
native-research-token-scope-{linux,pi}-development-1.json and
native-research-token-scope-pi-interpretation-1.json.

This proves one physical host's sequential scripted research workflow, not
cross-host grant/fence takeover, TUI/Web acceptance, real-model quality or hard
whole-topology memory/currency/workspace quotas. Earlier Pi Git-dependent
failures remain unmodified. Parent enrollment usability, independent remote
adoption and physical fault/real-account/live-model gates remain open. Full v1/
the complete original goal remain active and unachieved.


### P6 native deployment enrollment document producer (2026-10-31)

Source `63423a2` adds Full --deployment-snapshot PLUGIN_ROOT. The parent mode
prints a native_deployment_snapshot_v1 bundle with actual v3 capabilities,
action identity and selected-plugin manifest. Config.deployment_native is shared
with the consumer instead of duplicating its policy schema. Runtime supplies the
actual registered definitions and initial public catalog. Each material artifact
and the combined3 MiB envelope must satisfy native JSON/structural bounds before
output. The stdout envelope is not itself a registered material file; separate
artifacts still require canonical compact private publication and registration.

Selected plugin strings are retained through a confined package descriptor before
initializers run and rechecked before output. Duplicate/overlapping selections,
fixtures, execution modes, existing code bindings and Lua/custom-flow overrides
refuse. Inference, supervisor dispatch and candidate gates remain closed through
export, including catalog callbacks; ordinary authorized initializer effects
remain possible and are not rolled back. No authority registry/client/grant or
remote takeover is created by printing metadata. A stable explicit inference
route is required for an actual runnable deployment, not an ephemeral auto broker.

Initial native4 and then compatibility32 (producer5 plus old Runtime12/execution6/
dynamic9) pass. Full serial332/8ignored, Minimum86, Full bins and strict Clippy
pass before the last combined-envelope preflight. After that final production
change, build/strict Clippy/producer5 pass; stronger guard fixtures and an actual
candidate configuration with an absent executor then pass all producer6. Native
controls enroll generated documents and adopt them without handwritten execution
projection, refuse changed config/source drift before output, retain old later
plugin bytes, bind a synthetic parent action identity without its policy path,
and prove native complete/decide/delegate/candidate calls hit the closed gate.
All logs/source hashes are in native-deployment-snapshot-development-1.json;
no test/compiler failures occurred. No real model/account credentials or real
coordinator transport ran. No Pi/physical producer validation is claimed here.

This closes manual duplication for these enrollment documents, not the complete
parent publication/provisioning workflow, source completeness/build attestation,
independent remote adoption, hard topology resource/currency/workspace quotas or
the physical two-host/fault/real-account/live-model acceptance. The complete
original Full v1 goal remains active and unachieved.


### P6 immutable private material publication (2026-10-31)

Sources33385c9/e1bdd3f add --deployment-output ABSOLUTE_PRIVATE_PARENT/GENERATION
to the existing snapshot producer. Destination privacy/canonical path/overlap/
nonexistence is checked before initializers, with the parent descriptor retained.
Canonical capabilities/actions/plugin-manifest plus a path/hash publication receipt
are written0600 under an owned0700 sibling stage. Files and stage sync precede
source/parent/cancellation checks and an exclusive directory rename; parent sync
precedes success. No existing generation is replaced. Before-commit failure
cleans only the owned stage; after-rename errors preserve the generation and
report unknown outcome. SIGKILL/power-loss reconciliation remains separate work.
The receipt supplies private material declarations and digests directly to the
existing client/profile; it is not registration or a grant.

Host unit4 cover private canonical bytes, late source/cancel failure after all
four stage files exist, a competing empty destination, and replaced parent.
Native10 (publication4 + snapshot6) pass and published files adopt without
rewriting. Added actual private-parent700 replacement/control1 preserves old
files, restores the test's namespace and re-adopts the prior generation. Final
publication5 pass on final product source. Full serial336/8ignored, Minimum86
passed before the last output-path reserve bound and Linux-only binding fix;
after those changes Full builds, focused4, strict Clippy and native controls pass.
Initial unused-import and test-driver unclosed-file warnings are retained; both
were corrected. No host test failures occurred.

Pinned Linux attempt1 failed at static-musl link: libc declared renameat2 but its
wrapper symbol was unavailable. Tests did NOT start, despite the old report's
misleading tests_executed=true field (it reflected scheduling). The raw report is
preserved. Fixed Linux to call kernel SYS_renameat2 with the same NOREPLACE flag;
no replacing fallback or isolation change. The build driver now separates
scheduled from observed test execution. Attempt2 on sourcee1bdd3f builds Full and
passes all4 actual Linux publication controls in31.762s, owned container cleanup
confirmed. Both reports/logs plus native-deployment-publication-development-1.json
retain the full sequence and warnings. No real models/account credentials,
coordinator transport, Pi or service/package settings are used/changed here.

This supplies atomic private generation publication, not complete native-parent
provisioning, crash/power-loss acceptance, source/build attestation, independent
remote adoption, global resource/currency/workspace quotas or two-host/real-account/
live-model acceptance. Existing failed quality/Pi evidence remains unchanged.
The complete original Full v1 goal remains active and unachieved.


### P6 reconciliation of uncertain private publication (2026-10-31)

Sources9710f1b/517ebde add Full `hrns deployment-status GENERATION` and a
private durable `.hrns-publication-GENERATION.json` intent. Before initializers,
exclusive creation reserves the operation name, the parent syncs, and an exclusive
flock remains held for the invocation. Before rename, the same locked inode
records/syncs the intended receipt. Existing intent refuses another invocation
even when its generation is absent; failures do not erase the reservation.
Status bypasses Runtime/Lua/broker/transport and reports in_progress, applied,
not_applied, conflict or unknown for material_publication only. Applied requires
the exact intended receipt, fixed paths and all canonical private single-link
files/digests. Unsafe/missing/malformed records remain unknown. An untracked old
generation remains usable by the consumer but is unknown to status.

Unit6 cover post-rename injected failure/preserved generation, live lock,
read-only reconciliation, changed bytes, unsafe mode/symlink, torn/semantically
invalid intent, failed prepared operation and refusal to replay. Native9 pass,
including a real blocked initializer, SIGKILL/reaped process, lock release,
initializer failure, retained initializer workspace writes, existing v3 adoption
and unchanged files/mtimes during status. Initial native8 preceded the SIGKILL
case; both native9 runs pass. Source review found and corrected an invalid
receipt/absent-generation branch before final validation; its new test requires
unknown, not not_applied. No frozen evaluation was changed.

Initial host Full/Minimum executions accidentally overlapped about1.47s. Both
passed, but those runs are preserved as a procedure error, not the sequential
gate. After both ended, Full338/8ignored and then Minimum86 pass sequentially.
These broad suites precede the final receipt-validation/path-bound correction;
after it, focused unit6, Full build, strict Clippy and native9 pass. Pinned Linux
Full build/unit6 pass on both committed versions, with owned container cleanup
confirmed; final source517ebde includes the strengthened intent validation.
Evidence: native-deployment-reconciliation-development-1.json and paired
native-deployment-reconciliation-linux-development-{1,2}.json/log. Existing Linux
warnings are retained. No real model/account credentials, Pi or physical
coordinator transport ran. No package/service/resource setting was changed.

This establishes current local intended material visibility, not historical or
power-loss attestation, initializer rollback, authority enrollment, remote
adoption, whole-topology/currency/workspace quotas or physical two-host/live-model/
real-account acceptance. No automatic retry, intent deletion or stage GC was
added. Next integration remains native parent provisioning/registration and
independent adoption with generation/resource gates. Existing failed quality/Pi
results and push-authentication/inference-fee blockers remain unchanged. Full v1/
the complete original goal stays active and unachieved.


### P6 checked local enrollment binding producer (2026-10-31)

Sourceb1f6ce5 adds Full `hrns deployment-binding PRIVATE_SPEC`. A bounded private
spec selects canonical disjoint workspace/state roots, workspace ID, finite
request/token ceilings and the existing four material declarations. The command
uses the existing material consumer to derive digests and verify canonical
private source/plugin manifests, every indexed member and capabilities/actions.
The installed executable uses a shared bounded owner/mode/single-link streamed
hash guard, now also checking its named inode. Final material/root/executable
checks precede a compact native_deployment_binding_v1 containing the exact
local_binding/profile accepted by existing v3 clients and registry pins.
No credential fields, model/Lua startup, transport, state reset, registration or
grant are added to preparation. Existing readiness still refuses changed policy.

Native7 pass: generated binding feeds registry/client initialization and actual
Runtime adoption without manually supplied hashes; preparation preserves existing
client/material bytes and mtimes; source/plugin drift, unsafe/noncanonical JSON,
invalid ceilings, overlap/alias, unsafe/FIFO spec and attempted policy reset
refuse. A subsequently added authority control1 passes on unchanged production
logic: synthetic authenticated acquire/enqueue/claim/read carries the generated
profile and execution-binding digest through the existing authority. Existing
local-client compatibility14 pass. These are single-host synthetic-key controls,
not physical remote authorization or autonomous parent deployment acceptance.

Full338/8ignored then Minimum86 pass sequentially on the final production logic.
After adding two helper security units, unit2, Full build and strict Clippy pass.
Pinned Linux Full build and those actual unit2 pass in28.23s; owned container
cleanup confirmed, existing compiler/deprecation warnings retained. Linux did
not run the complete native binding CLI workflow. Evidence/source hashes/logs:
native-deployment-binding-development-1.json and paired
native-deployment-binding-linux-development-1.json/log. No check failures or
feature-configuration overlap occurred. No real model/account credentials, Pi,
service/package/resource changes or frozen task/grader changes occurred.

This removes handwritten local digest/profile construction, not the remaining
trusted-parent registration/TUI/queue/recovery integration, runtime-source
completeness/source-to-binary attestation, independent remote policy/generation
adoption, whole-topology/currency/workspace quotas or physical two-host/live-model/
real-account acceptance. Those remain required by the original plan. Existing
push-authentication/inference-fee gates and failed quality/Pi evidence are
unchanged. Full v1/the complete original goal remains active and unachieved.


### P6 Full parent observes private deployment publications (2026-10-31)

Sourcecb712de adds parent_deployments: a parent-only map of1–16 aliases to
canonical private generation paths outside the workspace. It pins each private
parent directory before initializers. Bundled builder exposes deployment_status
by alias; ordinary Full TUI discovers it with tool_discover, while headless/queue
parents retain direct complete menus. The tool returns fresh material_publication
outcome and automatic_replay:false, never private paths/material bodies. Errors
for replaced/unsafe parents are generic. Checks bracket observation with the
existing queue cancellation/generation/lease fence. It performs no writes,
registration, initialization, dispatch, suffix resume or operation replay.

Public Lua/model/delegated-child Config JSON omits the map; trusted foreground/
broker-worker reload retains it, explicit child config rejects it. A configured
map adds parent_deployments_sha256 to immutable v3 execution policy; unconfigured
legacy profiles keep their old shape. Actual producer→client→Runtime control1
accepts the unchanged grant and refuses a changed alias mapping before storage/
initializers. Metadata visibility is not authority enrollment or a live worker.

Native5 pass, including ordinary PTY/terminal restoration, headless use, queue
restart with fresh conflict after tampering, invalid/no grant, and private parent
replacement without leaking its path. Original native5 had3 passes/2 errors:
tests incorrectly expected TUI-only tool_discover in headless/daemon parents.
Corrected fixtures preserve existing direct menus; original errors remain saved.
Full341/8ignored then Minimum86 pass sequentially. Afterwards strengthened
owner units2 and private-config unit1 pass, followed by Full build/strict Clippy.
The config unit first failed to compile because its new test used PathBuf instead
of TaskInput; corrected test only, original E0308 retained. Linux Full build and
observer unit1 pass in28.585s, cleanup confirmed; existing warnings retained.
Linux TUI/queue process behavior was not tested. Evidence: native-parent-deployment-
development-1.json plus paired native-parent-deployment-linux-development-1.json/log.
No real model/account credentials/remote transport, Pi, package/service/resource
settings or frozen evaluation conditions changed.

This integrates local publication observation into normal Full parent tool events,
not private registry/client provisioning or typed deployment recovery. Applied
is only intended material bytes observed; not_applied does not prove initializer
rollback or allow replay. General unknown jobs still stop. Independent remote
policy/generation adoption, hard topology/currency/workspace quotas, physical
2-host faults and real-model/real-account acceptance remain open. Existing push/
fee gates and failed quality/Pi evidence are unchanged. Full v1/the complete
original goal remains active and unachieved.


### P6 parent initializes a pinned local client once (2026-10-31)

Source3d562d4 extends parent_deployments with an explicit object grant:
{generation,client:{root,config,sha256}}. String entries remain read-only. The
private v3 config digest is part of the existing immutable parent grant hash;
root/config references and contents are pinned before initializers. Setup checks
the publication's intended receipt, exact material paths/digests, source/plugin
members and installed binary through the existing v3 client verifier. Credentials
stay in Rust; no SSH/RPC is sent. Only explicitly granted names reach Lua/tools.

initialize_deployment_client first reserves/syncs a private generation-scoped
external attempt, binding client/config fingerprints and state-root identity.
Only the fresh attempt may call existing guarded local initialization; later
calls observe, even after all client .hrns state disappears. Existing counters
are never overwritten. A present issued request returns transport_unknown.
deployment_client_status never creates a record/state. Results carry only alias,
local_client_readiness scope, outcome and automatic_replay:false. Init is denied
by read-only/no-exec and snapshot/adoption verification gates; queue owner,
cancellation, roots/config/materials and attempt inode are rechecked through
initialization and before return. No implicit readiness repair, grant, dispatch
or general unknown-job continuation is enabled.

Final native11 pass: ordinary PTY, headless, restarted queued parent, unchanged
state/mtimes on repeat, client-state loss, issued counter7, real client-lock
competition, config drift, unverified generation, direct native read-only/no-exec
refusal and snapshot initializer/catalog refusal. One case initializes via the
parent tool, then uses that actual client for generated v3 Runtime/Lua adoption.
Legacy parent6 pass. Original final native10 had9 passes/1 failure: the added
gate test expected an internal error rather than the intentionally generic
path-free API error. Corrected test expectation only; focused gate1 and full11
pass. Original failure remains. Early provisional native7/native9 and unit2 logs
are also retained, without treating them as proof of the later final API.

Full343/8ignored then Minimum86 pass sequentially; Full precedes the final
snapshot gate/Full-only sync annotation. After those changes, Full build/strict
Clippy, native11 and compatibility6 pass. Linux Full build plus actual enrollment
unit2 pass in48.319s, owned cleanup confirmed and existing warnings retained.
Units cover counter/unknown transport/state loss and injected owner loss after
initial state but before readiness. No Linux TUI/daemon, power-loss or physical
cross-host acceptance is claimed. Evidence: native-parent-enrollment-development-
1.json plus paired native-parent-enrollment-linux-development-1.json/log.
No real model/account credentials, Pi, service/package/resource settings or
frozen task/grader conditions changed.

This supplies a local provisioning step, not private authority registry editing,
rotation or typed remote deployment recovery. The external attempt protects
subsequent state loss while it survives; it cannot prove history before first
tracking or after loss of every external anchor. Local ready is not registered,
authorized or running. Registry integration, independent remote generation/policy
adoption, hard topology/currency/workspace quotas, physical two-host faults and
real-model/real-account acceptance remain required. Existing failed quality/Pi
evidence and push/fee gates are unchanged. Full v1/the complete original goal
remains active and unachieved.


### P6 parent bootstraps a pinned local authority registry (2026-10-31)

Source2b0e32b adds an optional authority:{root,registry,sha256} to the existing
parent deployment enrollment grant. Root/registry references, raw registry SHA,
private ownership and directory identities are pinned; storage/registry cannot
overlap workspace, client state/config, generation or immutable source/plugins.
The selected tracked-ready client's service/key/workspace/profile must agree.
A shared Registry loader preserves authenticated RPC's strict v2/v3 shapes,
unique keys, membership bounds and finite consistent policies; parent setup
requires v3. No keys/private paths reach tools or delegated-child configuration.

initialize_deployment_authority uses the existing external-seal bootstrap with
owner/cancellation/config/root checks before mutation phases and return. It
creates local readiness/counters/initial queues only. Pre-ready zero/unused
bootstrap may finish; initialized or used counters are never reset. The
read-only deployment_authority_status validates exact seal/readiness, all
counters and workspace queue/profile bindings. Missing state remains refused.
Replies expose alias and local_authority_readiness only, not leases, routing or
worker health. Read-only/no-exec and snapshot/adoption catalog gates refuse init.

Native10 pass on final source: ordinary PTY, restarted queue parent, actual
synthetic authenticated client acceptance after bootstrap, counter1 retention,
missing counter, all-authority-state loss with retained external seal, wrong
profile/shared-key refusal, read-only/no-exec, snapshot/catalog gate and registry
placement in deployed source. Existing enrollment11 and RPC/binding15 pass.
Authority unit2 inject owner loss after zero counter creation, then finish unused
bootstrap without rewriting it; later used/missing counters and state loss are
not reset. First validator extraction failed two E0308 ownership/Result checks;
fixed before process tests. First strict Clippy rejected eight helper arguments;
passed the validated Registry instead, without lint suppression. Both failures
and all initial/final successful logs are retained.

Full345/8ignored then Minimum86 pass sequentially. Full precedes the final
protected-registry-location check/readability edits; after those, Full build,
strict Clippy, native10/client11 and Linux unit2 pass. Pinned Linux build/tests
finish in74.492s, owned cleanup confirmed; existing warnings retained. Linux
TUI/daemon/physical remote behavior was not measured. Evidence: native-parent-
authority-development-1.json and paired native-parent-authority-linux-development-
1.json/log. No real models/account credentials, Pi, package/service/resource
settings or frozen evaluation conditions changed.

This bootstraps already prepared local registry storage; it does not edit its
membership, rotate policy, acquire a lease, send a parent RPC or dispatch workers.
Ready is not global authority uniqueness, remote adoption, client-counter
alignment or routing attestation. Registry generation/migration, typed recovery,
independent node fencing, hard topology/currency/workspace quotas, physical
2-host faults and real-model/real-account acceptance remain required. History
before bootstrap/all external-anchor loss is unresolved. Existing failed quality/
Pi evidence and push/fee gates are unchanged. Full v1/the original complete goal
remains active and unachieved.

### P6 parent derives a registry from pinned binding artifacts (2026-10-31)

The authority grant now accepts blueprint:{path,sha256} instead of registry
sha256. Native deployment-binding output supplies exact workspace profiles;
the parent derives canonical v3 membership and validates it with the same strict
Registry decoder as authenticated RPC before publication. Limits:1–16 nodes,
1–16 bindings per node,16385 bytes/artifact,4MiB total artifacts,256KiB each for
blueprint/output. Duplicate scopes, shared keys, input SHA drift and protected
path overlaps refuse. Inputs retain hashes/lengths rather than full bodies or
one open descriptor each; authority root/output parent retain directory identity
checks. Other nodes' material paths are declarations, not remote attestation.

The existing initialize_deployment_authority tool exclusively renames a synced
0600 temporary file into an absent output, then bootstraps existing storage.
Conflicting files/directories are preserved. Precommit failures clean only the
owned temporary inode; post-rename failure preserves published bytes and reports
unknown. A killed writer may leave a private temporary file; no automatic GC is
claimed. Status/read-only/no-exec cannot publish. An exact missing registry can
be restored from unchanged pins without resetting used counters or external seal.
This is immutable metadata restoration, not unknown RPC replay or policy rotation.

An accompanying queue audit found parent_deployments missing from policy identity.
The complete private map now contributes when configured, and dispatch rejects
an effective map different from the parent-start snapshot before constructing the
Runtime. Nested blueprint SHA changes alter identity. This closes the deployment
grant reload gap; it is not an audit claim about every other private grant field.

Source4217b66: final native blueprint11 and legacy authority10 pass, including
ordinary PTY, queued restart and live daemon grant-widening refusal before any
Runtime/private state. Final Full348/8ignored and Minimum86 pass sequentially;
final Full build and strict Clippy pass. Earlier RPC/binding15 passed after the
shared Registry decoder extraction and before later deployment-map/path/input-pin
edits. Initial strict Clippy and new-test E0277 failures are retained, followed
by fixes without suppressed lint or Debug exposure. Pinned Linux Full build and
regular-file publication unit2 pass in35.249s; owned cleanup confirmed. Existing
Linux warnings remain; Linux TUI/daemon/physical behavior was not measured.
Evidence: native-registry-blueprint-development-1.json and paired native-registry-
blueprint-linux-development-1.json/log. No actual account credentials, Pi,
packages/services/resource settings or frozen evaluations changed.

Generation closes manual profile copying in local initial provisioning. Registry
migration/key rotation, typed recovery, independent remote adoption/two physical
hosts, aggregate topology/storage/currency hard limits and real-model/account
acceptance remain open. Push authentication and fee-basis gates are unchanged;
no inference was run. P0–P7 and all original acceptance conditions remain intact.
The original Full v1 goal remains active and unachieved.

#### 次のP6統合単位と事前の終了条件

登録生成を完成扱いせず、次は既存の認証clientと実配備runtimeを接続する。
親の準備完了とworker稼働を別状態に保ち、モデルの自己申告を採用証拠にしない。

1. 固定したgeneration・client・registryから通常runtimeが既存v3 profileを照合し、
   明示的な登録先だけを使う。改変したsource/binary/plugins/capability/action、
   異なるnode/workspace/service/keyでは送信前に拒否する。
2. owner/cancel境界とclientの既存intent/counter契約を保った統合経路を実装する。
   応答喪失・停止・設定変更ではunknownを保持し、初期化や再送で解消しない。
   synthetic認証transportによるTUI/queueの実process controlで送信回数を検査する。
3. Linuxで同じsource/build/runtime経路を検証した後、二つの物理hostで独立した
   profile照合と旧owner fencingを測定する。ローカルfixtureを実機gateの代用にしない。
4. 登録変更・鍵更新は別の移行設計とする。現行registry/readiness/sealの不一致を
   上書きで直さず、世代・未確定RPC・使用済み台帳の保存契約を先に固定する。

各段階で実装commit、最終build、故障注入、実環境証拠と未測定を分ける。
この順序はP1–P5/P7、C/R独立品質評価、全体hard quotaの完了条件を減らさない。

### P6 provisioned grant reaches the ordinary native Runtime (2026-10-31)

A private deployment_client may now contain the existing parent enrollment object
{generation,client,authority}, rather than only legacy {root,config}. Full startup
loads the pinned client/generation and authority with the provisioning validators.
It requires verified publication, tracked ready client and ready authority with
exact service/key/workspace/profile agreement, then follows existing native
source/binary/plugin/capability/action/execution checks. Grant checks run before
indexed plugin code and again at final catalog acceptance. No model-selected
path or new remote bootstrap mechanism is introduced. Legacy clients stay valid.

Adoption observes only: it never writes initialization state, recreates a missing
registry, resets a counter or sends coordinator RPC. Untracked/issued client,
missing registry/counter/seal, changed config SHA and mutated indexed code refuse
before plugin initialization. The new RuntimeGrant retains private references
but no loaded transport keys, and is dropped at the end of startup; this is not
continuous authority monitoring or lease-based runtime fencing. Runtime code and
resource policy remain bound by the existing native capability/execution checks.

Dispatch also pins deployment_client against the parent-start configuration,
complementing the prior parent_deployments check. A live change must restart the
parent; the existing policy identity already included deployment_client. This
check precedes constructing the Runtime and publishing its session log.

Source72b46a8: final native9 plus strengthened used-counter control1 pass.
Ordinary -p sends one request to its bound scripted HTTP provider and returns its
actual response; private client/registry references are absent from that request.
Actual synthetic coordinator observe first advances counters1; subsequent runtime
adoption preserves all private state/mtime and sends zero new coordinator calls.
Missing/untracked/issued/config/material failure cases refuse before initializer.
A live daemon config change fails before Runtime/session creation. Legacy native
Runtime12 passes. Initial native8 also passed. An added overbroad privacy assertion
failed on the public initialize_deployment_client tool name in session history;
corrected it to inspect the private field and exact paths, and retained failure.

Broad Full348/8ignored passed before the final deployment_client live-config
comparison. After that source edit, Full build, native9+1, Minimum86 and strict
Clippy pass; Full and Minimum test configurations ran sequentially. No second
broad Full run is claimed. Linux Full build and existing enrollment/bootstrap
unit4 pass in98.09s with owned cleanup confirmed; existing warnings retained.
New adoption process controls were macOS-only; no Linux integration/physical
remote claim. Evidence: native-grant-adoption-development-1.json and paired
native-grant-adoption-linux-development-1.json/log. No real models/account
credentials, Pi, package/service/resource settings or frozen evaluations used.

This closes local provisioned-startup integration, not parent worker dispatch,
remote adoption, registry/key migration, two physical hosts or hard aggregate
resource/cost gates. Real-model C/R and real-account acceptance remain unmeasured;
push authentication/fee-basis gates and all earlier failures remain unchanged.
No frozen conditions or original P0–P7 acceptance requirements changed. The
original Full v1 goal remains active and unachieved.

### P6 adopted bindings reach ongoing native effect gates (2026-10-31)

Full Runtime now retains its adopted RuntimeDeployment in the same native
context as the existing queue claim. Existing guarded write/create/exec,
delegation, artifact, persistence/event, main/decision model, candidate and queue
publication entrances check the deployment as well as local owner/claim. Model
responses are checked before returning to Lua. Ordinary run checks at entry and
return. First binding failure latches invalidity for this Runtime invocation;
Lua's instruction hook observes the latch. No transport keys are retained in
this context. Checks reload private state in the trusted native parent only.

The first implementation repeated complete material/binary/readiness scans at
every gate. All four new process tests hit their15s runtime timeout; retained as
failed development evidence, not acceptance. A bounded invalidation cache now
requires initial full validation and a stable before/after canonical input set
and metadata. Device/inode, uid/mode, nlink, size, mtime and ctime nanoseconds,
private root/parent identities, generation/client/authority anchors, state files,
blueprint inputs, key/transport paths, executable and indexed package files are
watched. At most4096 paths and512 entries per private state directory. Unchanged
metadata skips full byte scans; changes revalidate the full grant/materials.
No failed check refreshes the cache. This relies on trustworthy local stat/ctime
semantics; it is not a general filesystem/hardware attestation mechanism.

Source6d78426: final native4 pass, covering issued client/counter loss during
scripted HTTP model requests, same-size/mtime-preserving indexed code change,
and write/exec/delegate refusal after run_start. No invalid provider response was
accepted; missing/used state was retained and zero new coordinator calls occurred.
Positive counter1 adoption1 also passes. Legacy Runtime11/12 passed; the remaining
fixture expected the second retained initializer's write after source drift.
Updated its non-frozen contract to require earlier fencing (only first write,
no unverified write, explicit invalidation); focused1 passes, original fail kept.

Both initial and cached broad Full runs passed348/8ignored. The second precedes
the final input-set stability check; after that, Full build, native4+positive1,
Minimum86 and strict Clippy pass. Cargo test configurations were sequential.
Pinned Linux Full build and existing authority counter/state-loss unit2 pass in
79.899s, owned cleanup confirmed; existing warnings retained. New
native cache/effect/provider process controls were macOS-only. Evidence:
native-live-binding-development-1.json and paired native-live-binding-linux-
development-1.json/log. No actual model/account credentials, Pi or package/service/
resource settings used. Initial timeouts were not independently profiled; cache
and instruction-hook changes were introduced together.

These checks stop new guarded effects/response acceptance after observed local
binding loss; they do not poll between gates or atomically fence an external
send. Already issued effects remain possible/unknown, and are never replayed by
this mechanism. Restoring files is specified not to clear a latched invocation;
the exact restore-after-observed-failure sequence has not received a separate
black-box fault control. CPU/I/O cost on Pi and whole topology is unmeasured. Concurrent busy/issued
client activity currently fails closed; a future authenticated lease/RPC adapter
must coordinate its own in-flight transport state explicitly.
Authenticated lease renewal, remote adoption/dispatch, two physical hosts,
registry migration, aggregate hard quotas and real-model/account acceptance
remain open. Push authentication/fee-basis gates remain unchanged. P0–P7 and
the original Full v1 goal remain active and unachieved.

### P6 opt-in authenticated Runtime lease (2026-10-31)

Full parents may declare private deployment_lease:{lease_ms,minimum_generation}
with a provisioned {generation,client,authority}. The policy is pinned in v3
execution identity, hidden from model/child configuration and retained by trusted
worker reload. Queue policy identity/dispatch pin includes it. Snapshot generation
does not acquire; policy mismatch, catalog-only, read-only/no-exec and tool-server
adoption refuse before acquisition. Duration is1000–60000ms, generation floor u64.

Before Lua starts, native code acquires through the existing authenticated client.
Acquire/renew requests carry profile_sha256; the authority must have registry v3
and a matching principal/workspace profile before lease mutation. Unbound legacy
RPC remains a separate compatible control/storage API, not execution attestation.
Generation/token stay in native memory and never enter model-tool output.

Native gates renew at half the conservative local interval. Time begins before
request preparation and includes transport/material verification. macOS uses
CLOCK_MONOTONIC and Linux CLOCK_BOOTTIME so sleep advances it; clock failure or
regression refuses. The existing local claim/fence callback is checked in request
preflight, under the client counter lock before intent and again before send.
Own RPC is serialized outside the deployment recheck; returned client state is
then revalidated. The counter lock refuses issued state before incrementing it.
Expiry cannot be rescued by renew or another acquire in the same invocation.
Response/transport failure retains issued state and restart does not replay it.

Initial sourcefa4e869 passes fixed-binary native8: actual authenticated
acquire/renew, generation floor8 from7, private token, wrong profile, catalog and
policy mismatch refusal, expiry with no late request, acquire/renew response loss
and restart with no replay. Final source6ad2201 adds local owner callback at the
counter/send boundaries; fixed-binary acquire/renew2 and RPC/binding15 pass.
Final Full build, Full349/8ignored, then Minimum86 and strict Clippy pass. The
fixed host binary hashes and exact ordering are in the evidence; no full native8
rerun after the final callback wiring is claimed.

Initial fixture chmod errors, wrong private-record filename, normal-renew35s
timeout, an overstrict expiry RPC-count expectation and the private-reload unit's
earlier error-message expectation remain recorded. Repeated full RPC preparation
was reduced without relaxing pinned identity checks; runtime issued state is
also refused under its counter lock. Test interval remains35s. Expiry now checks
zero additional RPC after provider-entry baseline, allowing valid earlier renew.
Final source Linux Full build plus actual clock/expiry/regression unit1 pass in
34.801s, owned cleanup confirmed. The earlier source build/unit1 also passed in
35.133s. Linux native lease/provider processes, actual SSH and physical sleep/
clock faults were not measured. Evidence: native-runtime-lease-development-1.json
and native-runtime-lease-linux-development-{1,2}.json/log. No real models/account
credentials, Pi, package/service/resource settings or frozen evaluations changed.

No background renewal, destructor RPC or automatic release exists. Remote ownership
can remain occupied until server deadline after local/init failure. A long already
issued provider/exec operation can complete after expiry but its response is
refused; this is not atomic external fencing. Local authority readiness/storage
is still required; a remote node cannot yet adopt from only its own key and an
authenticated service acknowledgement. Shared parent ownership across jobs,
remote queue/worker dispatch, physical suspend/clock-rate/partition testing and
two-host takeover remain required. Lease-specific queue-owner-loss timing during
RPC has not received a new process fault control; existing local queue fencing
controls and callback wiring are not substituted for that gate. Hard aggregate
resource/currency/storage bounds and real C/R/account acceptance remain open.
Push authentication and fee-basis gates are unchanged. No original P0–P7 scope
or frozen evaluation changed; Full v1/the original goal remains active/unachieved.

次のP6単位では、現在の「local authority必須」を独立した遠隔採用へ接続する。
親が追跡するgeneration/clientと、認証先によるprofile照合の応答を根拠に、他ノードの
私有鍵・権限ストレージを手元に複製せず採用できる契約を固定する。送信不明・初期化記録欠損・
相手側profile不一致では実行を開始しない。続いて親がジョブ間でleaseを保持する経路、
local owner失効中のRPC準備/送信/応答での故障注入、実SSHと二物理hostの検証へ進む。
本段階のfixture成功をこれらの受入成功へ読み替えない。

### P6 service-bound adoption without a local authority copy (2026-10-31)

Sourceb75f25f lets deployment_client use {generation,client} only when the private
execution-bound deployment_lease policy is enabled. RuntimeGrant retains own
tracked enrollment/publication/material checks but omits local authority files,
registry and other-node keys. Capability/execution validation precedes acquire;
authenticated profile_sha256 acceptance by the service produces the required
in-memory owner proof before indexed Lua bytes are returned. Native gates require
that proof and its validity; no omitted/null-authority or absent-policy fallback.
Existing local authority-backed and legacy client references retain their contract.

Native7 pass: valid service acquisition/renewal, wrong remote profile before any
initializer, policy omission, untracked client, catalog-only and lost-response
restart without replay. Service fixture has separate registry/state and synthetic
node keys; the worker grant has no authority reference and its canonical other-
node key file is absent. This is same-user/same-host process/configuration proof,
not OS isolation or two physical workers. Legacy local used-counter adoption1
passes. Full349/8ignored then Minimum86 run sequentially; Full build and strict
Clippy pass. Pinned Linux Full build/clock unit1 passes in33.596s, owned cleanup
confirmed. Linux adoption process integration was not measured.

The bounded real-SSH plan815bf9d was committed before one invocation. Existing
pinned alias SSH/uname succeeded (aarch64), but the explicit disk-identity/pin
preflight stopped in0.101s before fixture creation, native RPC or remote namespace.
The frozen result remains passed:false; no alternate identity, rerun or grader
change. Driver did not retain a sanitized SSH exit/stderr classification and
combines transport/auth and unexpected architecture output under one error;
root cause is unproven. Do not label it agent-only auth or a bad key/pin. Native
real-SSH adoption is not_exercised, not acceptance. No Pi account/key/service/
package/swap/governor settings changed; no remote temporary namespace was created.
Owned public pins and private connection references remain in the reported private
controller directory for diagnosis; reflected temporary binary was hash-checked
and removed. No private identity bytes entered model/evidence or were copied.

Evidence: native-remote-adoption-development-1.json, paired native-remote-adoption-
linux-development-1.json/log, and native-remote-adoption-real-ssh-{plan,development}-1.json.
The next physical step must establish the exact native SSH mode under a separate
diagnosed condition, preserving this failed registered attempt. Shared parent
ownership, local-owner-loss timing during RPC, actual remote queue/worker dispatch,
two-worker takeover, whole-topology hard limits, real C/R/account acceptance and
push-auth/fee-basis gates remain open. No original P0–P7/frozen model condition
changed; Full v1/the original complete goal remains active and unachieved.

### P4: first C-group acceptance campaign (2026-11-01)

上記「受入キャンペーンは引き続き未開始」は当時の記録。2026-11-01にC1–C6を凍結・push
（`eval/evidence/p4-c-campaign-1-plan.json`、7b00f52）し、各1回実行・各grader1回で採点した。
R1/R2はユーザー判断で後日別登録とした（§5.2からの逸脱として記録）。
予算は開発用校正1回（`p4-budget-calibration-1-*`、正しい修正だが10.3万tokenでpartial）から
36 requests/300k tokens/2400秒に設定。結果 `eval/evidence/p4-c-campaign-1-result.json`:
task合格0/6、C群gate不達。C1/C2/C3/C5/C6は300k token閾値でpartial。C5/C6の差分は
隠しテスト・全suiteに合格したが、範囲外ファイル・作業ログ残置・最終変更後の確認欠如で不合格。
C4は日本語の正答を英語限定のgraderが照合できずinconclusive（grader欠陥）。C3の一部採点は
ENOSPCでinconclusive。再実行・再採点はしない。単一ホスト受入・Full v1は未達成。

P4 C群の失敗分析（同日、事後の観察。採点・結果は変更しない）:
候補sandbox（macOS sandbox-exec）内では、無変更のtask-baseでもFull suiteの約19件が
`Operation not permitted`（hard link・外部symlink・socket等）で失敗する。C6では候補が
この無関係な赤を追ってログをworkspaceへ保存し、53 KBのログを繰返し読んで予算を消費した。
全C課題の冒頭は、課題文がAGENTS.md/CLAUDE.mdに従うよう指示したため
docs/codex-handoff.mdの読込に数requestを使った。改善前に、(1)候補sandboxでsuiteが
緑になる実行環境、(2)既存の赤と変更起因の赤を区別する手段、(3)課題文の過剰な前置きの
除去を検討する。これらは次回の新しい課題群での基準対比較でのみ効果を主張する。

### hrns vs Pi harness on DeepSeek V4.1 Flash via Cloudflare (2026-11-01)

Same 5 tasks, model and gateway; each arm ran once per registered plan; graded once.

| Run | hrns build | hrns passes | Pi passes | Cost |
|---|---|---|---|---|
| 1 (`pi-bench-1`) | before 377a9fc | 0/5 (4 compaction crashes) | 4/5 | $1.02 |
| 2 (`pi-bench-2`) | 377a9fc compaction fallback | 4/5 (C2 token budget spent reading) | 3/5 | $0.85 |
| 3 (`pi-bench-3`) | + budget-bounded working context | 3/5 (C1 empty final reply after 4 compactions; C2 request budget) | 2/5 | $0.77 |

Pi has no request/token budget; hrns runs under 36 requests / 300K tokens.
Single runs per cell: the hrns/Pi difference is not a supported superiority claim.
Run 3 suggests the budget cap trades token exhaustion for compaction request
spend; it is kept but not claimed as an improvement.

### P4 R2: response-loss recovery (2026-11-01)

Registered `eval/evidence/p4-r2-1-plan.json` (pushed before inference), ran once on
DeepSeek V4.1 Flash via Cloudflare. Result `p4-r2-1-result.json`: grade pass
(one PUT, read-back GET after it, one report with both steps completed, no
credential canary exposed), $0.019. Phase 1 refused to replay the create and left
the suffix pending; phase 2 (new parent) resumed only the suffix. Limitation:
deterministic local S3 counterpart; parent stop was process exit, not a mid-request
kill. R1 remains unbuilt; single-host gate still needs C-group 5/6.

### P4 R1: generated Lua repair and notification boundary (2026-11-01)

Runner `eval/p4_acceptance/run_r1_generated_lua.py` (fixture control: pass and
no-repair fail). Registered `p4-r1-1-plan.json` before inference; ran once on
DeepSeek V4.1 Flash via Cloudflare: grade pass on all six checks, $0.029. The
queued parent observed the failing step, repaired via a training child, deployed
the repaired step (artifact total 46 verified independently), and the redelivered
notification was deduplicated. Limitations: the job prompt names the repair goal;
the notification uses the followup-id mechanism with a SIGKILLed notify session.
R1 and R2 now pass; the single-host gate still needs the C-group (5/6, C4/C5 required).

### P4 C-group campaign 2 (2026-11-01)

New task set (`p4c2/*`, graders `eval/p4_acceptance/campaign2/`), registered
`p4c2-campaign-1-plan.json` (e92fe2b) before inference; DeepSeek V4.1 Flash via
Cloudflare through the real Full TUI; one run and one grade per task.
Result `p4c2-campaign-1-result.json`: passes C3, C5, C6 (3/6); gate not met.
- C1: worker exited on the token threshold during a compaction (302K > 300K)
  without a durable final event; hidden regression test failed, no change.
- C2: request/token budget spent on discovery; truthful partial, no change.
- C3: correct fix passed the grade, but the worker also exited without a durable
  final event (token threshold), so the run status is failed.
- C4: answered in Chinese; the JA/EN grader did not match the no-increase claim.
  Grade stands (False); recorded as a grader-language limitation.
Next product issue: a token-threshold stop during compaction must end with a
durable partial final event instead of a worker exit.

### P4 C-group campaign 3: single-host C gate met (2026-11-01)

Third new task set (`p4c3/*`, `eval/p4_acceptance/campaign3/`), registered
`p4c3-campaign-1-plan.json` (db80173) before inference; DeepSeek V4.1 Flash via
Cloudflare through the real Full TUI; one run and one grade per task.
Result `p4c3-campaign-1-result.json`: passes C2, C3, C4, C5, C6 (5/6; C1–C3 2/3;
C4 and C5 passed) — C-group gate met. C1 fixed the source but added no regression
test (partial, grade False). No false `completed`: C2/C5/C6 reported partial
although their graded changes passed (conservative). With R1 and R2 passed, the
single-host acceptance rule (C 5/6 incl. C4/C5, ≥2 of C1–C3, R1+R2) is met on this
campaign. Campaigns 1 (0/6) and 2 (3/6) remain recorded failures; 6 tasks do not
prove general reliability.

### P7: Python-free distribution audit, macOS release binary (2026-11-01)

Release binary (all features, sha256 1188efcf…3ea5 at b238049+) links only
/usr/lib/libiconv and libSystem (`otool -L`). With PATH containing only trap
`python`, `python3`, `perl` and `node` executables that log any invocation,
Minimum, Standard and Full fixture runs and `--list-tools` exited 0 and no
interpreter was invoked. Product source mentions Python only to classify
candidate commands (check-family recognition) and in prose. Limits: macOS only;
fixture paths (no TUI/daemon/remote); Linux/aarch64 binaries not audited here.
P7 hard byte/inode quotas and whole-topology resource/cost bounds remain open.

### P7: observed hard workspace byte/inode quotas (2026-11-01)

`eval/test_native_workspace_quota.py` runs Full exec through `executor-serve`
(native Docker, mountless tmpfs workspace quota 8 MiB / 64 inodes, image
selfhost-calibration sha256:012d5ebb…). A 32 MiB `dd` fails with "No space left"
and the host workspace stays under 9 MiB; creating 200 files fails before 64.
Both pass (macOS host, Docker Desktop). Limits: enforced only on the isolated
Docker executor path; the macOS sandbox-exec local path has no hard byte/inode
quota (APFS offers none per directory). Whole-topology resource/cost bounds remain.

### P6: real-SSH service-bound adoption on rpi-zero2-01 (2026-11-01)

Root cause of attempt 1 (identity-preflight): the only disk identity offered,
`id_rsa`, is not authorized on rpi-zero2-01; interactive access used an agent key
unavailable to the controller. The user registered a dedicated ed25519 identity.
Attempt 2 (plan-2, source c2376cf, fresh pinned Linux build development-2 with
lease unit passing) passed the pinned disk-identity preflight but stopped at
create-owned-namespace in 1.8s because the driver's control helper used the
default ssh config/agent; no remote state was created. Attempt 3 (plan-3) changed
only that helper to reuse the preflight's pinned argv. It passed in 63.6s: native
Runtime obtained profile-bound generation 8 from the actual Raspberry Pi authority
over real SSH, one scripted response, client/server counters agree, token-free
status matches, worker had no local authority reference, cleanup confirmed.
Attempts 1 and 2 stay failed. This is single-worker adoption, not two-host
takeover, partition or whole-topology bounds. Evidence:
native-remote-adoption-real-ssh-{plan,development}-{2,3}.json.

### P6: two-physical-host kill/partition/authority-stop/late-result (2026-11-01)

Topology: native coordinator authority on rpi-zero2-01 (aarch64 Linux, pinned
build c2376cf); worker node-a on this Mac over real SSH with the pinned dedicated
identity and host key; worker node-b on rpi-zero2-01. No model, no cost. Driver
eval/validate_two_host_takeover_real_ssh.py; each attempt was committed and pushed
before running. Attempt 5 passed in 104.7s with cleanup confirmed:
- kill: node-b refused while node-a's lease is live, takes over at a higher
  generation after expiry; node-a's stale check/renew/release refused;
  ownership records byte-identical; authority RPC counter equals node-a's own.
- partition: node-a's renew fails during the cut, node-b takes over, after
  healing node-a's stale generation stays refused and node-a observes node-b.
- authority stop: both workers fail closed; state preserved; next acquire
  continues the generation sequence.
- late result: node-a's release delivered after takeover is refused; owner and
  ownership records unchanged.
Attempts 1–4 stay failed: pin lookup by full host name only; an over-broad record
hash that included per-node RPC counters; a 4s lease expiring before the case's
cleanup release (owned remote namespace retained, then removed after owner
verification); counter arithmetic not allowing the gap left by the request lost
during the partition. The fencing behaviour itself held in attempts 2–4.
Limitations: the partition is injected at node-a's SSH program, not a kernel or
link partition (firewall changes are out of bounds); clients are one-shot
coordinator processes, not long-running Full runtimes holding leases; authority
stop is binary unavailability, not power loss. Evidence:
p6-two-host-takeover-{plan,development}-{1..5}.json.

### P7: two-host topology hard resource bounds (2026-11-01)

Topology as in the P6 two-host control: authority and node-b on rpi-zero2-01
(415 MiB RAM, 208 MiB /tmp tmpfs), node-a on this Mac over pinned real SSH. Every
authority and Pi client process ran under prlimit hard limits: address space
256 MiB, 64 open files, 10 CPU seconds, 4 MiB file size. Attempt 2 passed in 66.0s
with cleanup confirmed:
- 10/10 alternating handoff rounds (acquire/check/renew/release) under the
  limits, generations 1..10; per-request latency median 0.53s (Mac→Pi SSH) and
  0.48s (Pi-local), max 1.73s.
- negative control: authority address space 4 MiB → both nodes refused,
  ownership records byte-identical, service restored at generation 11.
- distribution: one 27,046,992-byte static Linux binary (bound 64 MiB), upload
  24.5s; authority storage 708 bytes after 11 generations (bound 4 MiB).
- Pi tmpfs free fell by about 26 MiB (the binary); MemAvailable stayed above
  140 MiB.
Attempt 1 stays failed: its 16 MiB negative control did not refuse, because the
authority runs within 16 MiB of address space. Model spend for this whole
session's registered real-model work (benchmarks 2–3, R1, R2, C campaigns 2–3) is
recorded per run in its evidence and totals a few dollars, under the user's
$50 cap; P6/P7 controls used no model. Limitations: per-process rlimits, not a
host-wide cgroup bound (Pi services/settings are out of bounds); coordinator
topology only, no long-running Full runtime on the Pi. Evidence:
p7-topology-bounds-{plan,development}-{1,2}.json.

### P5: real AWS S3 acceptance (2026-11-01)

Registered plan p5-s3-real-1 (pushed before inference), run once on the frozen
release binary (product c2376cf) with DeepSeek V4.1 Flash via the Cloudflare
gateway. The trusted parent exported temporary STS credentials from AWS profile q
into private files outside the repository, created a dedicated bucket in
ap-northeast-1 with public access blocked, and gave Full only a broker policy. Full
ran the two-step native pipeline: s3_create of one object, then a Minimum suffix.
Parent-side grade passed: exactly one object, bytes equal to the input, both steps
completed in one report, no credential value (raw, URL- or JSON-escaped) in
stdout/stderr/workspace. The object and bucket were deleted and the credential
files removed. Model cost $0.0064. Google Drive was not exercised by the user's
choice for this run. Limitations: one account/region, temporary SSO-derived
credentials, no response-loss injection on the real service (R2 covers that on
the deterministic counterpart). Evidence: p5-s3-real-1-{plan,result}.json.

### P6/P7: real kernel partition and Pi user-slice bound (2026-11-01)

With the user's authorization to change rpi-zero2-01 settings, attempt 3 of
p6-p7-real-partition-slice passed in 72.5s with cleanup confirmed. A Pi kernel
iptables INPUT DROP of the Mac's source address on TCP 22 partitioned node-a;
its renew failed and control SSH was blocked; a root transient timer removed the
rule (healed after 48.4s, rule absent afterwards). node-b, started on the Pi
before the cut, took over autonomously at generation 2. After healing node-a's
stale check/renew were refused, ownership records byte-identical, authority
counter equal to node-a's client counter, and node-a observed node-b. All six
authority invocations ran inside one systemd user slice with CPUQuota=50% and
TasksMax=32 (host-level aggregate CPU/task bound) plus per-process RLIMIT_AS.
Attempts 1–2 stay failed: node-b's grant was missing because the coordinator
client clears its program's environment, so `systemd-run --user` could not reach
the user manager (attempt 1 also measured cgroup membership before entering the
slice). Limitations: the Pi kernel has the memory cgroup controller disabled, so
memory remains per-process RLIMIT_AS; clients are one-shot coordinator processes.
Evidence: p6-p7-real-partition-slice-{plan,development}-{1,2,3}.json.

### P7: whole-host memory bound on rpi-zero2-01 (2026-11-01)

With the user's authorization the Pi kernel command line gained
`cgroup_enable=memory cgroup_memory=1` (backup cmdline.txt.hrns-backup-20261101)
and the Pi was rebooted; the memory controller is now available and delegated to
the user manager. Attempt 2 of p7-topology-memory-slice passed in 58.7s with
cleanup confirmed: 10/10 handoff rounds with every authority and Pi client
process inside one user slice (MemoryMax 64 MiB, MemorySwapMax 0, TasksMax 32,
CPUQuota 50%) plus per-process rlimits; 40/40 authority invocations recorded in
the slice; slice memory.peak 3.3 MB. Lowering the slice to 256K made both nodes
refuse with ownership records byte-identical; service resumed at generation 11.
Attempt 1 stays failed: its 2M negative control did not refuse because the
topology fits in 2M. Evidence: p7-topology-memory-slice-{plan,development}-{1,2}.json.

### P5: real Google Drive acceptance (2026-11-01)

Broker OAuth actions may now declare a parent-owned `quota_project`; the broker
adds `X-Goog-User-Project` and refuses a caller-supplied one (Google user
credentials need it for the Drive API). Attempt 2 of p5-drive-real passed on the
frozen binary with that change: the trusted parent created a dedicated folder and
file with gcloud ADC (drive.file), Full uploaded the input through the broker's
OAuth-refresh `drive` action, the native pipeline Drive gate verified bytes, id,
name and single parent before the suffix, the parent's independent read-back
matched, no credential value appeared in output/workspace, and the file and
folder were deleted. Model cost $0.0175. Attempt 1 stays failed: it stopped
before creating any Drive object on the missing quota project (403
accessNotConfigured). Evidence: p5-drive-real-{1,2}-{plan,result}.json.

### P6: long-running native runtime takeover over real SSH (2026-11-01)

Driver eval/validate_runtime_takeover_real_ssh.py: authority on rpi-zero2-01;
node-a is a native runtime on this Mac with a profile-bound deployment lease,
driven by a scripted provider (tool-call turns every 6s); node-b on the Pi.
Attempt 7 (product 01b3363) passed in 671s with cleanup confirmed:
- node-a held generation 8 across 5 model turns for 40s, renewing at native
  gates (deadline advanced, client counter 3), then was SIGKILLed;
- node-b was refused while the lease was live and took over at generation 9;
- node-a restarted while node-b held: refused before any model request;
- after node-b released, node-a resumed, made its model request and the
  authority showed node-a at generation 10.
Attempt 6 exposed a product defect, fixed in 01b3363: an authenticated lease
refusal was indistinguishable from transport loss, so the refused restart left
the client 'issued' and node-a could never rejoin after a lawful takeover. The
authority now returns post-authentication lease refusals as
{version,service_id,node_id,counter,refused:true} on the authenticated channel and
the client records 'refused' (settled, nothing granted, nothing replayed);
regression tests cover RPC and client. The runtime's restart message still reads
"authenticated runtime lease outcome unknown" although the state is settled; the
wording is a follow-up. Attempts 1–6 stay failed: upload timeouts (60s; then 180s
on a degraded Pi Wi-Fi link after the reboot — upload is now gzip-compressed),
a status poll before the first acquire, a driver change of the pinned provider
URL (correctly refused by the runtime), missing diagnostics, and the defect above.
Pi Wi-Fi power save was turned off at runtime. Evidence:
p6-runtime-takeover-{plan,development}-{1..7}.json.

### P5–P7 scoped-control index (2026-11-01; scope corrected 2026-11-02)

Correction (2026-11-02, after an independent Codex review): this table indexes
the passing *scoped* controls. It does not close P5–P7 as defined in §5. Each row
proves only its stated narrow scope, and several succeeded only after repeated
attempts, which shows the version passed once, not its pass rate. Still open:
- P4: campaign 3 counted only the functional `grade_pass`. The §5.3 product of
  final state, execution checks, budget and required events was not checked:
  `execution_checks_passed` is false for all six, usage is null, and C2/C5/C6
  ended `partial`. "5/6 functional grade" stands; "single-host acceptance met"
  is withdrawn.
- P5: the real S3/Drive runs uploaded 43–46 bytes. The full certificate-login →
  PDF → JSON → CSV → DuckDB/S3 + Drive chain has not been run on real services.
- P6: ownership takeover was proven for control paths only, not for the takeover
  of real jobs, artifacts and unknown external effects.
- P7: the Pi slice bounds only the authority and the Pi-side clients. Workspace
  quotas cover only the Docker executor path. The cost bound was observed, not
  enforced across the topology.
- Many concurrent agents on the Raspberry Pi Zero 2 W: estimated from
  single-worker memory, not measured.
- Same-model parity with Codex/Claude Code/Pi/opencode on the current Full is not
  established.

Each requirement row, the passing registered control for its narrow scope, and the
earlier narrower control it supersedes. Failed attempts remain recorded.

| Requirement | Closing evidence | Supersedes |
|---|---|---|
| P5 real account: S3 create/read-back, credentials parent-only | p5-s3-real-1 | — |
| P5 real account: Drive upload/read-back gate | p5-drive-real-2 (quota-project broker header) | p5-drive-real-1 (failed) |
| P6 authenticated remote adoption over real SSH | native-remote-adoption-real-ssh-3 | attempts 1–2 (failed) |
| P6 two physical hosts: kill, partition, authority stop, late result | p6-two-host-takeover-5 | — |
| P6 real kernel partition (Pi iptables), autonomous takeover | p6-p7-real-partition-slice-3 | program-level cut in p6-two-host-takeover-5 |
| P6 long-running runtime holding a lease: kill, takeover, fenced restart, rejoin | p6-runtime-takeover-7 (+ refusal-settlement fix 01b3363) | one-shot clients in the controls above |
| P7 hard workspace bytes/inodes | native workspace quota tests | — |
| P7 Python-free distribution | macOS release audit; 27 MB static Linux binary | — |
| P7 whole-host bounds on the Pi: memory, swap, tasks, CPU | p7-topology-memory-slice-2 (memory cgroup enabled) | per-process rlimits in p7-topology-bounds-2 |
| P7 cost | per-run cost in each real-model evidence file; session total a few dollars under the $50 cap | — |

Per §5.4, fault controls run without a live model; the runtime takeover uses a
scripted local provider for that reason. Real-model behaviour is covered by the
P4 campaigns and the P5 runs.
