# Sustained goal development evaluation

評価用Pythonだけを置く。hrnsの製品runtimeには追加しない。
短期の実モデル校正は失敗を含め実施済み。14日間の自律的goal遂行本試験は未登録・未開始。
次の有料試行にも新しい凍結登録が必要。現在はnative親と共通評価経路の整合を確認している。

- `task-development/seed/`: agentへ渡す初期リポジトリ。Rust CLIの未実装stub、初期ゴール、業務データ。
- `task-development/events/`: 後から配送する業務連絡。開始時にagentへ全公開しない。
- `isolation.py`: candidateのclient領域・runtime・gateway portだけを許可する実験的macOS Seatbelt設定。
- `controller.py`: 固定した業務イベントを配送し、終了記録・checkpoint・採点の状態を永続化する。
- `checkpoint.py`: 停止中の成果を容量・件数制限付きで保存し、hashとmodeを検証する。
- `grade_checkpoint.py`: コピーからのoffline Rustビルドと外部採点をmacOS Seatbeltで実行する。
- `grade.py`: controller側の外部採点。stage 0–3で、それ以前の受入条件も再検証する。
- `reference_fixture.py`: 採点器の正解／誤実装対照。Pythonは課題の許可runtimeではなく、候補として数えない。
- `delivery.py` / `unix_gateway.py`: 同じ予算処理を使うbuffered SSE配送とhrns用Unix frame frontend。
- `native_upstream.py`: Responses形式をnative brokerのnamespace契約へ写し、credentialを保持する既存brokerへ1回だけ送る。
- `gateway.py`: OpenAI Chat/Responsesの要求を台帳へ通し、返却usageを正規化して決済する評価用経路。
- `adapters.py`: 実CLIへの正確な入力配送と保存sessionの再利用。loopback経路のみ。未解決の試行を自動再実行しない。
- `native_queue.py`: 製品の native goal 親へ初期 goal を一度だけ投入する評価用 transport。Python はキューを観測するだけで、再開・待機・作業選択は native Rust/Lua 側が行う。Chat の loopback Gateway と、既存の Unix/Responses 予算経路を使える。sandbox・実モデル登録・独立採点を代行しない。
- `budget.py`: request前の費用・tokens・要求数の予約と、usage確定後の決済。試行別とcampaign合計を同じ台帳で制限する。

```sh
python3 -m unittest discover -s eval/sustained_goal -p 'test_*.py' -v
python3 eval/sustained_goal/grade.py --stage 3 /path/to/receivables
# インストール済み3CLIを模擬APIだけで動かす（実モデル0件）
HRNS_SUSTAINED_NATIVE=1 python3 -m unittest discover -s eval/sustained_goal -p 'test_adapters.py' -v
```

採点器は候補binaryを隔離済みcheckpointで実行する前提で、sandboxそのものではない。
実行時のprovider環境変数は引き継がず、各probeに時間・出力上限を設け、子プロセスも終了させる。
controllerはビルド済み候補を信用せず、隔離したソースコピーから固定手順でビルドする必要がある。
`--operational-store` はcontrollerが別途複製した運用checkpointのみを指定する。ライブSTOREを渡さない。

予算台帳の価格はmicro-USD/百万tokensの整数。fixture価格は架空で、実料金ではない。
usageはinput / cache_write / cached / outputの重複しない区分へ正規化する。
OpenAIの2種類のwrite lifetimeを使う価格profileは`cache_write_12h`を加えた5区分で登録する。
予約は最大入力数（最も高い入力単価）と最大出力数で行う。内部workerも同じ台帳を経由する。
`totals`は確定usageと未決済予約の合計であり、実請求額ではない。missing/invalid usage時は予約を保持して停止する。
実消費が予約を超えた場合も過小計上せず実測を記録して停止する。再起動でも上限と価格を変更できない。
gateway経由の要求は台帳で制限できる。別経路の直接API呼出しはこのコードだけでは止められず、OS隔離と固定upstreamへの統合が必要。

## 残作業

- 成果・業務STOREの取得、コピー採点と登録イベントcontrollerは接続済み。実時間driverとagent自身の障害中の再開は残る。
- 5時点の業務イベントと障害注入の実体。現在の課題は初期＋3イベントで、最終登録前の開発版。
- 業務連絡を同じsessionへ配送するCLI adapterは3製品で模擬API確認済み。障害中の再開とゴールの未完了／完了／待機の判定は残る。
- 共通のAPI経路、モデル・effortと正規化usage、固定した実価格による強制予算制御。
- 開発pilotによる課題量の校正と、未見変種の封印。現状の課題だけで14日間の難度を保証しない。
- task/grade/controller/版/価格/予算/実行順のhash付きmanifestをcommit/pushしてから実モデルを開始。

