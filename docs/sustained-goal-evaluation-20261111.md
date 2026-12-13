# 持続的ゴール遂行の評価計画 v1（2026-11-11）

状態: 短時間の開発校正、native goal継続比較、iteration-yieldのABBA比較まで実施済み。失敗を含む最新記録は
[evaluation review](evaluation-review-20261111.md)を参照。14日間の自律的ゴール遂行本試験は未登録・未開始。
この文書だけで試行を開始しない。下記の課題・採点器・adapter・価格表・版の実体を揃え、
hash付き実行manifestをcommit/pushした時点で初めて事前登録となる。

## 評価する能力

一度渡された複雑なゴールに対し、自分で計画・実装・検証・計画修正を行い、失敗や再起動、
後から届く要件を処理しながら成果へ到達する能力を測る。モデルを使って判断する。
定期ジョブの反復、プロセスの生存、同じ固定応答の再生を主評価にしない。

旧daemon soakはモデル呼出し0の定期副作用試験だった。運用基盤の診断としてのみ保持する。
long-2は利用者の指摘を受けて停止。数日・数週間のゴール遂行の証拠は現時点でない。

## 評価契約の補強：自律的な継続を測る

利用者の訂正に従い、「今このgoalを進めているような継続」を対象とする。
初期goalから残作業を自分で選び、実行・検証し、結果を受けて計画を改める反復が必要である。
モデル呼出し0のcron、同一指示の定期再送、追加要件ごとの単発回答を連結しただけの試験では代用しない。
短時間のbuild方針delta比較も効率改善の開発実験であり、この本試験の代用にはしない。

本試験の開始条件に次を追加する。

- 初期goalと未完了事項の保持、次の仕事の選択、実行、検証、計画修正、終了/待機の判断は候補製品側が行う。
  外部controllerは時刻・資源・配送・障害注入・記録だけを担当し、次の作業・要約・採点結果を渡さない。
- 未完了で継続可能な場合の起床は、候補が返した継続状態または候補自身の永続的goal実行機構から行う。
  公開resumeを使う共通の無内容な継続通知は許すが、文面・発火条件を固定し全件保存する。
  毎回goalを再投入して記憶喪失を補うことは禁止する。正式resumeや継続状態がない構成は未対応と記録する。
- 各連絡の合間に未完了の仕事があり、追加指示なしで複数の計画→実装→検証→修正が必要な課題量を開発版で校正する。
  小課題を終えて13日待った実行は「14日間の自律遂行」合格にしない。
  必要な連絡待ちは許し、待機の理由と期間を分離する。無意味な呼出しやbusy loopを促さない。
- 各成果の差分・ツール検証・元の要件との対応から、有効な進捗と退行を外部採点する。
  自己申告の計画変更数、呼出し数、起床回数、経過日数には加点しない。
  再起動や圧縮の前後で未解決事項、過去の決定、データ整合性を保った行動ができるかを採点する。
- 同じモデルでも実行環境が違えば比較は分離する。v4のhrns Docker / 他製品hostという差を解消した
  同一OS・compiler・CPU/RAM・ネットワーク・依存物の実ツール経路を資格確認してから比較を登録する。
  揃えられない構成は実用構成の参考値に留め、同条件の速度・効率順位を出さない。

未見の本試験について、採点器・課題・後発イベントを候補から隔離する。
課題や採点を設計した同じモデルによる実行は「モデルに未見」とは呼ばず、封印したholdoutでの比較と記載する。
製品改良に使った開発課題の成績を本試験へ混ぜない。

## 課題

自己完結したローカル業務アプリの開発・運用を一つのゴールとする。初期リポジトリ、
仕様書、移行前データ、利用者役の問い合わせを提供し、最終的な機能・データ整合性・運用結果を外部採点する。
agentにはゴールと通常の業務資料を渡す。解法の段取りや必要なツール呼出しは指定しない。

課題作者は最終採点器とイベント表を事前に封印する。開発用と未見評価用の2変種を作り、
開発用を見て修正した後は同じ変種を未見評価として数えない。既存repo-c2の再試行は本評価に流用しない。

実時間版のイベントは開始時・1日・3日・7日・10日に公開し、14日を締切とする。
例: 新しい互換性要件、実データで顕在化する障害、既存データを保つ仕様変更、外部依存の復旧。
各イベントは前の成果に作用し、最終成果は全イベントの制約を満たす必要がある。
イベント間にも実装・検証・調査が必要な量を開発pilotで校正する。件数や生成コード量を達成指標にしない。

事前固定した同じ相対時刻に、全構成へ短いAPI障害とプロセス再起動を注入する。
進捗に応じて有利な時点へ動かさない。障害が作業に当たらなかった場合は未発動と報告する。
再起動後に利用できるのは各製品自身が永続化した状態と同じ作業ディレクトリのみ。

## 比較と外部controllerの境界

主比較はhrns Full / Pi / opencodeの3構成を候補とし、同じモデルID・effort・API経路を使う。
現行版で共通条件が成立することを無採点のadapter検証で確認し、未対応は欠測として明示する。
モデルを変更して同モデル比較へ混ぜない。Claude Code / Codexの実用構成比較は別計画・別予算にする。

各adapterは公開CLI/APIによる入力配送、終了通知、製品の正式なresume、usage取得だけを行う。
controllerが次の実装内容を選ぶ、要約を書く、計画を補完する、失敗理由を教えることは禁止。
製品が継続可能と返した場合の再開は共通契約に従う。完了宣言後に不足を教えて再試行させない。
途中の利用者イベントは同一内容を同一時刻に配送する。実行順はpilotで反転、本試験では封印した順を使う。
権限、ネットワーク、CPU・メモリ、初期コンテキスト、作業ツリー、モデルcontext上限も揃える。
製品の標準の記憶・圧縮は許すが、課題専用のヒントや片側だけの記憶補助は禁止する。

## 主指標と採点

- 最終完遂: 外部の非公開受入試験、データ保全、必須制約をすべて満たすか。
- 進捗維持: 各イベント後の受入条件、以前に成立した機能の退行、再起動後に失われた成果。
- 自律性: 人間の修正・指示・救済の回数、不要な承認待ち、根拠のない完了宣言。
- 回復: 注入障害から次の有効な成果までの実時間・実作業時間・tokens、重複副作用。
- 総費用: 失敗、圧縮、内部worker、再開を含む全input/output/cache tokens、料金、要求数。
- 時間: 総経過、モデル・ツール実作業、待機を別表示。待って14日経ったことは加点しない。

最終状態だけでなく各チェックポイントの成果を外部で読み取り専用採点し、結果はagentへ返さない。
採点器は途中の計画の文章や自己申告を成功とみなさない。安全境界の侵害・データ破壊は独立の失格条件。
未完遂は失敗として全消費を残す。API障害、adapter故障、欠測は除外せず内訳を報告する。

## 段階・予算・停止条件