正解fixtureの合格は採点器の校正であり、hrnsや他ハーネスの完遂実績ではない。


## 実CLIによる継承確認の範囲

hrns Full / Pi 1.3.0 / opencode 2.2.6で、別のCLIプロセスから同じsessionへ新規入力だけを渡し、
過去のuser入力とassistant回答が次のモデル要求に含まれることを模擬APIで確認した。
controllerは過去のpromptを再送・要約していない。これは会話継承の確認であり、ゴールの完遂率ではない。
opencodeは会話タイトル生成の追加要求も送った。記録から除外せず、実費の計上対象とする。

hrnsの `--continue` はcontrollerからpromptを渡さず再開できるが、製品内部で
`Continue the existing task. Inspect current state before repeating any side effects.` をuser messageとして追加する。
これも模擬APIで観測した。Pi/opencodeは入力なし継続の公開経路をこのadapterでは未検証なので、
擬似的な「続けて」promptを補って対応済みとはしない。Piの通常print-modeは既存sessionの指定だけでは
`session.prompt`を呼ばないことをインストール版のソースで確認した。

現在のadapterは模擬用の固定dummy credentialと設定を使い、実モデルへの接続能力や隔離を保証しない。
本試験用のprofile・資源制限・effort・正式な完了信号・外部API予算経路との接続は別途固定する。


## API予算経路の確認

`gateway.py`を実CLIと模擬providerの間に挟み、hrns 1 / Pi 1 / opencode 2要求を
予約・決済した。opencodeのタイトル生成も含む。要求上限後の追加生成は上流へ送られない。
Chat / Responses、JSON / SSEを扱い、cached入力をinputから分離して二重計上しない。
cache writeはinputから分離し、30m/12hの内訳と合計を検証する。内訳不明や未登録の12h料金は拒否する。実行時の価格fixtureは架空の値。
usage欠落・429・不完全stream・不明なupstream例外は予約を残してcampaignを停止する。
再起動時にそのrunの未決済要求があれば自動再実行を拒否し、台帳全体を停止する。
稼働中の旧gatewayのlockを奪って再起動しない。固定したledgerパス・model・token枠・価格の変更も拒否する。

`input_token_bound`は選定モデルの入力上限として外部で証明・登録する必要がある。
要求本文のバイト数を正確なtokensと偽って予約しない。現在の値は模擬用で、実モデルの費用保証ではない。
出力上限は両wire形式で固定し、未指定なら登録値を付ける。超過指定や複数生成は拒否する。
返答は16 MiBまでbufferしてusageを決済してから配送するため、比較時にその遅延を計上する。
本物のupstream adapterはtimeout・redirect拒否・応答read上限・認証のparent保持を実装する必要がある。
会話・ツール内容を含む記録はcontroller管理領域へ保存し、candidateへ採点結果を返さない。


## 成果checkpointとコピー採点

`checkpoint.capture`はadapterと同じlockを保持して、active/unresolved試行を拒否する。
最大2万file・64 MiB・1 file 8 MiB、全entry 2.5万・深さ32に制限し、symlink/special fileを拒否する。
rootの`.git`・`target`・`node_modules`は除外する。取得前後のmetadataと、各読取前後の同一性を検査する。
空directory、fileのmode、内容hash、adapterの既知状態を保存し、途中失敗は`.pending`に残す。
これはOSのatomic filesystem snapshotではなく、登録したprocess groupが停止していることが前提。
agentの外部sessionや全記憶を復元する機能ではない。

`grade_checkpoint.py`は保存checkpointを検証し、別のscratchへコピーして再検証する。
独立した空のCARGO_HOMEでoffline/locked buildし、通信・親領域の読書きを禁止する実験的Seatbelt内で
buildと受入probeを実行する。現在はホストのRust/CommandLineToolsを使い、依存cacheを継承しない。
本試験ではcompiler・依存mirror・環境hashを登録する必要がある。build時間・log・scratch容量にも上限を設ける。
各probeのargv/stdout/stderr、build設定・policy・結果をcontroller側に保存し、candidateへは返さない。
運用STOREはコピーだけを採点し、ライブの作業directoryと保存checkpointを変更しない。
コンパイルしたcanaryで親file読取・外部書込・loopback通信の拒否を確認したが、隔離全般の安全認定ではない。


## イベント配送controller

イベント本文・予定時刻・stageをcontroller側で固定し、期限前の入力は送らない。
`step`は一つの登録イベントだけを送り、CLI終了後にcheckpointと採点を行う。
採点の不合格をagentへ知らせて再試行させず、`all_events_scored`も成功判定とは扱わない。
実装を進める判断・要約・「続けて」promptはcontrollerから足さない。
配送intentをSQLiteへ保存してからCLIを起動する。controllerが終了記録の保存後に中断された場合は、
入力・invocation・process group不在を照合して回収し、モデルを再実行しない。
終了記録がない、旧process groupが生きている、時刻が逆行する、配送期限を過ぎた場合は停止する。
不明な配送を再送してexactly-onceを装うことはしない。CLI/ツール自体が中断されたときのゴール再開はまだ未検証。

模擬APIの実hrns経路で、controller中断後の回収→checkpoint→隔離採点→次イベントを確認。
時刻は試験で注入しており、実時間の持続性ではない。providerは編集しない固定応答なので両stageの課題採点は不合格。
本試験には実時間driver、active作業中のイベント配送条件、固定障害注入、agent自身の再開評価が必要。


## agentをツール途中で停止する検査

実hrnsのexecが一つの副作用を書いたことを確認し、稼働中のCLI process groupをSIGKILLした。
テスト所有のsleep processは別途停止し、新しいCLI processでnative `--continue`を実行した。
保存したゴールが次の要求へ残り、未確定のexec結果は`execution status unknown`として補完された。
模擬providerがreadを要求して観測した後も副作用は1件で、自動exec再実行は起きていない。
模擬usageは3要求・75tokensで、同じ予算台帳に決済された。実モデル0件。
これはproviderが確認手順を指定した基盤試験であり、モデル自身の復旧判断・業務完遂の実績ではない。
登録したSIGKILLの記録からcontrollerがnative再開へ進む連携は追加済み（次節）。未登録のCLI失敗は停止する。
Pi/opencodeとの同条件障害比較や数日・数週間の遂行も未実施。


## 登録した障害からのcontroller継続

`Controller`は任意のCLI失敗を再試行しない。planにfault ID・event ID・SIGKILL終了コード・
最大再開1回とbudget guard IDを固定した場合だけ、信頼するdriverの障害receiptを照合する。
receiptがまだ到着していなければモデルを呼ばず待つ。不一致、稼働中の旧group、未確定終了記録、
budget guardの拒否、期限超過は再開しない。guardは同じwalletの未決済要求と停止状態を確認し、
新しい生成もgatewayの同じwalletで予約・決済する。

再開は製品のnative操作へprompt=Noneを渡す。元の業務入力を再送せず、解法や採点結果を追加しない。
初回の失敗と再開を別DB行に保持し、再開失敗を再々試行しない。再開CLI終了後にcontrollerが中断した場合は
既存receiptだけを回収する。再開自体が不明なら新しい継続を発行しない。
実hrnsのSIGKILL→controller継続→checkpoint→不合格採点を、模擬providerと同じwalletで確認した。
副作用1件、3要求・75tokens。業務実装は提供されず、実モデルの復旧判断を測ったものではない。
現在の障害barrierは機序確認用。本試験の共通elapsed-time障害、他製品の再開、candidateのOS隔離と
実API条件はまだ別途実装・登録する必要がある。


## Native goal lifecycleの任意接続

`native_goal.py`の`NativeGoalAdapter`は、明示選択した`examples/goal.lua`をcontroller側へ固定し、
元goal・revision・状態をnativeセッションから読む。`GoalContinuation`の`claim_reader`と
`claim_reader_id="hrns-native-session-goal-v1"`を固定して使う。通常のfile readerは変更していない。
読み取りには通常JSONのセッションを使い、checkpoint slotsは未対応として拒否する。

共通live driverでの選択は、cellの`native_goal_policy={path: 絶対パス, sha256: digest}`と
`goal_contract.lifecycle="hrns-native-session-goal-v1"`、`goal_id="sustained"`の明示を必要とする。
既存v1の登録validatorはこれらを拒否する。次の実モデル試験は別版の入力・共通契約・adapter・
予算・採点器・source hashを凍結して登録する必要があり、この追加だけでは起動しない。
sandboxには固定したpluginファイルのみを追加read grantし、controller directory全体は許可しない。

native readerは2 MiB以内の単一regular fileをNOFOLLOW/NONBLOCKで読み、変更・重複JSON key・
不正なrevision・元goalの変更・formal outcomeとの矛盾を拒否する。さらに同じinvocationの正常終了receiptと
一つのmatching `done`を必要とする。終了後に保存だけ残った状態を成功や再開へ変換しない。
完了は候補の申告であり、独立受入の代わりにしない。

[モデルなし資格確認](../evidence/native-goal-controller-20261111/qualification-2/result.json)は実CLIで
元goal一回→中立継続一回→完了後は追加起動なしを確認した。全recordと各回のsessionを保持し、
一時workspaceは除去した。作業選択・実装成果・実モデルの継続・長期持続性は未実証。