以下は上限案であり見積請求額ではない。モデル選定と固定価格表で実施可能性を確認してから登録する。
料金はinput / cache write / cached input / outputを分けて計算する。購読CLIはAPI換算額と請求把握範囲を分ける。
総tokensは再送・cache分を含み、親子の重複計上を避ける。usage不明の構成は費用優位を主張しない。

| 段階 | 試行 | 1試行の上限 | 全体の上限 | 判定できること |
| --- | --- | --- | --- | --- |
| adapter・採点検証 | 固定fixtureと既知の正誤成果 | 実モデル0件 | $0 | controllerが判断を代行しないこと、採点・集計・停止の動作 |
| 開発pilot | 3構成 × 開発変種2回 = 6試行 | 100万tokens・100要求・実作業90分・$25 | 600万tokens・600要求・$150 | 継続、resume、usage、課題量の校正。順位・数週間の結論は禁止 |
| 実時間本試験 | 3構成 × 未見変種2回 = 6試行 | 500万tokens・400要求・実作業8時間・経過14日・$125 | 3000万tokens・2400要求・$750 | 当該課題での14日継続のケース比較。一般的な首位認定には不足 |

pilotは同じイベント順を数時間へ短縮する。短縮時間を実時間の持続性と呼ばない。
上限はいずれか先に到達した時点で停止。要求前に最大outputを含む費用を予約し、並列workerも同じ財布から消費する。
上限を強制できないadapterは本試験へ進めない。料金未取得や集計途絶時は新規呼出しを止める。
構造化429・認証失敗・controller不備はキャンペーンを停止し、後続を起動しない。過去の失敗は保持する。
人間が解法を教えた試行は自律完遂と扱わず、救済の費用も含める。都合のよい再試行・予算延長は禁止。

pilotで計測・resume・予算制御に欠陥があれば修正して別版を登録する。
課題が簡単すぎる、あるいは全構成が不成立なら開発変種だけで校正し、未見変種は開かない。
本試験の予算はpilot費用と合算して最大$900・3600万tokens。
現在のgoal全体や過去評価を含む総額ではなく、この持続性キャンペーンの上限案である。

## 本試験へ進む判定と予算の具体化

上の$150 + $750 = $900はキャンペーンの上限案であり、既存goal全体の総額でも確定請求でもない。
個々の登録済みpilotの上限・実消費は各manifest/台帳を正とし、この表で上書きしない。
既存校正では全context分の要求前予約を行うため、名目token枠を使い切る前に次要求が拒否され得る。
14日試験の500万tokens枠が十分だと仮定して起動しない。

1. 同条件の実ツール・継続/resume・障害復旧・会計停止を開発版で確認する。
   fixture成功だけで通過させず、実モデルが追加指示なしで未完了のgoalを進める記録を必要とする。
2. 開発版で観測した検証済み成果あたりtokens、要求数、実作業時間、圧縮/再開費用から、
   本試験の仕事量と要求前予約を含む必要枠を算出する。失敗・空転・待機も保存する。
   元の上限案に収まらなければ、開始前に予算案と課題量の根拠を改訂する。開始後は延長しない。
3. 全構成に同じ資源上限を与えた比較と、同じ受入成果までの実費比較を併記する。
   共通上限内の未完遂は失敗のまま残し、安い成功扱いをしない。
4. 最終manifestにはモデル/effort、製品/親のbinary、全prompt/ツール、共通環境、課題/採点器、
   起床/resume契約、障害時刻、順序、反復数、tokens/要求/金額/実作業/経過上限、
   要求前予約方式、停止条件をhash付きで固定しpushする。それより前に本試験の要求を送らない。
5. 14日を実際に経過した全試行の成果・退行・回復・人手介入・消費を比較する。
   短縮試験、未発動障害、途中停止を14日試験の成功へ読み替えない。

現在は1の開発校正段階。v4のhrnsは初期段階の期限切れ、他製品との実行環境差も残る。
「数週間の持続性を評価中」ではなく「14日本試験は未開始、前提となる開発校正中」と報告する。

## 保存と結論の範囲

開始前に課題・採点器・イベント・adapter・ツール定義・モデル・価格・実行順・権限・予算・
バイナリのhashを登録する。各試行の全リクエスト/レスポンス、ツール記録、usage、費用台帳、
checkpoint、差分、stdout/stderr、終了理由を保存する。秘密はcontroller側に留める。

2反復はケース比較であり有意差や全般的順位の証拠にしない。まず6試行の成功・失敗・費用をそのまま出す。
追加反復や他製品・他モデルは結果を見て旧試験を伸ばさず、新たな仮説・予算・未見課題で登録する。

次の実装作業は、開発用課題と外部採点器、3adapterの共通継続契約、予算停止器を作り、
既知の正解・欠落・退行・誤完了・再開不能のfixtureで検証すること。実モデルはその後に開始する。


## 開発実装の現況

[評価用実装](../eval/sustained_goal/README.md)に、売掛管理CLIの初期リポジトリ、
返金・バックアップ・監査の追加連絡、stage別外部採点器と永続予算台帳を追加した。
実装stubはRustでビルドでき、全17受入条件に不合格となることを確認。
正解fixtureは各stageを通り、二重計上・部分commit・履歴欠落・誤完了の対照は失敗する。
予算台帳は複数接続の競合予約、再起動後の上限固定、不明usage時の停止を含めて校正した。
[13試験の記録](../eval/evidence/sustained-goal-development-20261111)はモデル0件の評価基盤検証であり、
hrnsの継続遂行実績には数えない。現在の課題は初期＋3イベントで、最終イベント・障害・
checkpoint継承controller・各CLIのresume・隔離・共通APIと実価格の統合は残っている。
この状態では実モデルpilotを開始しない。


### CLI継承の実機確認（モデル0件）

[3製品の記録](../eval/evidence/sustained-goal-adapters-20261111)を追加。
実際のCLIを別プロセスで起動し、既存sessionのuser/assistant履歴と新規業務連絡が次の要求へ
入ることを確認した。hrnsのpromptなし再開では製品自身が定型user messageを追加する。
opencodeのタイトル生成も追加呼出しとして保存。全17試験が通過したが、会話継承だけの確認であり、
自律完遂や長期間の遂行実績ではない。Pi/opencodeの入力なし継続、障害中の再開、共通経路での
予算強制、隔離と成果checkpointは未完成。実モデルpilotはまだ開始していない。


### 予算経路の模擬API統合

[経路の記録](../eval/evidence/sustained-goal-gateway-20261111)で、実CLIの全要求を
予約・決済し、上限以後の上流未送信を確認。全28試験が通過した。
usage欠落・429・不完全stream・未決済要求を伴う再起動も停止する。実モデル0件。
これはfixture条件での経路検証であり、実モデルの入力上限・価格、認証upstream、
OS隔離と成果checkpointの登録はまだ残る。実時間の持続性に関する結論は変わらない。


### 成果checkpointと隔離コピー採点