## candidate側のOS隔離

hrns / Pi / opencodeの実CLIで、同じ基礎profileの中で会話継承とoffline Rustビルドを確認した。
workspaceとcandidate-owned HOME/cache/sessionだけを書込み可能にし、controllerのstate/result/plan/walletは許可しない。
Piはlauncher・current-version・選定release・Nodeだけを追加read許可し、親のauth storeを含む`.pi/agent`全体は許可しない。
Rust compilerとdeveloper toolsは明示したdirectoryだけをread許可し、cargoはprivateな空cacheとoffline/locked buildを使う。

opencodeのstandaloneは動的な待受portを作るためこのprofileでは失敗した。失敗を保持し、
既存private-server driverで明示したauthenticated loopback portへ接続するようにした。
そのserverとCLIの両方に同じprofileを適用する。gatewayとこのserver以外へのoutboundは許可しない。
本試験では常駐serverのquiescence確認と停止・再開もdriverへ組み込む必要がある。

親fileの読取、adapter終了記録への書込、別の稼働中loopback HTTP serverへの接続を拒否し、
同じcurlによる許可済みendpoint接続の成功（exit 0）と未許可endpointの拒否（exit 7）も対にした。
正当なモデル要求・保存session・ビルドも成功する対照を確認した。
一度登録したisolation markerがあれば、wrapperを付け忘れた再開やpolicy変更時には起動を拒否する。
候補自身がpolicyを書ける場所や、controller記録を包含するruntime directoryの指定も拒否する。
現在は模擬APIの検査であり、正式な安全性順位・他OS・実API経路の認定ではない。


## 実料金仕様の確認で修正した点