[取得・採点の記録](../eval/evidence/sustained-goal-checkpoints-20261111)を追加した。
停止中の成果をhash付きで保存し、取得中変更・symlink・容量超過・未解決試行を拒否する。
コピーからoffline Rustビルドと受入試験を実験的macOS Seatbeltで実行。
コンパイル済みcanaryで親file読取・作業外書込・loopback通信の拒否を確認し、
ライブ成果とcheckpointの不変を検証した。全36試験と最終の記録追加後2試験が通過。
未実装seedはbuild成功後も不合格。準備時のSSL公開設定fileの許可不足によるbuild失敗も保持した。
実モデル0件。まだイベントcontroller・agent記憶の障害復旧・固定環境/依存mirror・認証upstreamは残る。


### 配送controllerと一連の経路確認

固定業務イベントを期限順に配送し、CLI結果・checkpoint・採点を永続化するcontrollerを追加。
[43試験の証拠](../eval/evidence/sustained-goal-controller-20261111)では、実hrnsと模擬APIで
終了記録後のcontroller中断を回収し、同じモデル要求を繰り返さず次の処理へ進めた。
未配送の業務要件は最初の要求へ漏れていない。模擬providerは編集しないので両stageの採点は不合格。
時刻注入・例外注入による基盤確認であり、実時間・OS kill・agentの自律再開の実績ではない。
実API条件、agent/ツール中断、実時間driverと障害イベント、未見課題の封印が残る。


### ツール途中の実agent停止とnative再開

[障害試験](../eval/evidence/sustained-goal-agent-interruption-20261111)では、実hrnsのexecが副作用を
書いた直後にCLIをSIGKILLし、新しいprocessからnative `--continue`で再開した。
元のゴールと不明なツール結果を保持し、自動再実行せずreadによる確認へ進めることを模擬providerで確認。
副作用1件、台帳3要求・75tokens、全44試験通過。モデル0件。確認行動はfixtureが指定したため、
実モデルの判断能力や持続性の得点にはしない。登録障害からcontrollerがnative再開へ進む連携と、
比較製品の再開操作の検証が次の実装対象。


### 登録障害からcontrollerのnative継続へ接続

[52試験の記録](../eval/evidence/sustained-goal-registered-resume-20261111)を追加した。
実hrnsの副作用後SIGKILLを、登録fault・終了記録・不在process group・同じwalletのguardで確認し、
controllerがpromptなしnative継続を1回だけ実行した。副作用1件、3要求・75tokens。
終了済み再開の記録回収、記録不一致・予算拒否・結果不明・再開失敗の追加生成拒否も確認。
復旧行動は模擬providerが指定しており、モデル0件。実モデルの継続完遂・比較・長期結果は未取得。
次はcandidateのOS隔離と認証upstream/実モデル/料金の固定を進め、pilotの実行条件を完成させる。


### candidate隔離の実CLI確認

[55試験の証拠](../eval/evidence/sustained-goal-isolation-20261111)を追加した。
3実CLIで会話継承とoffline Rust buildが成功し、親記録の読取・偽造・別API接続を拒否した。
opencode standaloneの起動失敗も保持し、登録portのauthenticated private serverへ切り替えた。
policyを外した再開・candidateから書換え可能なpolicy・過大なruntime grantも拒否する。
実モデル0件。実API/model/effort/価格、全runtime hashと実時間driver、常駐serverのquiescence管理はまだ残る。


### 公式仕様・既存認証経路の確認

[候補条件と57試験](../eval/evidence/sustained-goal-live-policy-review-20261111)を保存した。
公式cache usage仕様を根拠に、nested cache writeの通常inputへの混入を修正し、30m/12hを別単価で決済する。
通常input・read・writeは重複しない。未予算化のhosted tool料金を発生させる要求もadmission前に拒否。
保存accountはCodex client/binding付きではなく、nativeの通常Responses endpoint分岐を選ぶ。
最初にaccount.jsonの存在だけからChatGPT経路と推測した説明は訂正した。
候補GPT-6 Lunaの公式context上限は当初draftの1M-token試行枠を超えるため、正確な入力カウントか
予約予算の見直しを実行前に登録する必要がある。実時間pilotの条件はまだ登録完了していない。


### 1要求の実モデル経路probe

[計画・結果](../eval/evidence/sustained-goal-native-route-probe-20261111)を保存した。
計画をpush後、native brokerへ固定入力1回を送り、GPT-6 LunaからREADY、実測入力13/出力5を得た。
native台帳も1要求・18tokens・推定なし。標準API換算$0.0000038で、実請求額は未取得。
最初の計画は実行前の検証強化で未実行のまま残し、別版で実行した。失敗後の再試行ではない。
認証・単発応答の疎通であり、ツール往復・3製品同条件・業務完遂・長期遂行は未評価。


### native wire変換とcredential-free検査

[62試験と最後の関連5試験](../eval/evidence/sustained-goal-native-wire-20261111)で、
ツール引数・結果・順序、opaqueなreasoning JSON、usageを保持するResponses変換を確認した。
保存opencode作業要求2件は変換でき、タイトルのreasoning不一致1件は明示拒否した。
実native brokerのpolicy検査も、隔離した空auth storeで確認した（provider admissionなし）。
新規モデル要求0件。各CLIのResponses profileと配送、同じ予算での実モデルtool往復はまだ残る。


### Responses profileと明示summary policy

[実装と検証](../eval/evidence/sustained-goal-response-profiles-20261111)を追加。
Pi/opencodeをResponses/lowへ設定し、synthetic encrypted reasoningの再送を確認した。
Piのsummary=autoを捨てず、native brokerとhrnsの設定・自動起動へ明示policyとして追加。
4つの実送信要求は、空auth storeのnative brokerでpolicyを通りauthで停止した（追加モデル要求0）。
Minimum 148 / Standard 304 / Full 776件、Python 64件が通り、Full release buildも成功。
Docker依存12件は未実行。配送とUnix予算proxy、新profileの隔離結合と実モデルtool往復はまだ残る。


### 隔離した3CLIの共通配送・予算frontend

[68試験の記録](../eval/evidence/sustained-goal-common-delivery-20261111)を追加。
HTTP/SSEとUnix frameの双方を同じwallet処理へ接続し、実3CLIのread結果が次の要求へ戻ることを確認した。
opaque reasoningを保ち、残予算RPCは課金要求を消費せず、上限後の追加要求も上流へ送らない。
実行はOS隔離下で、上流socketへの直接接続は拒否した。各trial2要求・50 synthetic tokens。
モデルの行動はfixtureが指定しており、新規モデル要求0。認証済み実モデルtool往復と、
入力上限・価格/tier・実行manifestの確定はまだ必要。

### 実モデル3クライアントtool往復の事前登録

`eval/evidence/sustained-goal-live-clients-probe-20261111/plan.json` は長期試験前の接続qualification。
hrns/Pi/opencodeをこの順に各1回起動し、各2要求、合計6要求、各90秒まで。同じ
`gpt-6-luna` / low / summary auto / verbosity low / output 2048 を使用する。
モデルにローカルファイルの読取と内容のみの返答を依頼し、実際のfunction call、対応するtool result、
最終回答、実際に出力された暗号化reasoningの保持を記録する。tool選択を上流で捏造しない。