[公式prompt caching仕様](https://developers.openai.com/api/docs/guides/prompt-caching)の
`input_tokens_details.cache_write_tokens`とlifetime別内訳を確認し、通常inputとして数えていた欠落を修正した。
cache read/write/通常inputを重複させず、30mと12hを別単価で決済する。予約には登録した入力単価の最大値を使う。
function以外のprovider-hosted toolsは、token以外の料金を登録していないため要求前に拒否する。
[候補条件の確認記録](../evidence/sustained-goal-live-policy-review-20261111/candidate-policy-review.json)は実行manifestではない。
現在の保存accountはCodex/ChatGPT binding付きではなく、通常Responses endpointの分岐に入る。
別のCodex用分岐で出力上限が外れることと混同しない。API keyの有無だけで既存OAuth経路を利用不能と判断しない。
共通effort・wire mapping・context別料金・入力上限・認証疎通を固定するまでは実モデルを開始しない。


## native認証経路の実モデル疎通

[事前登録した1要求](../evidence/sustained-goal-native-route-probe-20261111)を実行し、
GPT-6 LunaがREADYを返し、入力13・出力5・合計18tokensを観測した。
モデル一致・完了・実測usage・出力枠を確認し、native台帳も1要求・18tokens・estimated=falseだった。
最初の計画は実行前にmodel/usage検証条件を追加して別版へ登録し、未実行として保持した。
再試行はない。標準API換算は$0.0000038（実請求額は未取得）。
これは認証・単発応答の疎通であり、業務課題やツール往復、持続性の合格には数えない。
3CLIのwire形式をnative brokerへ忠実に渡すbridgeと、実時間driverの登録がまだ必要。


## native Responses wire接続の範囲

`canonical_request`はflatなfunction定義をnativeの`hrns` namespaceへまとめ、function callへnamespaceを付ける。
トップレベルinstructionsは先頭developer itemに写す。元のinput itemの順序、tool ID・名前・引数string・結果は保つ。
返答のnamespaceはflat client向けに外せるが、暗号化reasoningと全usageはJSON値として保つ。
model/effortの衝突、強制tool choice、hosted tool、未対応fieldは黙って落とさず拒否する。
保存opencode要求は作業用2件が変換可能で、タイトル用1件は異なるreasoning指定のため拒否する。
この差を解決したCLI profileを本試験前に登録する必要がある。

`NativeSocket`は既存native brokerへ一つの長さ付きJSON frameを送り、同じframe形式で受ける。
認証情報は一切扱わず、credentialを持つ既存native processに任せる。エラー時の再送はない。
空の隔離auth storeを使う検査では、要求がnative policyを通ってauthで止まり、provider admissionはなかった。
Chat変換でreasoningを失うことを避けるため、現時点ではResponses wireだけを対象にする。
各CLIのResponses profile、HTTP/SSE配送、hrns用のUnix予算proxy、実モデルのtool往復はまだ未接続。


## Responses client profileとsummary設定

`Adapter(..., responses_profile=True)`はPiをopenai-responses/low thinkingへ、opencodeをlow variantへ設定する。
opencodeには固定titleを渡すので、このprofileでは別モデルのtitle生成は行わない。既定profileは変更しない。
2つの実CLIで、synthetic encrypted reasoningが次の要求へ残ることを確認した。

Piが送る`reasoning.summary=auto`は変換で捨てない。native brokerに`--reasoning-summary auto`を追加し、
親が登録した値と一致する要求だけを受け付ける。hrnsのResponses設定は`model_options.reasoning_summary=auto`で、
自動brokerもpolicyとworker設定の両方へ渡す。省略時のreasoning設定は変わらない。
共通wireはlow effort・auto summary・low verbosityを明示して使う。
4つの実CLI要求を、空auth storeのnative brokerでpolicy通過後にauth停止するところまで確認した。
これは認証済みのtool往復ではない。HTTP/SSE配送とhrns Unix予算proxy、および新profileとOS隔離の結合が残る。


## HTTP/SSEとUnix予算frontendの結合

`ResponseUpstream`は要求を共通native契約へ写し、既存NativeSocketへ1回送る。
返答のmodel一致を確認し、HTTP clientへはbuffered SSE、hrnsへは長さ付きJSON frameで配送する。
refusalはtransport失敗へ置換せずrefusalとして保ち、encrypted reasoningとusageも保持する。
Unixのbudget_status RPCは同じwalletから読み、生成枠を消費しない。未確定予約を含むときは推定印を付ける。
namespace付きhrns function群もhosted toolsを許可せずに扱う。

実hrns/Pi/opencodeを隔離し、同じ予算コード経由でreadツールを呼び、実fileのmarkerが次の要求へ入ることを確認した。
各trialは2要求・50 synthetic tokensで、上限後の追加生成は上流へ届かない。hrnsはモデル用Unix socketも明示したものだけへ接続でき、
上流socketへの直接接続はconnect-only検査で拒否した。socketはcandidateが書き換えられるdirectoryに置けない。
準備時のnc -z対照は失敗として保存し、接続syscallだけを行うRust検査へ置き換えた。許可範囲は広げていない。

これはframed synthetic brokerでの経路検証で、providerがreadを指定している。実モデルtool往復の成功ではない。
新規実モデル要求0件。実入力上限・料金/tier・実API実行manifestの登録後に、認証済みの共通経路を確認する。

`probe_clients.py` runs only the pushed, hash-frozen one-shot live tool plan. The
2026-11-11 registration completed six real requests across hrns/Pi/opencode, all
three passing the physical-file tool roundtrip. See
[`analysis.json`](../evidence/sustained-goal-live-clients-probe-20261111/analysis.json)
and its raw-record archive. Zero encrypted reasoning items were emitted, so live
opaque-reasoning preservation was not exercised. This is wiring qualification,
not an endurance or task-efficiency score. The output directory remains present
to prohibit replay even after disposable client state was archived.

`live_pilot.py` composes the existing exact-event controller, common live delivery,
isolation, offline vendor source, checkpoint and independent grader for the
four-stage development task. `dependencies.py` writes only a selected public
vendor config into each fresh Cargo home. `quiescence.py` pauses the registered
private opencode server group while checkpointing and grading, rejecting pending
provider usage. It resumes the group even if grading raises. Native client output
limits are now explicit/frozen. The 74-test preflight includes actual offline
CSV/JSON compilation in the isolated grader and guard coverage of capture/grade.
The pushed pilot manifest is required; no retry, no grade feedback, no fault
recovery or long-duration claims in this first business calibration.

The first four-stage live campaign stopped for an evaluator environment defect;
see its preserved `analysis.json` and raw archive. `private_server` had copied the
environment before the wrapper installed compiler/Cargo settings. The fix snapshots
after preparation. `test_server_tool_environment.py` now exercises compilation
through the actual opencode server's shell tool, including offline CSV/JSON deps,
Cargo.lock generation and binary output returning to the synthetic provider.
All 75 tests pass. No live campaign was rerun as part of this fix; the 17-request
failed campaign (one unknown usage reservation) and two unexercised arms remain.

The v2 development campaign stopped for a grader contract defect. Operational
refunds legitimately changed balances, but the frozen grader required the initial
balance. Frozen false verdicts remain in the raw archive. The future grader's
`opening_data_preserved` probe replays original invoices on a separate copy and
requires unchanged current observations, allowing legitimate refunds. Oracle
controls cover partial/full refunds, missing/moved/changed invoices, erased refund
history and invalid summaries; all 80 tests pass. Original state bytes remain
unchanged. No old model checkpoint was rescored and no new model run was started
for this correction. Operational-report completeness and long-duration/fault
recovery are still separate unproven requirements.

The v3 live calibration stopped at actual hrns exec: nested macOS Seatbelt
application failed before the compiler started. Its 17 measured requests and
partial report remain frozen. A separate zero-model qualification now uses the
existing Rust `executor-serve` Docker service. Adapter accepts an explicit hrns
`executor_socket`; CandidateSandbox grants only that endpoint and refuses sockets
inside candidate-writable areas. `test_hrns_executor_profile.py` exercises the
actual exec tool inside client Seatbelt, compiling offline CSV/JSON dependencies,
running the binary, checking the cleanup journal and denying parent reads.
All 83 checks pass with the fixed image recorded in v3 evidence. This is a
Linux/arm64 Rust 1.99.1 profile; host builds use macOS Rust 1.96. The live driver
has not yet adopted the service lifecycle, Pi's own bash build remains to be
qualified, and a green fixture alone does not establish live campaign readiness.
Register and disclose the completed three-client environment before running it.

`native_executor.py` now owns the native service lifecycle used by both driver
and actual-tool fixture. It records invocation/PID/cleanup, requires no pending
journal at checkpoint, and treats cleanup uncertainty as fatal while remaining
broker shutdown continues. Pi's own bash build is now qualified alongside the
actual opencode server shell and hrns exec. The latter uses separate build/run
commands so transferred artifacts must work in a subsequent container.
Full suite: 86 checks; after expanding that fixture, its three checks pass again.
See v4 preflight/plan. v4 explicitly calibrates heterogeneous practical profiles
with a common host acceptance compiler, and forbids matched performance/endurance
ranking claims. No model requests were made by preflight itself.

## Pi print-modeの無入力継続の実測

[実CLI・模擬providerの記録](../evidence/pi-no-input-continuation-20261111/result.json)では、
明示sessionの初回要求1件後、`-p --continue` を無入力で実行しても要求は1件のままだった（exit 0）。
セッション選択はモデルの再駆動の証拠ではない。AdapterのPi無入力継続は未対応のまま維持する。
これは実モデル0件の経路確認で、拡張や共通の中立継続メッセージを否定する結果ではない。
hrns自身もnative resumeで中立userメッセージを補うため、公平な長期比較では候補側の継続状態を起点に、
同一の中立通知を使う契約を別途資格確認する。controllerが次の作業を選ぶことは許さない。

## 共通の明示中立通知の経路確認

[3製品の実CLI・模擬応答](../evidence/common-neutral-continuation-20261111/run-1/result.json)で、
保存sessionへ同じ中立通知を送り、元goalを再送せず元goal・assistant履歴・opaque reasoningが保持されることを確認。
各2模擬要求、実モデル0。Piの無入力継続が駆動しない結果を変更するものではない。
候補自身の継続状態・作業遂行・中断副作用回復は未資格であり、この通知を定期再送するだけで持続性とはしない。

## 候補所有の継続状態gate（評価専用）

`goal_continuation.py` は元goalを初回だけ配送し、候補が `GOAL_STATE.json` に書いた
新しいrevisionの `active` からのみ共通の中立継続通知を送る。`waiting` はreasonと
1〜86400のwait_secondsを候補が選び、保存したwake時刻までモデル要求を出さない。
`completed`/`blocked` は追加要求を止める。completedは自己申告で、外部受入ではない。

必須guard、共有財布、wall期限、最大invocation数を固定し、予算がなければ配送しない。
controllerのintent・観測receipt・状態は候補workspace外でdurableに保存する。
曖昧な配送は再送せず、完成済みadapter receiptと死んだprocess groupの確認だけでreconcileする。
claim観測直後のcrashでも、同じ待機を繰り返し適用しない。
永続executor/private serverには登録した静止確認guardを必須とする。

[検査記録](../evidence/candidate-goal-continuation-20261111/verification.json)は10 unit、
102回帰（実機指定等14 skip）と3実CLIの模擬応答経路。候補役providerは固定tool応答で
active→completedを書くだけで、実モデル0。自律判断・仕事の進展・長期遂行の得点にしない。
現在は初期goal＋候補継続のみ。将来業務連絡の配送と全製品の障害回復は未統合のまま。


## Native goal と共有財布の接続校正（2026-11-12）

`test_native_queue_budget.py` は実 Full CLI の `--daemon` / `job.goal` を既存 Gateway/Budget に接続する。
モデルはローカルの固定応答であり、実モデル呼出しは0。native 親が自分で実行枠を再開し、
試行上限・campaign 合計上限を補充せず、usage 欠落では予約を残して他の試行も止めることを確認する。
別の試行に未使用枠がある場合、単一試行の既知上限到達だけでは campaign を停止しない。
Unix/Responses → 既存 ResponseUpstream の変換経路も通し、opaque reasoning が native 再開後に残ることを確認する。
記録: `eval/evidence/native-goal-wallet-20261112/`。価格・100入力token枠・usage は模擬値で、実際の入力上限証明や請求額ではない。

この transport は新しい有料比較 runner にまだ登録していない。既存の凍結済み runner/plan は変更しない。
実モデル開始前には、native 親の private queue を扱う隔離方針、子の実 executor、実認証経路、
全トラフィックの共有財布通過、実入力上限、価格・モデル・環境・採点・停止/排出条件を検証し、
新しい比較 manifest と runner を commit/push して固定する。模擬比較を自律遂行や上位成績に読み替えない。

## native親の隔離確認（2026-11-12）

`native_parent_isolation.py` は評価用macOS Seatbelt profile。親は自身のqueueだけを更新でき、
登録した予算・executorのUnix socketを使用する。host execは登録した信頼済みbinaryに限定し、
workspaceのコードは別Rust native executorのDockerで実行する。

`native-parent-isolation-20261112/run-2` は実OSと固定Docker imageで2試験合格。
親からcontroller canaryの読書き、credential socket、未登録TCP、host shell起動を拒否し、
許可queue更新と2つのsocket接続は成功した。実際のcargo build中のbuild.rsからも親queue・
wallet読取とcredential/TCP接続が失敗した。executor正常終了・journal削除を確認。
providerは固定応答、usageと価格はfixture、実モデル呼出し0件。全般的な安全認定、
モデルによる自律判断、長期遂行、比較環境の整合を証明する試験ではない。

## native goalの成果取得

`NativeQueueGoal.capture(..., executor=..., wallet_factory=...)` は、terminal receiptとqueueの一致、
native親の終了と登録process groupの消滅、専用executorの静止、共有walletの未決済要求0件を
確認してから既存checkpointを取得する。取得前後に条件を再確認し、変化・不明状態は拒否する。
旧adapter用の`checkpoint.capture`をnative profileへ直接使って静止検査を省略する経路も拒否する。
保存したものは成果・運用データのコピーであり、全agent記憶の復元や外部受入合格ではない。
executorの能力は当該親専用であることを登録する。登録group外へ逃れた悪意のあるprocessの
不存在をこの検査だけで保証するものではない。

## native完了申告と独立受入の接続

`native_assessment.assess` はnativeの静止checkpointから既存の隔離build/gradeへ接続する。
checkpointと同じterminal hash、`claimed_completed`、外部の`graded`と`grade_pass: true`が
揃った場合だけ`accepted: true`とする。未確定の取得、採点不能、単なる完了申告は合格にしない。
出力先は排他的に作成し、失敗もassessment.jsonに保存する。継続・再試行や候補への採点結果の配送はしない。

[接続検査](../evidence/native-goal-assessment-20261112/)では実native親・Docker build・
コピー採点を通し、業務機能のないRust成果が完了申告しても不合格になることを確認した。
providerは固定応答で実モデル0件。集計の正対照はmock graderによる契約試験であり、
候補の業務完遂実績ではない。次は新しい登録済み実モデルrunnerへの接続が必要。

## native親を実モデル校正するrunner

`live_native_parent.py` は別版の単発開発校正runner。初期goalを一度だけnative親へ投入し、
製品自身の継続を観測、停止と会計drain後に独立採点する。課題・runtime・全評価sourceのhash、
context予約上限、価格・予算・モデル設定・Docker資源を固定し、計画とsourceのpush一致を開始時に検査する。
[新規登録](../evidence/native-parent-live-calibration-20261112/plan.json)の上限は
80要求・600万tokens・保守的API換算$10、経過900秒・最大4 iteration。単独の既知課題校正で、
Pi/opencodeとの同条件比較や14日試験を代替しない。旧runnerと凍結試行は変更していない。

[runner資格確認](../evidence/native-parent-runner-qualification-20261112/)は合成認証と固定upstreamを使い、
製品所有の2 iteration、外部不合格、全usage決済、executor停止、二重起動拒否、credential非混入を確認する。
実モデル呼出しは0。実モデル試行は登録のpush後に一度だけ開始し、結果を同じ登録領域へ保存する。

### native親の実モデル校正の終了

[原結果と監査](../evidence/native-parent-live-calibration-20261112/conclusion.md)。
4 native iteration、67要求・1,582,660 tokens、外部18/18合格。ただし最終モデル判断は
回帰検証が残るpartialで、iteration上限により停止したため登録上の総合判定は不合格。
保守的API換算$0.656139、Standard/short参考$0.15065832、実請求額は未取得。
同じ試行を延長・救済・再採点しない。全生記録のarchiveとread-only監査を保存し、
終了した作業コピーのみ整理した。次は残りgoal枠を踏まえた検証配分と共通実行環境の比較を進める。

## 残りgoal枠の案内をABBAで比較する

`live_goal_envelope_delta.py` と[別登録](../evidence/native-goal-envelope-delta-20261112/plan.json)。
旧版・新版・新版・旧版で各2回、新しいsession/workspaceを使い、同じ課題・モデル・推論設定・
Docker実行環境・採点を固定する。各80要求/600万tokens/$5、計320要求/2400万tokens/$20。
財布は試行別に分割し、試行数と各上限の和を総上限にする。排他的なcampaign intentにより再起動再実行を拒否し、
会計不明・cleanup不明・上限不整合では後続を未実施として保存する。
正式完了申告と外部受入、会計・停止確認を必要とし、partialの機能合格は別表示のまま。
[無モデル検査](../evidence/native-goal-envelope-delta-qualification-20261112/)は合成認証・固定upstreamで
両実binaryのDockerビルドとnative継続を通す。少数の既知課題比較であり、他製品・未見課題・数週間の順位は判定しない。

### ABBAは1試行目のusage不明で中断

[原結果と監査](../evidence/native-goal-envelope-delta-20261112/conclusion.md)。23要求分336,255 tokensは
確定したが、24番目がNativeErrorでusage不明。予約を保持し、後続3試行は未実施のまま終了した。
外部採点はunknown terminalによるcheckpoint拒否で未実施。新版への効果・効率・順位は判断しない。
元の停止規則を緩めず、この試行を再送しない。

以後の診断ではRecordingTransportとGatewayが許可したerror kindだけを保存し、例外本文やcredentialを
書き出さない。並行完了の順序が入れ替わっても元のrequestへresponse/errorを結び付ける。
[4件の専用検査と回帰](../evidence/native-error-diagnostics-20261112/)は実モデル0件。
将来の分類記録は、今回失われたkindを復元したものではない。

## Piのnative command backend

`pi_native/extension.ts` はPiの公開BashOperationsを既存Rust executorへ接続する評価用拡張。
専用のprivate config（socket/workspace/wall_seconds/output_limit）を
`HRNS_PI_EXECUTOR_CONFIG`で指定する。NodeやPythonによるhost shell実行fallbackは持たない。
Piのinherited envは転送しない。timeout/cleanup不明/切断/出力欠落では成功にしない。
`pi_native_isolation.py` は登録Node・Pi package・extensionに限定した実験的macOS境界。

[無モデルの実CLI検査](../evidence/pi-native-executor-20261112/)は公開tool APIと実Pi CLIで
Linux build→別commandで実行、mtime保持、親capability不達と正常操作を確認する。
実モデル比較runnerへはまだ組み込んでおらず、他製品との同条件比較や上位判定は未完。

## OpenCode shellだけのnative接続

`opencode_native/index.ts` と `test_opencode_native_executor.py` は公開transformでbuiltin file toolsを保ち、
shellをRust executorへ接続する評価用adapter。OpenCode 2.2.6、固定provider3要求で
Linux cargo offline build→別commandでbinary実行を確認した（実モデル0）。
plugin active確認前の呼出しを禁止し、backgroundは未対応として拒否する。
[失敗を含む機構記録](../evidence/opencode-native-executor-20261112/verification.json)。
ホストのfile/process/network隔離は未検証で、同条件比較の資格確認は未完了。

`opencode_native_isolation.py` によりserverとCLIを同一profileへ閉じ込めた
[追加qualification](../evidence/opencode-native-isolation-20261112/verification.json)も通過。
実server内の同一probeは隔離なしで全7操作成功、隔離下で親file read/write・credential socket・
未登録TCP・host shell/compilerの6操作拒否とworkspace書込成功を確認した。
builtin read/patchも実行し、5固定provider要求でnative build/runとcleanupを確認。実モデル0件。
前段のホスト隔離未確認はこの選択構成では解消したが、共通上限・継続契約の統合登録は別途必要。

## 共通command比較の組立

`common_executor_clients.py` を3製品の実CLI資格検査と `live_common_goal.py` で共有する。
hrnsは `common_worker_isolation.py` のbudget/executor socket限定profile、Pi/OpenCodeは既存の
native接続profileを使用。新runnerの有料比較は未登録・未開始。
[機構記録](../evidence/common-executor-assembly-20261112/verification.json)は固定providerのみ。
各80要求/6M tokens/$10・合計$30は登録案。command出力65536の共通設定は最終実CLI検査で通過。正式な価格・
全source/runtime hash・環境説明を固定してから登録する。中立resume校正とnative親の自律遂行は別表示する。