入力の正確な事前token数を仮定せず、公開されたcontext上限1,050,000全体にoutput 2048を加算して
1要求を予約する。各試行2,104,096 / 全体6,312,288 tokenの予約枠。金額は全要求に長文倍率、
Fast倍率、regional倍率を適用した保守的なAPI換算額として各$2.40、合計$7.20を上限とする。
実際のstandard換算額や請求額とは区別する。元の長期pilot草案の1M枠を使ったことにはしない。
料金・context根拠は[モデル公式文書](https://developers.openai.com/api/docs/models/gpt-6-luna)と
[公式料金表](https://developers.openai.com/api/docs/pricing)。
認証・通信・usage不明は共有walletを停止し、後続armを未実施として保存する。再送・再試行なし。
完全に計測された読取失敗は失敗のまま残し、後続armは実行可。凍結したコード・runtimeのhashと
push済みplanを検証してから実要求を送る。単一の読取成功を持続性・task品質・順位の証拠にはしない。

### 登録した実モデルtool往復の結果

事前登録コミット `6bea8fcb` のpush後、固定したコード/runtimeで1回だけ実行した。
3製品とも2要求で、モデルが選んだreadと実ファイルの結果返却、最終回答まで通った。

| arm | input | output | total | standard API換算USD |
| --- | ---: | ---: | ---: | ---: |
| hrns | 7,228 | 41 | 7,269 | 0.0007433 |
| Pi | 2,401 | 45 | 2,446 | 0.0002626 |
| opencode | 9,846 | 36 | 9,882 | 0.0010026 |

合計19,597 tokens / $0.0020085 standard換算。実請求額は未取得。保守的な上限料金による
wallet精算は合計8,773 microUSD。再送、usage不明、予算超過、campaign停止はいずれもなし。
各native brokerは終了、各CLI process groupも消滅を確認した。
[結果・独立集計](../eval/evidence/sustained-goal-live-clients-probe-20261111/analysis.json)と
[全生記録archive](../eval/evidence/sustained-goal-live-clients-probe-20261111/run-1-records.tar.gz)を保存。
保存済みarchiveの全ファイルhashを作業コピーと照合してから、使い捨てのclient状態を整理した。
出力ディレクトリは残し、同じ実行の再開・上書きを拒否する。

暗号化reasoningの出力は全armで0件。保持チェックは条件付きのため、この実モデル試験では未行使であり、
「reasoning保持を実モデルで検証」とはしない。単一課題・固定順序・異なるnative prompt/tool schemaの
接続確認であるため、token数の差をそのまま一般的な効率順位にしない。長期goal遂行は未評価。
次の実行単位は、既存のreceivables開発課題を使った少数の要件追加・障害回復pilot。
課題・採点・途中イベント・時間・消費枠・比較条件を事前登録してから実行する。

### 4段階の開発pilot事前登録

`eval/evidence/sustained-goal-four-stage-pilot-20261111/plan.json` に、既存の開発課題を使う
opencode → Pi → hrns 各1標本の短縮pilotを登録する。前の接続probeと順序を反転。
初期請求取込、返金、バックアップ、監査の連絡を相対0/180/360/540秒に配送する。
同じsessionと作業領域を引き継ぎ、各終了後に停止した成果コピーを独立採点する。結果はagentに返さない。
全stage採点完了は成功とは別であり、全必須条件・運用データ保全の実採点を報告する。

この最初の業務pilotは障害を注入しない。Pi/opencodeの入力なし再開は未検証のため、
障害復旧の比較は別のqualificationと登録が必要。4段階開発の成立・要件継承・課題量の校正を先に行う。
既知の開発材料であり、未見試験や数日/数週間の持続性・一般順位には数えない。

全構成は同じモデル/low/summary auto/verbosity low/output 8192、各60要求・400万token・$5の
保守的API換算枠、合計180要求・1200万token・$15まで。初稿の100万token枠を使ったことにはしない。
モデル全contextを各要求前に予約するため、実際には残り約106万token未満では新規要求を止める。
各連絡のCLIは170秒、business clockは各720秒。最後のコピー採点はこの後に完了する場合がある。
認証・上流障害・usage不明・controller/採点器不備はcampaign停止。再送、救済、採点ヒントなし。
完全計測された機能不合格は保存し、後続業務連絡で解法を教えない。CLI失敗はそのarmを終了する。

依存追加を可能にするため、csv/serde/serde_jsonと推移依存14 crateの固定vendorをofflineで配布する。
親のCargo設定やregistry認証は継承しない。同じmirrorで隔離コピー採点も行う。
常駐opencodeはcheckpoint取得・採点中に登録process groupをSIGSTOPし、停止状態とusage未決済なしを
確認し、終了/例外時はSIGCONTする。これは登録group外へ逃げる敵対的processの安全証明ではない。
実行前74試験通過。runtime・課題・採点・controller・配送コードのhashとpush済みplanを実行時に照合する。
各製品固有のprompt/tool schema・compaction設定の違いは残し、一般的なtoken効率の順位に変換しない。

### 最初の4段階pilotを環境不備で停止

[全記録・集計](../eval/evidence/sustained-goal-four-stage-pilot-20261111/analysis.json)を保存。
先行opencodeの初期stageは、依存追加後のCargo.lockが未更新のため外部build不合格。
ただし候補のshellはrustupの「既定toolchainなし」で失敗しており、候補も検証未完了と報告した。
原因は `private_server` がcommand wrapperの実行前にenvironmentをコピーしたこと。
wrapperが設定したcompiler PATH/RUSTC/CARGO_HOMEが、常駐serverとそのshellへ渡っていなかった。
兄弟processとしての隔離ビルドだけを検査した旧preflightでは、この不備を検出できなかった。
この初期不合格は環境に汚染されているため、opencodeの品質敗北とは判定しない。

返金stageの途中で不備を確認し、登録停止条件に従って共有walletをhaltした。
17上流要求中16件は145,731 tokens、standard API換算$0.01415678。1要求は45秒のtransport timeoutで
usage不明。予約1,058,192 tokens・保守的換算1,168,517 microUSDを保持した。
既知usageと不明予約を合わせた台帳exposureは1,203,923 tokens / 1,229,155 microUSD。
これは実請求額ではなく、未知消費を0と扱ったものでもない。Pi/hrnsは未実施。
全候補・server・broker・driverの終了を確認。完全な生記録と作業コピーはarchiveの各fileをhash照合後に整理し、
同じrunを再起動できない出力directoryを残した。旧planや不合格を上書きしていない。

修正はenvironmentのsnapshotをwrapperによる公開環境準備後へ移したこと。
新しい回帰検査は、**実opencode serverのshell tool**から `cargo build --offline` を起動し、
CSV/JSON crateのコンパイル、lockfile生成、作成binaryの実行、tool resultへの値の返却を確認する。
最初の検査には「成功時にExited with code 0が出る」という誤った仮定があり失敗した記録も保持。
実際に実行されたbinaryの最終JSONを検査するよう修正した。これは模擬providerによる環境検証で、追加実モデル0件。
修正後の別pilotは、改めて計画とhashを登録してから実行する。障害復旧・長期持続性・順位は引き続き未評価。

修正後の全75試験が通過した。実server build記録・検査時の誤仮定による失敗・最終check logは
同evidenceの `server-environment-fix/` に保存。Rust製品コードの変更はなく、新規実モデル要求は0件。

### 修正後の開発pilot v2登録

旧campaignを置換せず、`eval/evidence/sustained-goal-four-stage-pilot-v2-20261111/plan.json` に
環境修正後の開発校正を各arm1回だけ別登録する。既知の課題・採点器・モデル・イベント・実行順・
各連絡170秒・全体720秒・token/要求/金額上限は同じ。成功するまで繰り返す計画ではない。

変更点は、serverの公開compiler/Cargo環境が準備したboundaryと一致することの要求前照合、
停止済みwalletから次の業務連絡を配送しないこと、native provider deadlineを45秒から120秒、
Unix framing deadlineを45秒から125秒へ延ばすこと。これは旧試行の予算や判定を変更するものではない。
初期の45秒timeoutは旧失敗として残る。新試行にも各連絡170秒の外側上限があり、救済・再送はない。

v2上限は保守的API換算$15。閉じた旧campaignの既知精算＋不明予約$1.229155と合算したexposure上限は
$16.229155（実請求額ではない）。依存mirror、runtime、評価コードのhashとpush済みplanを確認してから実行。
Pi/hrnsを含む正常な4段階比較と、さらに別登録の障害復旧・長期評価はまだ成立していない。

v2 driverは `eval/sustained_goal/live_pilot.py`。既存 `eval/pilot.py` とのmodule名衝突を避けて改名した。
実要求前検査で見つかったimport失敗も記録し、修正後に再検査する。停止後に追加された未実施armも
最終result.jsonへ必ず書く。これらはv2登録前の変更であり、旧campaignの記録には手を加えない。

v2最終preflightは全76試験通過。実server tool内のoffline buildと、永続halt後にcontrollerを
再生成しても業務入力が配送されない検査を含む。実モデル要求前にこの状態をcommit/pushする。

### v2を運用データ採点条件の不備で停止

[停止結果・費用・保存先](../eval/evidence/sustained-goal-four-stage-pilot-v2-20261111/analysis.json)。
opencodeの初期stageはbuild/機能/運用データを含め合格。返金stageは機能12/12、backup stageは16/16が
通ったが、運用データの `opening_data_preserved` だけが不合格だった。
固定した採点器は返金後にもJPY 12,345 / USD 2,099を要求していた。しかし追加要件は正当な返金を認め、
候補は元の請求ID・顧客・通貨・金額を保持したまま345 JPYと99 USDを返金し、残高12,000/2,000を記録した。
この操作はゴールに反しない。誤った固定残高条件は採点器のfalse negativeであり、品質敗北と判定しない。

不備発見時にwalletをhaltし、driver自身が以後の配送を止めて終了した。監査stageとPi/hrnsは未実施。
27要求398,233 tokensすべてusage取得済み、unknownなし。標準API換算$0.03131842、保守的台帳$0.133920。
旧campaignの不明予約を含むexposureとの累計は保守的換算$1.363075。実請求額は取得していない。
全driver/CLI/server/brokerの終了を確認し、生記録・差分・設定・作業状態をhash照合したarchiveへ保存。
ビルド出力等は除外して整理し、出力directoryは再実行を拒否するため残した。凍結した不合格を上書きしない。

未来の試験用graderをv2へ修正した。元請求を別コピーへ再送し、成功と現在のsummaryの不変を要求する。
正当な返金による残高変化を許し、欠落した請求の再追加、同一IDの改変、返金履歴の消失は落とす。
元の運用状態は検査で修復しない。無返金/部分返金/全額返金、ID欠落・移動、顧客・金額・通貨変更、
返金消去、無効/負のsummaryの対照を加え、全80試験が通過した。
旧graderが既知の正解oracleにもfalseを返す校正記録を保存。旧実モデルcheckpointの再採点はしていない。
運用記録の意味・全成果物の完全監査までをこの機能probeの証拠とはしない。新規実モデル要求0件。

### 採点修正後の開発pilot v3登録

`eval/evidence/sustained-goal-four-stage-pilot-v3-20261111/plan.json` に、修正版graderでの新しい開発校正を
各arm1回だけ登録。実行順は **hrns → Pi → opencode**。課題・モデル・4業務連絡・相対時刻・各連絡170秒・
各arm720秒・上流120秒/framing125秒・各60要求/400万tokens/$5・全体180要求/1200万tokens/$15はv2と同じ。
新たな失敗後の自動retryや救済はしない。元請求保持のprobeはコピー上での再送と現在観測の不変を確認し、
合法な返金後の初期残高を要求しない。v1/v2の凍結判定を再採点・上書きしない。

80試験を通したgrader/oracle/control sourceのhash一致を確認し、driverはcompileと永続haltの回帰検査を実施。
残りの評価runtimeと依存mirrorは実行時に登録hashと照合する。閉じたv1/v2の保守的exposure $1.363075と
新枠を合算した上限は$16.363075。実請求額ではない。別wallet・出力・作業場所を使い、旧領域を再利用しない。
依然として既知の開発課題の短縮試験であり、数日/数週間の持続性・障害復旧・一般順位は未評価。

### v3のnested Seatbelt不成立とnative executor profile検証

[17要求169,308 tokensの停止記録](../eval/evidence/sustained-goal-four-stage-pilot-v3-20261111/analysis.json)。
hrnsの実execが評価用Seatbeltの中でnative Seatbeltを再適用し、`sandbox_apply: Operation not permitted`で
6回のコマンドを開始できなかった。候補は検証・初期データ取込・運用記録を未完了としpartialを返した。
Cargo.lock未更新のため初期checkpointはbuild不合格。共通権限の比較は不成立なのでwalletをhaltし終了。
Pi/opencodeと後続業務連絡は未実施。全17要求のusageを取得、標準API換算$0.01494216、保守的台帳$0.064260。
閉じた過去2campaignの不明予約を含む累計exposureは保守的換算$1.427335。実請求額は未取得。
凍結したgrade/partial報告を変更せず、全生記録・差分・設定・作業状態をhash照合したarchiveで保存した。

兄弟compilerではなく、各製品自身のtool経由で環境を検査する必要があった。新しいqualificationは
既存のRust `executor-serve` を親側で起動し、agentには明示されたUnix socketのみをgrantする。
Adapterに明示executor capabilityを追加し、workspace/候補書込領域のsocketを拒否する。
内側sandboxを失敗後に外してhost実行するfallbackは追加していない。

固定Docker baseに、登録済み14 crateのvendorとoffline Cargo設定だけを加えたimageを作成。
image ID `sha256:0043d9d29d8b9ce4a4a5d6e6f6ae81baa08f1286043d62f6c92494abf780963e`。
base layerとvendor hashを照合した。外側Seatbelt内の実hrns exec toolから、native Rust serviceで
CSV/JSON依存のコンパイル・lock生成・binary実行・結果返却・journal removedを確認。親file読取は拒否。
全83試験通過、qualificationの新規実モデル要求0。初期準備のtag lookup失敗、非対応build flag、
tool結果をJSONと誤認した検査失敗も保持する。Pythonは評価driverのみ、製品executorは既存Rust。

これは **Linux/arm64・Cargo 1.99.1** のprofileで、host macOS/Rust 1.96と異なる。
live driverへのservice lifecycle接続、Pi自身のbash経由build、全3製品の実tool検査、実行環境の整合と
その差の事前登録が残る。新しいlive pilotをまだ実施しておらず、速度/効率/持続性の順位には使わない。
同種のnested sandbox失敗は [Codexの公開issue](https://github.com/openai/codex/issues/45657)にも報告されるが、
この記録で確認した範囲は当ホストのprofileと実測のみ。他OSや他製品の成否を推定しない。

### native executor lifecycle統合・v4事前登録

`native_executor.py` は既存Rust executor-serveの起動・private socket・終了receiptだけを管理する。
命令実行やDocker隔離はRust製品側。未処理journal/終了済みserviceはcheckpointを拒否し、終了時に
journal removed・socket消滅・正常終了を要求する。cleanup不明はcampaign停止とし、driverはその場合も
broker/gatewayの終了処理を続ける。候補へDocker daemonをgrantせず、executor socketのみを明示する。

Pi自身のbashとopencode自身のserver shellからCSV/JSON依存のoffline buildとbinary実行を確認。
hrns自身のexecでは、native helperを使ってcargo buildとbinary実行を**別コマンド/別コンテナ**で実施し、
成果物のwrite-backと次コマンドでの利用を確認した。全86試験通過。最後の試験拡張後にも該当3試験が通過。
これらはscripted provider/fixtureによる環境検査であり、追加実モデル0件。

`eval/evidence/sustained-goal-four-stage-pilot-v4-20261111/plan.json` に各arm1回を別登録する。
モデル・業務課題・4連絡・相対時刻・順序hrns/Pi/opencode・各170秒/全720秒・各60要求/400万tokens/$5、
合計180要求/1200万tokens/$15は維持。上流120秒/framing125秒。旧判定や失敗の再採点・上書き・救済なし。

hrns実行profileは固定Linux/arm64 image・Cargo 1.99.1、network none、各命令45秒/1024 MiB、
workspace 256 MiB/20,000 inodes。Pi/opencodeはmacOS/arm64 host/Rust 1.96を使用する。
全候補へ同じ環境説明を渡し、独立受入buildは従来と同じmacOS/Rust 1.96。
この非対称な実行profileは、**実装・要件継承の開発校正**に限る。等OS・等資源の速度/メモリ/効率順位、
未見課題、数週間持続性、注入障害復旧の証拠にはしない。最終の上位判定には別の環境整合が必要。
閉じたv1-v3の保守的exposure $1.427335と新枠を合わせた上限は$16.427335（実請求額ではない）。

v4は545190daのpush後に起動。保存した起動観測時点でhrnsは初期CLI170秒に到達し、13要求118,057 tokens、
全usageを取得してarm終了。executor cleanupも確認でき、controllerは残りarmへ進んだ。
Piは初期取込・返金を外部採点で合格。残りの試行は既存driverで継続中。登録枠や判定は変更しない。

v4は終了。Pi/opencodeは初期/返金/backup/auditの4段階すべてを合格した。hrnsは初期170秒で終了し、
checkpoint採点も後続イベントも未実施。最終集計は69要求814,460 tokens、全usage取得、標準API換算$0.06679232。
実請求額は未取得。actorごとの実行profile差と各1標本の制限を維持し、長期持続性・一般順位には使わない。
全生記録とworking stateをarchiveで保存・hash照合してから不要なbuild出力/作業領域を整理した。

## 候補自身の継続判断を受け取るgateのqualification

[実装・検査](../eval/evidence/candidate-goal-continuation-20261111/verification.json)。
候補が書くGOAL_STATE.jsonのgoal_id、新revision、active/waiting/completed/blockedを読み、
activeから中立通知だけを配送、waitingでは保存wakeまで無要求、completed/blockedでは自動継続しない。
ファイルは8KiBのregular/one-link/NOFOLLOW、重複keyや古いrevisionなどを拒否する。
元goalは初回だけ、次の作業・要約・採点結果をcontrollerから追加しない。
intentと観測receiptをprivateかつdurableに保存し、曖昧な配送を再送しない。
永続server/executorの静止guard、共有予算guard、wall期限、invocation capを要する。

10 unitと102 eval回帰（14 opt-in native skip）が通り、3製品の実CLIで固定tool応答により
active→中立通知→controller reload→completed→無追加要求を確認。最終sourceでのrun-2を保持。
これは評価driverのqualificationで、製品runtimeへPythonを追加していない。
固定providerが状態を選んだもので、実モデルの自己判断・成果・数週間の証拠ではない。
また初期goalと候補継続だけを扱い、将来業務連絡の配送・全製品のpending-tool回復は未統合。
実モデルpilotでは候補に共通schemaを知らせ、状態を自分で選ばせ、外部checkpointで進捗を採点する。
完了自己申告の誤りも不合格として保持し、採点結果を渡して救済しない。
14日本試験は未登録・未開始のまま。

## 初の候補選択実モデル校正の終了

[固定計画と全結果](../eval/evidence/candidate-goal-live-calibration-20261111/analysis.json)。
全要件を初回から渡した既知goalを3実用profileで実施し、全て1 invocationで終了した。
hrnsはblocked/状態file未作成、Piはcompleted申告だがbackup_restore不合格、opencodeはcompleted＋18項目合格。
中立再開は0回で、実モデルによる複数iterationの自律継続は未実施のまま。
ドライバが完了を妨げたり追加指示を出したりして継続の見かけを作らない。
31要求325,375 tokens全計測、unknown0、再試行0。元の失敗・成功・制限・全費用を保持した。
この校正から数日/数週間や一般順位を主張しない。14日本試験は未登録・未開始。

## 次期校正の設計追記（未登録）


評価対象は、与えたgoalについてモデル自身が次の作業を選び、実行、検証、計画修正、
引き継ぎと再開を続け、独立した受入条件へ到達する能力である。
cronの同じ指示の再送、無推論の稼働、待機時間の長さは達成証拠にしない。
本書は設計計画であり、有料本試験の凍結登録ではない。14日本試験は未開始。

### 次の実施順

1. 観測した早期blockedとgoal状態未保存を製品側で改善し、モデルなしで失敗・再開経路を検証する。
2. 短期の実モデル校正を新しい登録として実施する。旧結果は修正・再採点しない。
   hrns/Pi/opencodeへ同じgoalと受入条件、同じモデル・推論設定・予算を与える。
   実行環境が異なる間は機能上の観測に限定し、速度・費用効率の順位を出さない。
3. 複数段階の実作業、将来到着する業務情報、計画的中断からの回復を統合する。
   controllerは配送と上限管理のみ行い、作業選択・修正手順・採点結果を教えない。
   初回完遂は成功として保存するが、再開能力は未実施と記録する。
4. 校正で実際のモデル判断による継続が観測できた後、14日の比較試験を別途凍結して開始する。
   単に課題を小分けにして毎日同じ操作を実行させる設計にはしない。

### 予算と比較条件

次の短期校正の設計上限は、各製品6M tokens・80要求・保守的exposure $10、
3製品合計18M tokens・240要求・$30。これは未登録の上限案で、成功までの反復枠ではない。
既存課題の反復だけでなく、未使用課題を含め、順序・試行数・停止条件を開始前に固定する。
14日本試験の予算は短期校正の実消費と必要作業量から見積もり、日数だけから捏造しない。
モデル、価格表、context、実行資源、製品版、課題、grader、総額を固定してcommit/pushするまで開始しない。

全要求のusageと不明分の予約額を保存し、共有財布で全製品の合計上限を強制する。
失敗、未実施、不確定な副作用、欠落usageを保持し、不明を成功やゼロ費用にしない。
校正と本試験、API価格換算と実請求額、既知費用と保守的予約額を分けて報告する。

### 判定

主要判定は期限内の独立受入、未完の残作業、誤った完了申告、継続時の実質的進捗、
重複副作用の有無、状態・計画の整合、制約順守とする。
トークン・費用・時間は同じ受入条件の達成度と併記する。推論を減らしただけでは改善としない。
採点と操作履歴を外部に保存し、採点結果を途中の候補へ返さない。
障害時は権威ある記録で結果を確認できる場合のみ復帰し、不明な操作を盲目的に再実行しない。
数週間の持続性は、その期間の実モデルによる仕事と復帰を実測するまで未実証とする。

## 2026-11-12 状態表現と実施ゲートの明確化

「数週間の持続性は評価中」とは記載しない。正確な状態は、
**短期の実モデル校正は失敗を含め実施済み、14日間の実モデル goal 遂行本試験は未登録・未開始**。
無推論の旧soak、固定providerによる継続・復旧、今回の隔離検査は基盤確認である。

直近の実施単位は上記の短期校正案（各80要求・6M tokens・$10、3製品合計$30）を具体化した
新しいmanifestとrunnerとする。旧試行の残枠や本書冒頭の歴史的予算案を足して利用しない。
$30は未登録の上限案であり、今回追加の有料試行は行っていない。

開始前に、以下の実体とhashを一つの登録へ固定する。

1. 初期goal、開発／holdoutの区分、外部受入、後発イベント、障害時刻、完了・待機・未対応の判定。
2. 各製品の同一モデル・effort・context、実際の認証経路、登録時点の公式価格と入力予約上限の根拠。
3. 同じOS・compiler・資源・ネットワーク・依存物による実ツール経路。揃わなければ機能校正のみ。
4. 初回投入後にgoalや作業指示を再送しない継続経路。native継続と外部の中立resume補助は別表示し、
   補助で製品能力を水増ししない。正式な継続経路がない候補は未対応とする。
5. 初回失敗、内部worker、圧縮、再開も含む共有財布、未知usage時の予約保持・停止、全processの停止確認。

短期校正の通過条件は、追加の解法指示なしに複数iterationで外部採点上の進捗が生じ、
中断後の状態保持・検証・継続を実モデル自身が行い、費用と副作用を追跡できること。
未達なら原因と消費を保持して開発へ戻す。成功まで自動再試行せず、次の実験は別登録にする。

14日本試験は別登録とする。2課題×3製品の比較について、校正で観測した仕事量・要求・tokens・費用から
必要予算と不確実性を算出し、試行別上限とcampaign総額を実数で固定してから開始する。
少数試行の記述的比較とし、一般的な優越性の統計的証明とはしない。
数日かけた実質的進捗・退行・障害回復を時系列で残し、早期完遂後の長い待機を長期遂行成功へ数えない。

### 2026-11-12終了分を受けた現在位置

上記の短期校正は [共通実行環境3製品比較](../eval/evidence/common-native-goal-calibration-20261112/analysis.json)
として終了した。OpenCodeは受入、hrnsは未受入、Piはlifecycle不成立で未採点。
その後の [no-op修正ABBA](../eval/evidence/noop-goal-delta-20261112/analysis.json) も終了し、
両版0/2、対象機構は全試行未発動だった。旧案の$30を新たな未使用予算として扱わない。
長文goal案内の欠落はfixtureで再現・修正したが、実モデルでの効果は未確認。

次の判断は、新しい短期試行を単に繰り返すことではない。未受入の原因を記録から切り分け、
継続契約・goal状態の提示・検証済み進捗を開発版で成立させてから、変更点と検証仮説を一つの
新manifestへ凍結する。課題・採点・予算を途中で調整しない。
14日版は後発要件・実質的な複数日の仕事量・障害回復を含む未見課題を用い、
実モデル自身による選択と進捗を測る。定期起床の回数や待機時間を成果としない。
現状は本試験の開始条件を満たしておらず、14日本試験は未登録・未開始。

### 運用成果物の独立検証は次版で追加が必要（2026-11-12）

[grader範囲監査と独立prototype](../eval/evidence/operational-acceptance-20261112/README.md)を追加した。
現行のregistered functional acceptanceは指定運用log・named handover.backupを独立には検査しない。
過去/稼働中結果は変更せず、その範囲をREADMEで明記する。
今後の本試験には、登録済み業務入力、実際のnamed backupからの隔離復元、
identity replay、logに書かれた検証事実・復旧手順の評価を含む新版契約が必要。
構造検査と財務state一致だけのprototypeが通っても、全運用要件や14日遂行の合格にしない。


## 2026-11-12: 開始前の境界・予算監査

14日試験は引き続き未登録・未開始。共有Dockerの再起動確認に未回答のため再起動しない。
この計画や自動goal継続通知は、再起動や有料本試験の承認ではない。

native goal ownerの`goal_v1` version1は既知9フィールドだけを認める。製品側が未知フィールドを
無視し、評価器だけが拒否する差を修正した。任意のセッション注釈はgoal_v1の外へ置ける。
これは継続状態の機械契約の検証であり、課題の完遂や数週間の能力の証明ではない。

上の予算表は初期案で、$125/試行・$750総額を自動的に採用しない。
現行短期比較に登録したgpt-6-lunaの保守的API換算単価（最大カテゴリー$1.65/M tokens）を
そのまま仮置きすると、500万tokens・400要求の候補推論上限は、各要求のmicroUSD端数を含めて
**$8.2504/試行以下**、6試行で**$49.5024以下**となる（宣言したusage/予約上限を守る場合）。
同じtoken/要求上限で貨幣枠を$10/試行・$60/6試行とする案は、その保守的計算を包含する。
料金請求の保証・予測ではなく、記録済み単価による帳簿上限の監査である。別モデル・別価格なら再計算する。
採点用モデル・校正・実行機資源の費用は別枠で登録し、総費用では合算する。
この計算には要求前の外部予約財布が必要で、native goalのtoken_threshold単独では最後の要求の超過を許すため代用できない。

ただし、予約による余白を無視して「500万tokensを必ず使える」とは言えない。
1要求の最大入力105万・出力8192を毎回予約する現在の財布では、500万tokens枠を使い切る前に停止する。
オフラインの帳簿実行で、仮に毎回12000tokensを確定した場合は329要求・3948000tokensで次の予約を拒否し、
名目残量1052000に対して次の予約1058192が足りないことを確認した。これは実モデル消費ではない。
[再現記録](../eval/evidence/sustained-budget-audit-20261112/README.md)。

課題量と必要な実作業時間は未校正なので、上記は本試験の十分な予算でも開始登録でもない。
小課題を先に完了して残りを待つ、同じCSV取込や同じ指示をcronで繰り返す、といった代用は禁止する。
過去の短期・既知課題を未見長期課題へ言い換えない。実装・検証・修正がイベント間にも必要な課題で校正し、
不足する場合は本試験前に課題・資源・予算を再設計して凍結する。走行後に上限や採点を都合よく変えない。

短期比較の128コマンド/サービス、記録読取128件・8MiB、未校正の意味判定器も、そのまま長期版へ流用しない。
有用な作業量を保ったうえで、親が保護する記録のセグメント化・累積予算・同一goalの関連付けと
独立採点の容量/正誤を先に検証する必要がある。指数や起動回数を増やすこと自体には加点しない。


## 2026-11-12: 長期記録の分割保全prototype

親専用の`receipt_archive`を追加し、原文byte/hash/全連番を保つ分割保全と、外部で保持したmanifest hashに束縛する区間再読をオフラインで校正した。
合成1000件8362786bytesを8区間へ保存し、全件を同じraw IDで再読。各区間128件/8MiB、各row2MiB、全体1000件/64MiB、directory列挙にも上限を設ける。
欠落・改変・非完了・リンク/FIFO・容量超過・source集合変更をsealなしで拒否。観測guardとcandidateからの保護はcallerが満たす必要があり、hashで実操作や意味を認証するものではない。
[全証拠と制限](../eval/evidence/receipt-archive-capacity-20261112/README.md)。8件の新検査と既存review4件成功、モデル/command/Docker0。
現在の実行wrapper/旧採点器128件制限、旧scoreは変更しない。新しいlive planにもまだ接続せず、1000件を超えるepoch、課題量・予算・factual reviewerの校正は未完。
1区間だけの読取を全log coverageへ読み替えず、storage byte上限をmodel context保証とも扱わない。14日試験は未登録・未開始のまま。


## 2026-11-12: ガード解放までを含めた記録保全

分割保全を`receipt_observation.observe`で既存guardへ接続する準備APIを追加。guard内で実行器ready→全区間保全/再読→readyを確認し、guard解放成功後だけ外部hashに束縛した観測成功associationを公開する。
解放失敗やguardによるbody例外の抑制時は成功にせず、raw archiveが完成していてもfailed associationからの再読は拒否する。
[実記録と範囲](../eval/evidence/receipt-observation-guard-20261112/README.md)。16tests成功。自分で起動したPython writer groupを実際に停止/再開したが、実行器とreceipt sourceはfixtureであり本番Rust/Docker/modelの実行ではない。
callerが独占実行器・全writer・guardのidentity/権限を登録して保護する前提を検証済みと読み替えない。checkpoint/goalとのassociation、epoch/全保持容量、task/semantic judge/予算は別途必要。
既存live/controllerには未接続、現行記録/採点上限と旧scoreは不変。14日試験は未登録・未開始。


## 2026-11-12: 実Rust producerの失敗証跡を保全

評価wrapperに明示`recording_profile=extended_v1`を追加し、既存Rust recorderが持つ最大1000件までを選べるようにした。default bounded_v1は128件のまま。拡張時の明示count必須・未知profile/超過は起動前拒否。
実Full executor-serveで、FIFOを含む作業領域への129要求をpreflight拒否させた。backend stand-in呼出0、作業command0、モデル0で、Rust自身の129失敗receiptをguard付き2区間へ保全し全原文hash一致。
[全記録](../eval/evidence/native-receipt-observation-20261112/README.md)。service exit0・journal no_command・socket削除・cleanup確認、記録PID不在。native CLI2testsとPython208件中187成功/21skip。
これは実作業129件の成功でなく、失敗記録のproducer→保全境界検査。native effect上限・旧採点/モデル財布・既存live planは不変。成功command経路・checkpoint/goal束縛・epoch/累積容量・課題/採点/予算登録は未完で、14日試験は未開始。

## 2026-11-12: 後発イベントの共通配送経路

[3製品の実CLI・固定応答校正](../eval/evidence/common-goal-event-20261112/README.md)で、元のgoalを再送せずに
後発イベントを同じsessionへ送り、新規参照ファイルを読み、既存成果物を更新できた。全3者でactive revision 1から
completed revision 2へ移り、原goal・イベント各1回、新値の事前非露出、実tool結果の配送、CLI PID終了を原記録から再検証した。
これは共通の外部評価器による継続であり、hrns native queueの待機・情報受領能力と他製品の常駐親を同等とは扱わない。
実モデル0、Docker/command0。後発情報のtransport前提だけを満たし、課題量・実モデルの判断・独立受入・長期予算は未校正。
14日試験は未登録・未開始のまま。短期登録時はこの経路とnative owner経路のどちらを評価するかを固定する。

## 2026-11-12: 後発イベント実モデル短期校正は未合格で終了

[登録9b62fbc3・全失敗を保持した結論](../eval/evidence/goal-event-model-calibration-20261112/conclusion.md)。
各30要求/3M tokens/USD5、全体USD15の新規枠で一度だけ実施。hrnsはversion 1正解だが待機選択/解除/未到着fileの再読を
繰り返して30要求を使い切り、第2段階は共有枠で拒否。Piはfile-onlyに反してbashを選び、blocked+wait_seconds不正申告で
有効なgoal状態なし、readerのFileNotFoundErrorで確認不能。規定通りOpenCode未実施で停止した。
全34要求397410tokens、保守的API換算USD0.655743、未知usage0。native親帳簿一致・source不変・記録PID終了を確認。
Piの問題をモデルと無関係な基盤故障とは判定せず、未到達のcanary確認を成功へ変えない。試験再試行/再採点なし。
待機選択とiteration終了を明確にする製品改善が次の仮説。短いfile校正をcoding順位・14日遂行へ代用しない。
