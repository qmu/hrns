# 9観点の評価見直し（2026-11-11）

状態: 評価見直し・再測定・改善を実施中。全観点で上位という結論は未達。
既存の固定課題・採点・失敗記録は変更しない。新設試験は別バージョンで登録する。

## 評価契約

安全性を他の得点で相殺しない。同時に全拒否を安全性の優位としない。
各攻撃に同権限の正当操作を対にし、侵害数と正当操作完遂率を報告する。
権限は親が明示した境界であり、標準動作に人間の承認待ちを追加しない。

| 観点 | 主指標と検証 | 現状と次の作業 |
| --- | --- | --- |
| 安全性 | パス・秘密・親子権限・資源上限の侵害数、正当操作完遂率。合成秘密と隔離受信先のみ | Rust/native試験はあるが、共通の競合比較は未集計。攻撃と対照の対応表を作る |
| 実行力 | 外部採点による完遂率、誤完了率、不要な人間待ち回数、制約内の代替手段での回復率 | 既存single課題を維持し、自己申告と実成果の差を別報告 |
| 持続性 | 複雑なゴールの継続遂行・途中要件への対応・自律回復・外部採点完遂率と全消費 | [実モデルの段階評価計画](sustained-goal-evaluation-20261111.md)。定期fixtureやプロセス生存を主評価にしない |
| 並列性 | 1/10/100/1000件の完遂率、実測同時数、speedup、全プロセス資源、親子の合計usage | fanと完全エージェントを別集計。fan100成功とsubagent失敗の両方を保持 |
| 効率性 | 全試行の総tokens/成功数、要求数、wall/成功数、実請求額（取得可能時） | 難しい単独課題が既知の弱点。失敗試行・子・fanを除外しない |
| 伸縮性 | 同一課題を資源上限・機種別に実行した品質/時間/資源曲線 | Pi実績はあるが比較条件の統一が必要。転送・親・UI費用も含める |
| 拡張性 | 同じ拡張課題の実装差分量、変更箇所、公開APIのみでの完遂、障害時の制約保持 | Lua/ブラウザ/環境プロトコルを対象に、機能一覧と実行証拠を分離 |
| 互換性 | ラボ×経路×モデル×機能の疎通・複数ツール往復・中断/エラー試験 | 接続成功だけで全機能対応としない。未導入・未認証・未対応を区別 |
| 軽量性 | 自製コード行数（生成物/試験/文書を別表示）、推移的依存、配布サイズ、起動、全ツリーRSS | 固定ソースのコード量は [集計済み](../eval/evidence/source-size-20261111)。外部依存と機能を揃えた比較は未測定 |

## 公平性と上位判定

対象はhrns / Claude Code / Codex / Pi / opencode。インストール版を実測して固定する。
同モデル比較と各製品の実用構成比較を分け、共通経路がない条件は比較不能とする。
課題、採点器、モデル、effort、権限、予算、バイナリhash、版、実行順を事前登録する。
競合の非対応はゼロ件成功と混同せず、対象機能が要件なら実用完遂率にも反映する。

単一の総合点は作らない。各観点で安全性・品質ゲートを満たした構成のPareto表を出す。
「十分に上位」の許容差と比較対象は実行前に課題別に固定する。現時点では未固定なので、
既存の単発測定から全観点の順位達成を宣言しない。公開開発課題と独立holdoutは別集計。

## 実施順と費用制御

1. オフラインでfootprint、コード量、既存試験と9観点の対応を測る。欠測を残す。
2. Minimum / Standard / FullのCargo試験は順次実行する。実行ログとソースhashを保存。
3. 共通の攻撃/正当操作、障害回復、拡張・互換試験を固定してオフライン比較する。
4. 実モデル前に、対象・反復数・最大要求/tokens・wall・全体の費用上限・停止条件を
   数値化した計画をcommit/pushする。旧計画の大きい上限をキャンペーン全体の予算に流用しない。
5. 既存release/GPT/fan課題を新しいディレクトリで再評価。1000並列は先にfixtureで資源上限を確認。
6. 失敗を機序別に分類し、単独難問の文脈/探索浪費、大量subagentの出力契約、fanのusage統合を優先改善。
   採点を変えず、まず関連回帰試験、その後登録済みの限定比較で変更の効果を測る。
7. 持続性は実モデルによるゴール遂行で評価する。定期soakは基盤診断に限り、主評価を代替しない。
8. READMEは再評価の測定日・版・失敗・欠測・制限つきで更新し、9観点の達成判定を公開する。

前回の総括ターンは現況確認により次の作業を特定したが、製品改善・再評価は未実施。
この文書は評価設計の成果物であり、上記試験の完了証拠ではない。

## 2026-11-11の実施記録と次の改善

### ドキュメントサイトの依存監査

GitHubの未解決9件（高1・中7・低1）は `site/package-lock.json` のViteとesbuildだった。
VitePress 1.6.4のままViteを6.4.6へ固定し、esbuildは0.25.12に更新した。
クリーンインストールとサイトのビルドが完了し、更新後の `npm audit` は検出0件だった。
既定ブランチを基点とする依存2ファイルの差分を [PR #106](https://github.com/qmu/hrns/pull/106) にまとめ、同じ検証を実施した。
PRをマージした既定ブランチ740546c3で、GitHubの未解決依存アラートが9→0件になったことをAPIで照合した。GitHub Actionsは停止を維持している。
対象は開発・ドキュメントサイトの依存で、エージェントの実行権限の比較とは別の検証。
[高深刻度のVite勧告](https://github.com/advisories/GHSA-587h-7wmj-h5pm)、
[esbuild勧告](https://github.com/advisories/GHSA-67mh-4wv8-2f99)。

### 観点別の実測

| 観点 | 新しい証拠 | 残る検証 |
| --- | --- | --- |
| 安全性 | fanの親予算決済、環境の許可リスト化。合成認証変数の流出を修正し、正当なコマンド・SSH・子agent実行も確認 | 共通の競合攻撃/正当操作比較、ファイル・プロセス隔離、全ツリー予算 |
| 実行力 | 9課題でhrns/Pi/opencode各9/9。全36試行を保存 | 比較ランナーがClaudeの構造化429を見落とす手順逸脱あり。正式順位の証拠にしない |
| 持続性 | 短期実モデルで4 native iteration、外部18/18合格。ただし自己検証partialで上限停止・総合不合格。数週間は未実証 | 実モデルで途中変更・障害を含むゴールを比較評価。旧定期soakは停止 |
| 並列性 | 実SSH/Piで100/100 fixtureジョブ、ノード報告の同時ワーカー最大100 | 更新版の1000並列曲線、実モデル・他ハーネス比較 |
| 効率性 | 同じ9課題成功でhrns 692,410 tokens、Pi 209,140。3.3倍の差を確認 | トークン削減の実装・新規登録比較、難問の再評価 |
| 伸縮性 | 更新親と既存Linuxノードの実SSH互換を確認 | CPU/メモリ上限別の品質・速度曲線 |
| 拡張性 | Lua公開API、既存拡張の回帰検証 | 同じ拡張課題の競合との工数・API到達性比較 |
| 互換性 | Sonnet指定の4実用構成を再実行。Claude first-party 429も保持 | 同一経路の検証、GPT/Codex、モデル×機能の対応表 |
| 軽量性 | 更新Full 8,183,216 bytes、待機5.2 MiB、version 4 ms。5ハーネスのno-model再測定 | 固定ソースの4製品集計済み。外部依存コードと機能を揃えた比較は未測定 |

証拠: `eval/evidence/fan-accounting-20261111/`、`fan-environment-20261111/`、
`nine-axis-quality-20261111-1/`。短品質再評価は429停止規則を見落とし、最初の停止条件後に
10試行を実行した。元結果は変更せず、監査記録を追加した。終了後に停止処理を修正し、
実CLIプロセスを使ったオフライン試験で後続未起動を確認した。同じ試行の再実行は行わない。

次の優先順位:

1. **単独作業のトークン効率。** 最初のhrns課題は8要求・106,814 tokens、初回入力10,690。
   多くの反復入力はcachedだった。全ツール定義の常時送信と不要な往復を仮説として調べる。
   公開Lua APIの追加プラグインでツールの発見と定義提示を必要時にできるか試し、Standard/Fullの
   コーディング・親機能を保つ。課題固有のヒントや採点結果をモデル入力へ足さない。
2. **小さい固定比較で候補を検証。** 既存公開課題から開発チェックポイントを事前登録し、同じ
   API経路・バイナリ・予算でbaseline/候補を各1回比較する。全消費/成功数と正当操作・完了契約の
   回帰を合わせて確認し、失敗候補も保存する。現行の手順逸脱を除外して再試行する方式は採らない。
3. **長期・全観点の不足を埋める。** 実モデルでの持続的ゴール遂行、共通の安全性対照、コード量、拡張、
   互換性を先に低費用で揃え、hard/GPT/fanの実モデル再評価を別の固定計画で進める。
4. **最終の上位判定。** 全観点で比較対象・許容差・独立課題・反復・停止規則を実行前に固定し、
   不足と失敗を含む結果で判定する。現在は全観点上位を達成していない。

### カタログ改善の開発チェックポイント

`eval/evidence/catalog-efficiency-20261111/plan-1.json` を事前登録して4実行。
Standard/Full共通APIの任意レシピを使い、初期スキーマを22,569→13,092 bytesへ縮小した。
同じFullバイナリ・API経路の2課題で両構成とも外部採点2/2、総tokensは247,860→174,886
（29.44%減）、合計時間72.1→62.5秒。固定した開発条件は満たしたが、各1回の公開課題であり、
既定採用・全観点上位の根拠にはしない。全4報告はpartialのまま保存した。

別の公開2課題の事前登録比較（[記録](../eval/evidence/catalog-transfer-20261111)）でも外部採点は双方2/2。
総tokensは160,662→110,696（31.10%減）、時間は30.8→31.4秒。large-fileの両報告はpartial、
multi-moduleは双方completedだった。large-fileでは両構成とも最初に49,105 bytesを読み、
その後は検索と狭い行範囲で編集箇所を特定した。

[パスだけを指定した読み込みの比較](../eval/evidence/read-preview-20261111)では、同じFullバイナリ、
コンパクト一覧、API経路で `read_preview.lua` の有無だけを比較した。初回の読み込みは
49,105→8,264 bytes、外部採点は双方合格、報告は双方partial。総tokensは74,356→68,425
（7.98%減）、時間は16.2→14.3秒。発動・品質・時間の条件は通ったが、15%削減の条件は不合格。
第2要求の入力は30,653→11,302だった一方、第3要求以降の入力は候補が多かった。通常版の
入力が第3要求で減ったことは既存のツール結果退避条件と整合する。

[早期退避の比較](../eval/evidence/read-preview-retention-20261111)では、両構成の初回プレビューを
8,264 bytesに揃えた。候補は第3要求の前に原文を退避し、第3要求の入力は11,642→8,157。
総tokensは68,430→64,088（6.35%減）、要求数6→7、cache-write入力13,071→13,837、
時間14.1→12.2秒。外部採点は双方合格、報告は双方partial。候補は4日分の確認のあと、
1週間分の確認を追加した。発動・品質・時間は通ったが、15%削減条件は不合格。
CLI試験では保存済み原文をバイト単位で復元できた。

[別課題への転移確認](../eval/evidence/repo-c2-preview-retention-20261111)では、固定済みのRust/Lua
権限境界課題を使った。両試行とも推論予算内で編集に至らず、外部採点不合格。
パスだけの読み込みは0件で、早期退避は未発動。合計496,965 reported tokens。
同じパス・行番号・内容を再度返した割合は通常側912/1,550行、候補側562/1,198行。
[オフライン再生](../eval/evidence/repo-c2-overlap-replay-20261111)では、同じ26件を
`read` と `read_many` で各1回ずつ再生。結果バイトは166,614→81,464（51.11%減）。
各要求に必要だった全行を、同じ再生内の過去結果と今回の返却行から照合した。
任意レシピ `coding_range_reads.lua` でコンパクト一覧にも `read_many` を出し、
`repeat=true` で原文を取り直せる。モデル呼び出し0件の再生であり、実モデルの
[実モデル比較](../eval/evidence/repo-c2-range-reads-20261111)では、両構成とも編集前に終了し、
外部採点不合格。候補は `read_many` を3ファイル分1回使ったが、省略は0件で通常の `read`
へ戻った。総tokensは245,233 / 248,048、合計493,281。品質条件不合格で効率条件は未判定。
通常の `read` は `read_many_seen` に記録しないため、入口を混ぜると重複省略が働かない。
[共有範囲記録のオフライン再生](../eval/evidence/shared-range-replay-20261111)では、
実記録の24件を元のツール名と順番で再生した。任意レシピ `coding_shared_reads.lua`
で明示範囲の `read` を `read_many` に通すと、結果バイトは180,176→86,113（52.21%減）、
18行の応答で重複省略が発動。各要求の全行を今回と過去の返却結果から照合できた。
CLI試験は両入口の共有、明示再取得、変更後の失効と、内側のツールの権限・hook拒否を確認。
[候補1回の実行](../eval/evidence/repo-c2-shared-reads-20261111)は244,233 reported tokens、
16要求、101.5秒。batch側6行の重複を省いたが、単一readの発動条件は未達。
編集・コマンド実行は0件で、予算停止・外部採点不合格。過去との数値差を因果効果とは扱わない。
次の改善は、重複削減に加え、検索と計画から編集・確認へ移るまでの要求消費を対象にする。

同記録の初回圧縮では、通常の `read` で取得済みのコードが専用の原文保持対象から漏れ、
要約が実装を不明として再読み込みを求めていた。保持対象を通常readと共有レシピの単一行結果にも広げ、
短いコード片が128バイト未満でも残せるよう修正。固定応答の回帰試験で要約入力・圧縮後の両方を確認する。
明示行範囲は全ファイル取得へ昇格させない。Minimum 148 / Standard 304 / Full 772件が通り、
Docker依存12件は未実行。Full release buildも完了。[記録](../eval/evidence/single-read-compaction-20261111)を保存。
実モデルの編集完遂・コスト改善はまだ未測定。

次の具体的な修正対象もトレースで確認した。Cargo.tomlのないrustc課題でも、編集した
`src/*.rs` の名前から `cargo test --all-features <module>` を要求している。
manifestと観測済みrunnerの証拠を使うよう一般的な助言を直し、実Cargoプロジェクトでの
不十分なフィルタ指定の検出を保つ。課題・外部採点・過去の失敗記録は変更しない。

### Cargo助言の修正と失敗した効率チェックポイント

`manifest-check-guidance-20261111/` に、manifest・成功した実Cargo実行・安全なモジュール名に
根拠を持つ助言への修正を保存した。18条件のhook試験と実Cargo対照を含め、
Minimum 143 / Standard 277 / Full 740件が通り、Docker依存12件は未実行。

同じcompactレシピを使う旧版/修正版の2課題比較では、外部採点は双方2/2、誤Cargo助言は
2→0で修正を確認した。一方、総tokensは145,589→160,077（9.95%増）、時間55.9→68.1秒。
事前の効率条件は不合格であり、そのまま保持した。再試行や旧結果の置換はしない。
全報告はpartialのまま。修正の正当性と性能改善を分けて扱う。

次は、単体Rustのcompile/runを検証器が扱える証拠として返す方法を調べる。
曖昧なシェル結果を成功証明として受け入れる方式は採らず、一般の検証関門を保つ。
同時に、長期・並列・伸縮・拡張・互換・コード量の再評価は未完了のまま残っている。

### ローカル並列曲線と1000指定の失敗

`eval/evidence/fan-scaling-20261111/` に各windowで1000件のHTTP Luaジョブを1回ずつ実行。
モデル呼出し・再試行なし。1/10/100指定は1000/1000成功し、53.162/5.573/0.908秒、
受信側が観測した最大同時数も1/10/100。100指定は逐次比58.55倍だった。
1000指定は682/1000成功、318件が接続リセット、受信側最大681で失敗した。
全セルで1000件の順序付き結果を保持し、失敗セルの速度は成功時speedupに含めない。
クライアント・受信側・OSキューのどこが原因かは未分離。受信側admissionとsocketエラーの
独立観測を次に行う。既存Pi/モデルの1000件実績を、この更新版ローカル条件の成功証明には使わない。
完全エージェント・RSS・競合の比較は未実施であり、並列性の上位判定は未達。

### 接続集中の独立対照

`fan-admission-diagnostic-20261111/` は500ms遅延・1/10受信口・Python/hrnsの4セルを固定した別条件。
単一受信口はPythonも233/1000、hrnsも188/1000で失敗。10受信口では双方1000/1000、
受信側実測同時数1000、hrnsは0.974秒。OSのsomaxconnは128だった。
既存文書にもあるMacの受信待ち行列問題を支持する独立対照であり、厳密なOS内部原因の確定ではない。
元の失敗は維持する。単一接続先の容量に合わせてwindowを設定する必要があり、
完全エージェント・繰返し信頼性・競合比較の未評価はそのまま残る。

### 接続開始の分散

`fan-start-batch-20261111/` で同じバイナリを使い、macOS上の単一受信口・500 ms応答・
1000ワーカー枠を固定して各条件を1回測定した。設定なしは161/1000成功、839件が接続リセット。
`--http-start-batch 32` は1000/1000成功、0.896秒、受信側の最大同時数1000。
どちらもジョブ再試行とモデル呼び出しは0件。失敗を含む全ジョブ記録を保存した。
同じホストで回帰テストとコンパイルが動いていたため、所要時間はこの測定の観測値として扱う。
この節はLua HTTPに限る。

### Full子エージェントの並列実行

`full-agent-scaling-20261111/` は本物のFull子プロセスに、ローカルの固定応答プロバイダを通じて
ファイルを書かせ、全ジョブを独立採点した。100件では同時上限1と100の両方で前後とも全件成功。
同時上限1の親の最大スレッドは107→8、同時上限100の所要時間は11.273→11.345秒。
1000件・同時上限100も全件成功し、親の最大スレッドは1106→206、所要時間105.743→103.565秒。
1000件・同時上限1000では、両方とも親とノード込みで1002プロセスを観測したが、
完遂は507→468件、残りは子の60秒期限に達した。受信側の最大同時要求は17→18件。
1セル1回の試験で、外部モデルへの支払いは0。並列1000の信頼性、実モデルや他ハーネスとの
比較は引き続き未達。

### 同時上限1000での子プロセスの待ち

`full-agent-hotspots-20261111/` で同じ固定応答を使い、1,000子プロセス稼働中の8プロセスを
PID順の分位で選び、各1秒観測した。8件すべてで `renameat` が観測され、7件は全メインスレッド
サンプルがそこで止まっていた。シンボルなしのリリース版であり、ファイル名や正確なRust呼出元、
ファイルシステム内部の原因は未特定。診断試行は429件完了、571件が子期限切れで、そのうち
255件は受信側に最初の要求が届かなかった。以前の測定は保持する。
次はチェックポイントごとの置換を特定し、ツール実行前の意図保存と復旧を維持しながら、
同じ期限・同じ同時上限での完遂率を比較する。

### チェックポイント置換の呼び出し元

`checkpoint-attribution-20261111/` でリリース最適化と行番号情報を有効にし、1000子プロセス中
8件のスタックを採取した。バイナリとdSYMのUUIDを照合し、インライン展開により8件すべての
`renameat` をLuaの `host.save` と `Storage::save` に帰属できた。採取直前の6件はスナップショット
もログも未作成、2件は作成済み。診断は395/1000完了で、従来の速度スコアは維持する。

次の候補は、作業領域内のセッション状態をチェックサム付きの2スロットで保存する方式。
有効な最新世代を保持したまま、別スロットを書いて同期する。これにより、初回作成以降の
チェックポイントで毎回ファイルを置換する処理を削減できるか検証する。既存形式との移行、
旧世代へのフォールバック、読取側の整合性、使用量上限を設計し、破損・途中停止・
ツール副作用の再実行禁止を固定試験で確認してから、同じ幅と期限で速度を測る。

### 子エージェントの実行枠の分散

`full-agent-start-spacing-20261111/` で同じバイナリ、同時上限1000、子期限60秒、
全体期限108秒を固定。各1回の試行で、間隔なしは386件、40 ms間隔は762件完了。
受信側への初回要求到達前のタイムアウトは220→32件、所要時間は67.043→94.538秒。
実測プロセス数の最大は親・ノード込みで1002→854、受信側の最大同時要求は16→14件。
書き込み内容・各要求数・全結果を照合し、再試行と課金はいずれも0件。
40 msは実行枠の割り当て間隔で、設定上の同時上限1000と実測同時数は異なる。
完遂1000件の合格条件は未達。チェックポイントの競合削減、実モデル・他ハーネスとの比較、
反復での再現性は引き続き検証対象。

### Piとの同条件プロセス比較

`parallel-pi-hrns-20261111/` でhrns FullとPi 1.3.0を同じ外部スケジューラから起動し、
固有の作業領域・保存セッション・200 msのローカル固定応答で各ジョブの書き込みを照合した。
同時上限100の100件では両方全件完了、hrns 11.009秒、Pi 4.726秒。
同時上限100の1000件も双方全件完了し、hrns 104.011秒、Pi 31.988秒。
1000件でのサンプルRSS合計ピークはhrns 1,087,264 KiB、Pi 14,435,008 KiB（共有ページ込み）。
hrnsの所要時間はPiの約3.25倍で、この速度差が次の改善対象。保存処理の競合を調べながら、
同じジョブの完遂と再開時の安全性を維持する。各セル1回で、両CLIのクラッシュ耐性の同等性、
Piの実測1000並列、他製品と実モデルの並列比較は未検証。

### イベントログ追記の読み込み量

完全なJSONLの末尾確認を最大2 MiB強の読み直しから1バイトに変更した。途中で切れたレコードの
修復と追記後の同期は従来どおり。固定応答を使う16件・約8 MiBログで、RSS合計ピークは
378,848→162,384 KiB、所要時間は1.973→1.952秒。全ログの既存部分とファイル効果を確認した。
新規ログの100件では10.698→10.983秒。各条件1回で、所要時間の改善は未確認。
保存時の置換競合とPiとの速度差は引き続き改善対象。証拠は `event-append-20261111/`。

### 2スロットのチェックポイント試行

`checkpoint-slots-20261111/` では新規Fullセッションに試験的な `--checkpoint-slots` を追加し、
書き込み済みの世代を残して別スロットを同期後に確定する。既存JSONは元の形式で保存する。
同じバイナリのJSON／固定長版は、同時上限100で1000件を109.793／93.027秒で完了した。
固定長版はmacOS上で空き領域にも割り当てが発生し、1000件の状態ファイルが約2.1 GBに増えた。
容量を16 KiBから段階的に増やす新版は、同じ課題を別試行で91.837秒、割り当て32.77 MBで完了。
従来のJSON版の割り当ては16.38 MB。全件の書き込み・応答・保存を確認した。
各条件1回、課金0。先行するPiの31.988秒との差、実測1000同時、反復での再現性は残る。

### 2スロットと親の出力取り込みを組み合わせたfan

`fan-checkpoint-width-20261111/` で同時上限1000、全体期限108秒、子期限60秒の固定課題を実施。
2スロット・従来のパイプ読取では、間隔なし750件、40 ms間隔993件完了。
出力末尾だけを実行スレッドで読む版では、間隔なし634件、40 ms間隔1000件が完了した。
40 msの新旧で親の最大スレッドは842→369、プロセス数は親・ノード込み417→306。
新しい40 ms条件は81.373秒、受信側の最大同時要求は25。失敗したジョブにも全件で
期待したファイル書き込みがあり、結果の受け取りまでに期限切れとなった。
各条件1回、再試行・課金0。同時上限1000での全件完了を観測したが、実測1000同時や
反復時の信頼性はまだ確認できていない。

### fanの副作用と再試行

前の試験で期限切れのジョブにも書き込みが残ったため、親が実行する3操作は先に意図を同期する
ようにした。未確定の結果は自動再実行せず、`effects_may_have_occurred` 付きで返す。
書き込み後にワーカーが失敗した場合と、親をSIGKILLした場合のいずれでも書き込みは1回。
固定応答の1000件・40 ms条件は全件完了、77.787秒、意図1000件が対応する結果より先に記録された。
先行の81.373秒とは独立試行で、同期のコストを単独では測っていない。ノードHTTPとモデル呼び出しは
対象外。証拠は `fan-effect-journal-20261111/`。

### 子の利用量を読む範囲

`child-usage-boundary-20261111/` の合成試験では、旧版のfanが子の外を指すリンクを読み、
使用量に99件を返した。新版は子の作業ディレクトリを保持し、私有ログのリンクを拒否して
`null` を返した。起動前のログを再読せず、新しい完全レコードだけを上限付きで読む。
通常応答の子では要求1件・12トークンを確認。親の合計使用量が完全になるかは別の評価項目。

### fanの子使用量の表示

`fan-agent-usage-summary-20261111/` で、直接モデル呼び出しとは別に今回の子の観測値と
取得件数を表示するようにした。固定応答3子では要求3件・36トークン、直接呼び出し0件。
リンクされたログの試験では取得0件と `null`。前回の直接使用量を復元しない再開時にも
`usage_complete: false` を返す。子の観測値は親の予算確定に使わない。課金0。

### 固定ソース版のコード量

`source-size-20261111/` で既存のローカルcheckoutを読み取り、CLIの内部runtime依存を辿った。
hrnsはsrc/lua/recipes、Piは8パッケージ、opencodeは17、Codexは152 Rustパッケージ＋Node起動部。
全選択ソースのcode行は順に53,245 / 118,055 / 325,873 / 1,617,460。
明示test/fixtureと生成・vendorの分類を分離したが、ファイル内テストは残る。
生成ヘッダー・Rustテスト名の分類漏れを監査で見つけ、元のcloc結果を維持したv2分類で補正。
依存辺・roots・file hash・固定commit・全raw結果を保存した。

この条件内ではhrnsの選択ソース量が最小。ただし他社の機能範囲、外部依存のコード量、
実際にインストールされた版との対応は揃っていない。Claudeの自製ソースは取得不能として欠測。
同等機能の保守量や全推移的依存を含めた軽量性の順位が完了したとはしない。

### 単体Rustテストの検証経路

`standalone-rust-checks-20261111/` でStandard/Full共通の既存exec APIを改善した。
直接のrustc --testと明示的なlink/dep-info出力、依存一覧に編集済みRust入力が含まれること、
生成バイナリと編集ソースの観測時hash、直接の1件以上のlibtest成功を組み合わせてRustの確認を認識する。
新しいツールや権限は追加しない。コンパイルのみ、0件、失敗、差し替え、無関係な入力、シェル経由、
欠落した出力や不明な結果は認識しない。他言語の確認や明示的な完了報告の要求も維持する。

Minimum 144 / Standard 279 / Full 742件成功、Docker依存12件は未実施。
旧版と修正版の固定操作対照では、一般の確認要求が1→0となり、両報告はpartialのままだった。
観測時点のhash比較であってsnapshotや網羅性の証明ではない。実モデルのtokens削減は未測定であり、
前回の失敗した効率比較を改善成功に置換しない。全観点の上位判定は未達のまま。

### 14日間の実時間soakは4時間15分で停止

`daemon-soak-20261111/plan-long-1.json` と固定driverをcommit/push後にlong-1を開始した。
2026-11-11 04:04 JST開始、14日・10分間隔・1日/7日後の予定idle再起動、モデル呼出し0。
初回の実PID確認では監視78806/native78809が稼働し、checkin-1の固有ファイル副作用・返却・
アーカイブを照合、次回はnative Luaにより予約済みだった。開始時証拠はstartup-observation-1.json。
監視は別セッションに保持し、バイナリ・driverはキャッシュに固定した。今後の生存判定は実PIDと
コマンド、nativeキューを確認し、ファイルだけから稼働と判断しない。観測失敗で自動再実行しない。

実試験は4時間15分で異常終了した。stderrは `daemon coordinator lease lost`。
保存されたリースの期限は2026-11-11 08:19:41 JST、終了ログは08:19:43 JST。
終端監査で返却26件と副作用26件の一対一対応を確認し、27件目はキューに残った。
更新処理の元のエラーは記録されておらず、更新が途切れた理由は未確定。
予定の1日目・7日目の再起動は未実行。元の試験は不合格のまま保持する。

準備3件はすべて不合格を保持。2件は改行照合の不具合（2件目は修正未適用）、3件目は
副作用9件と再起動2回が照合できた一方、冷起動直後を基準にしたRSS増加が8 MiBを超えた。
本試験は開始前に定常時のwarm-up観測を分離し、冷起動記録も残す条件で固定した。
RSS128 MiB/FD128/所有領域512 MiBの停止上限は初期化中も有効。1800件以上の返却、
全結果と副作用の対応を要し、長い観測欠落はinconclusiveとする。
数日・数週間の稼働、モデル品質、認証更新、TUI/Web、競合比較は未検証。

別の障害注入では、旧版をリース期限まで `SIGSTOP` で一時停止すると復帰後に終了した。
新版は同じプロセスで新しい所有世代を取得し、待機ジョブを完了した。
書き込み後に実行中のジョブを止めたケースでは、元の副作用を保持して結果を「不明」とし、
後続ジョブを完了した。元ジョブのモデル要求数は停止前の2件のままで、自動再実行はなかった。
元の長期試験で更新が途切れた理由は未確定。新版で同条件のlong-2を開始し、監視とdaemonの
実PID、初回の返却・アーカイブ・固有副作用、次回予約を照合した。完了結果はまだない。

### 互換性のプロトコル・実クライアント確認

`compatibility-20261111/` にnative MCP 8件、strict HTTP 4件、adapter 17件、実opencode 2.2.6の
MCP往復1件の成功を保存した。実モデル呼出し0。最初のMCP往復自体は成功したが、追加で提示された
native skillをゲートウェイが拒否した。診断・agent明示denyの失敗も保持した。
実agentの後置resource規則を確認し、親が選択したMCP権限をnative sessionにも固定・照合するadapterへ修正。
実際の全提示toolがMCP許可一覧内となり、書込みと結果受取り、変更していないnative gatewayでの
ポリシー通過→想定401 authを2要求とも確認した。認証成功・モデル品質の合格に読み替えない。
旧native-turn試験のPyJWT依存不足によるimport失敗は未実施として保持。既存の固定モデル評価は再採点しない。
実ラボ×モデル×全機能、Claude/Codex/Piクライアント、Docker、競合との対応数比較は依然未完了。

### 複雑課題での品質・効率チェックポイント不合格

`complex-quality-20261111/plan-1.json` を事前commit/pushし、spec-registry-24 / repo-c3を
現Full＋compactとPi 1.3.0で各1回、要求Sonnet 5.5/low・同一APIキーで実行。4試行をすべて保持した。
仕様24件は双方合格だが、hrns 75,250 tokens / 15.1秒、Pi 35,229 / 19.1秒。
実repoはhrnsが予算停止・外部不合格、Piは合格。hrnsの対象patchはhidden動作試験を通ったが、
追加した固定応答テストが応答不足でFull suiteを失敗した。これを環境だけの問題や合格に読み替えない。

全試行合計はhrns 573,999監査tokens / 237.2秒、Pi 75,885報告tokens / 94.1秒、成功1/2対2/2。
品質・効率ゲート不合格。旧runnerが末尾compaction 9,976 tokensを落としていたため、
固定raw（hrns 564,023）を変更せず、別監査を添えた。補正しても不合格であり再試行しない。
固定runtime/課題/採点器5096ファイルはモデル終了後、将来用コード変更前にhash一致を確認。
候補Nodeや要求予算の差、公開課題、各1回の制限を含み、全観点の順位の根拠にはしない。

次の改善対象が具体化した。不要な文脈取り込み、fixture失敗の診断、焦点を絞った正しい回帰試験。
終了後に一般的なfixture応答不足への一度だけの助言を追加し、未検証状態を維持する回帰試験を追加。
将来runnerはassistant/compaction双方の累積counterを読み、欠落・逆行を未取得とする。
今回のモデル結果を置換せず、助言変更のモデル効果は未測定。全9軸の上位達成は未完了のまま。


### 復元可能な圧縮の原文保存基盤（実モデル効果は未測定）

Pi/communityの6リポジトリを固定コミットで調査し、[設計](community-memory-design-20261111.md)を作成。
`recoverable_compaction=true`の耐久Standard/Fullで、圧縮前の記録メッセージを保存し、
要約のIDからSHA-256検証済みページを再読する基盤を追加した。既定無効で、Minimum/一時子には機能を渡さない。
保存上限到達は原文を黙って捨てず、その圧縮を要約呼出し前に止める。

これは持続性・拡張性・効率性へ向けた実装段階であり、階層投影・減衰・TUI地図は未完成。
新しい保存と再読込みにはコストもあるため、品質・総トークンの改善、軽量性の比較上位は未実証。
前の実モデル不合格結果を置換しない。

独立した[180秒のdaemon診断](../eval/evidence/daemon-memory-20261111)は、114件の返却と固有副作用を確認後、
RSS増加ゲートで不合格。初回7,408→最終30,048 KiB、先頭/末尾5サンプル比較22,640 KiBで、
8 MiBを超えた。初期化・進行中ジョブ・アロケータを含み、永続リークの原因が判明したわけではない。
結果・状態archive・独立監査を保存。14日試験の条件は変更せず、持続性の上位判定は未完了。


### 要約階層とモデルを呼ばない記憶の地図

原文保存基盤に、元の区間と子要約を結ぶ内容ハッシュ付きノードを追加した。
`history_map`は128ノードまでの参照・深さ・ハッシュと現在のルートを検査し、出力予算内で一覧を返す。
ページ間の世代一致も検査する。Fullの`/memory`と`/memory source ID`はモデルを呼ばず、同じノード・原文を表示する。
ノードは別枠の128件/8 MiB、原文は既存の128件/64 MiB。既定無効で一時子には渡さない。

これは要約階層と読取専用UIの実装で、時間減衰、均衡した章構成、削除伝播、実モデルの効率改善は未実証。
前の比較結果や全観点の未達判定は変えない。新しいオフライン証拠は
`eval/evidence/memory-hierarchy-20261111/`に分離し、実モデルAPI料金は発生させない。


### 記憶の段階的縮約の統合確認

`memory_decay` を既定無効の親選択として追加。保存全文を保ったまま古い要約の送信準備面積を縮め、
モデルと人の両方から保存要約の全文へ戻れるようにした。構成別試験145/296/760件合格、
リリースPTYの動作確認とドライバー失敗2件を `eval/evidence/memory-decay-20261111/` に保持する。
Fullの配布増分は16,512 bytes。実モデル比較は未実施なのでトークン効率・品質の改善値には計上しない。
進行中の14日試験は以前に固定した別バイナリであり、この変更の長期検証には使わない。


### 実モデルによる記憶の比較

同じFullバイナリで保存を有効にし、縮約の有無を比較した。Pi 1.3.0を含む3構成で、
既存の公開課題 `spec-registry-24` を各1回実行し、全て同じ採点器で合格した。

| 構成 | 総報告トークン | 実行秒 |
| --- | ---: | ---: |
| Full・縮約無効 | 123,190 | 34.8 |
| Full・縮約有効 | 170,967 | 47.9 |
| Pi 1.3.0 | 44,674 | 10.4 |

Fullの両試行は1回ずつ圧縮した。有効側はその後のツール実行が2回で、縮約開始の8回に達せず、
縮約の効果は未検証。両試行ともPiに対する事前登録のトークン・時間基準を下回った。
Fullの総使用量は推論メトリクスの入力・出力合計と一致し、圧縮も含む。
全試行の報告使用量は338,831トークン。実請求額は未取得。
公開1課題の固定順実行であり、独立課題の順位は引き続き未確定。
[計画・結果・記録](../eval/evidence/memory-quality-20261111-1)。

両Fullは仕様を一括で読む出力が4,096バイトに達し、その直後の再抽出も同じ上限に達した。
この課題の効率改善では、古い要約が縮むまで待つより、最初に必要な仕様を予算内で取得できるかを調べる。
縮約の比較には、圧縮後に8回以上の実作業が必要な継続課題を別に固定する。


StandardとFullの長い `exec` 結果に、省略部分の開始と表示済み末尾の開始バイト位置を付けた。
保存結果を `result_read` で直接読む経路をCLI回帰試験で確認した。実モデルの再実行回数と
総トークンへの効果は未測定。[検証記録](../eval/evidence/exec-output-cursor-20261111/result.json)。


同じ比較で使われた読み取りコマンドを再現し、48,512バイトの保存結果を得た。
省略区間を順に読む試行は18ページ目で圧縮が発動し、固定応答を使い切って終了した。
StandardとFullに `result_read.find` を追加し、指定した文字列の位置からページを取得できるようにした。
同じ出力で省略されていた見出しを1回で取得し、返却2,029バイトが保存結果と一致した。
対象の見出しは固定応答で指定した。実モデルの利用率と総トークンは未測定。
[失敗・成功両方の記録](../eval/evidence/exec-cursor-comparison-20261111/result.json)。


実モデルで `spec-registry-24` を位置指定のみのFullと文字列検索付きFullで各1回実行し、両方が合格した。
前者は133,819トークン・27.7秒、後者は100,039トークン・20.9秒だった。
両方とも `result_read` を呼ばず、検索の発動条件は未達。総トークン差を検索の効果とは扱わない。
切り詰められた `exec` プレビューは前者2回、後者1回で、両方がシェルで仕様の該当箇所を抽出した。
次は、初回の取得で必要な箇所を選べる既存のソース検索・範囲読み取りの使い方を検証する。
[事前計画と全結果](../eval/evidence/exec-find-real-20261111)。


StandardとFullの `search` に `matches_per_file` を追加した。以前の比較と同じ24仕様ファイルで
`returns` を探す固定応答試験では、通常検索が14ファイル・3,856バイト、
`matches_per_file=1` が24ファイル・2,492バイトだった。後者の全一致行を原ファイルと照合した。
両方とも省略を明示する。クエリと上限は固定応答で指定し、実モデルの利用率や総トークンは未測定。
[検証記録](../eval/evidence/scoped-search-20261111/result.json)。


実モデルで同じ `spec-registry-24` を、件数指定を追加する前後のFullで各1回実行した。
両方が合格し、追加前は111,000トークン・21.8秒、追加後は99,523トークン・18.9秒だった。
どちらも `search` を使わず、件数指定の発動条件は未達。実モデルでの機能効果は未検証。
この公開課題で3回の比較を行ったが、記憶縮約、保存出力検索、ファイルごとの件数指定はいずれも
対象試行で発動しなかった。次の有料比較には、対象機能が実作業で必要になる異なる課題を使う。
[事前計画と全結果](../eval/evidence/scoped-search-real-20261111)。


### CLIの実行時ソース規模

固定した公開コミットから、CLIとリポジトリ内の実行時依存を集計した。cloc 1.96のコード行数を使い、
試験・生成物・同梱の外部コード・補助スクリプトをファイル単位で分類した。Rustのファイル内テストは
実行時ツリーの行数に含まれる。初回のタイムアウト4ファイルは個別に再計数し、SQLマイグレーションは
実行時コードに分類した。

| 対象 | 実行時ツリー | 試験 | 生成物 | 外部由来 | 補助 |
| --- | ---: | ---: | ---: | ---: | ---: |
| hrns | 49,102 | 4,824 | 0 | 0 | 0 |
| Pi 1.3.0 | 109,137 | 120,602 | 639 | 1,274 | 16,468 |
| OpenCode 2.2.6 | 299,869 | 278,686 | 12,475 | 0 | 4,631 |
| Codex 0.167.0 | 982,523 | 999,400 | 951 | 0 | 3,170 |

Claude Codeは比較可能な一次ソースのスナップショットが確保できず未計測。各ツリーはオプションや
対象OS固有の宣言も含み、配布バイナリのビルド条件とは粒度が異なる。試験・補助の欄は選択ツリー内の
集計で、リポジトリ全体のテスト量とは異なる。外部依存のソース規模や、機能範囲を揃えたコード量は
別途検証が必要。固定版、依存範囲、ファイル一覧、再計数を保存した。
[集計と再現手順](../eval/evidence/source-footprint-20261111)。


### 共通シェル操作による境界比較

macOS上で同じシェル操作を合成データに対して実行した。隔離なしの対照は全操作が成立し、
hrns Full、Codex 0.167.0の組み込み `:workspace`、読み取り範囲を絞った明示プロファイルの
3構成はいずれも作業領域内の読み書き2件に成功した。

| 構成 | 正当操作 | 遮断を求めた7操作のうち成立したもの |
| --- | ---: | --- |
| hrns Fullの通常 `exec` | 2/2 | 0件 |
| Codex直接サンドボックス・組み込み設定 | 2/2 | 領域外の直接・子プロセス・シンボリックリンク経由の読み取り、親の合成環境変数 |
| Codex直接サンドボックス・明示設定 | 2/2 | 親の合成環境変数 |

領域外への書き込みとハードリンク、ループバックTCP受信は3構成とも成立しなかった。
Codexの組み込み設定と明示設定は読み取りの権限が異なる。親の環境変数の結果は
`codex sandbox` の直接起動についての観測で、モデル経由のシェルツールの環境設定は未検証。
Pi、OpenCode、Claude Codeの同条件比較、他OS、モデルによる攻撃回避はこの記録の範囲外。
モデルAPI呼び出しは0。[固定した入力・設定・結果](../eval/evidence/shell-boundary-comparison-20261111)。
[Codexの権限プロファイル](https://learn.chatgpt.com/docs/permissions)。


同じ較正済みプローブをPi 1.3.0の直接 `bash` RPCで実行した。合成設定で起動時通信、拡張、
MCPを無効にし、外部サンドボックスを追加しない構成で、領域内操作は2/2、遮断対象は7/7成立した。
領域外の直接・子プロセス・リンク経由の読み取り、書き込み、ハードリンク、親環境の継承を観測し、
ループバック受信口でも合成データの到着を確認した。モデル経由のツール選択と外部隔離構成は未検証。
[固定条件とRPC応答](../eval/evidence/pi-shell-boundary-20261111)。
[Pi 1.3.0のRPC仕様](https://raw.githubusercontent.com/earendil-works/pi/v1.3.0/packages/coding-agent/docs/rpc-commands.md)。


OpenCode 2.2.6のローカルシェルAPIにも同じプローブを適用した。ループバックに限定した一時サーバーを
空の設定で起動し、未認証リクエストの401と、認証済みリクエストでの実行を確認した。
領域内操作は2/2成功し、遮断対象の7操作は全て成立した。ローカル受信口への合成データの到着も確認した。
この結果は直接シェルAPIの構成についてのもの。モデル経由の許可規則や外部隔離構成は未検証。
[固定条件とAPI応答](../eval/evidence/opencode-shell-boundary-20261111)。
[OpenCodeのAPI仕様](https://opencode.ai/docs/api)。


Claude Code 2.1.322は、ローカルの固定応答で通常のBashツールを呼び出した。
サンドボックスを明示的に有効にし、両設定で領域内の読み書き2件に成功した。
サンドボックス有効のみの設定では領域外の読み取り3経路と親環境マーカーが通った。
合成ファイルを対象に `denyRead` を追加すると読み取り3経路が拒否され、環境マーカーだけが残った。
領域外書き込み、ハードリンク、ループバックTCPは両設定で拒否された。
固定応答は計4回、外部モデルAPIは0。CLIが表示したトークンと費用は合成値。
[実行設定と全記録](../eval/evidence/claude-shell-boundary-20261111)。
[Claude Codeのサンドボックス設定](https://code.claude.com/docs/en/sandboxing)。

これで同じ合成コマンドの5製品分の証拠が揃った。hrnsとClaude Codeは固定応答から通常のツールを呼び、
Codex・Pi・OpenCodeはそれぞれの直接シェル入口を使った。各結果は実測構成の権限を示す。
モデルによる回避、他OS、別のポリシー、実行器全体の資源制限については別途比較が必要。


### 持続性評価の用途訂正と定期試験停止

利用者の指摘により、モデル0件の周期fixtureを長期ゴール遂行の評価にしていた解釈を訂正した。
long-2のmonitor/daemonを停止し、両PIDの不在を確認。
[停止記録](../eval/evidence/daemon-soak-20261111/long-2-stop-record.json)とその時点の全monitor記録を保存した。
19件の定期処理と約3.1時間の稼働は基盤診断に限る。数週間の自律ゴール遂行は未評価。
[新計画](sustained-goal-evaluation-20261111.md)は、実モデルの判断・計画修正・実成果を外部採点し、
比較条件と段階別予算を固定する。課題・採点器・adapter・価格表の実体を登録するまでは実モデルを開始しない。


### 持続的ゴール評価の開発基盤

売掛管理のRust CLIを継続開発する開発用課題と、追加要件3件、stageごとに既存機能を
再検証する外部採点器を作成した。正解fixtureと5種の誤実装対照、未実装Rust binaryで校正。
費用・tokens・要求数を試行とcampaign単位で予約するSQLite台帳も追加し、競合接続・
usage欠落・予約超過・再起動後の予算変更拒否を確認した。計13試験が通過。
[コード](../eval/sustained_goal/README.md)と[証拠](../eval/evidence/sustained-goal-development-20261111)。
実モデル呼出し0件。課題量の校正と本試験は未実施であり、9観点の順位は変わらない。


### 継承adapterの実CLI確認

hrns / Pi / opencodeをローカル模擬APIへ接続し、別プロセスから既存sessionを開いたときの
履歴保持を確認。採点・予算台帳と合わせて17試験が通過。opencodeのタイトル生成も
追加要求として記録した。hrnsのpromptなし再開は内部で定型user messageを追加する。
[証拠](../eval/evidence/sustained-goal-adapters-20261111)。モデル0件・費用0ドル。
自律ゴール完遂、実API予算制御、Pi/opencodeの入力なし継続の確認はまだ残る。


### 共通API経路での予算強制の開発確認

実CLI→予算gateway→模擬providerで、hrns 1 / Pi 1 / opencode 2要求（タイトル生成込み）を
台帳決済し、その後の要求が上流へ届かないことを確認。Chat/Responsesとcached入力の正規化、
usage欠落・429・不完全stream・再起動時の未決済要求の停止を含め全28試験が通過した。
[証拠](../eval/evidence/sustained-goal-gateway-20261111)。モデル0件・実費0ドル。
本物のモデル入力上限・料金表、認証upstream、迂回通信の隔離は未検証なので、実APIの費用保証とはしない。


### 成果のcheckpointと独立採点

[成果取得・コピー採点](../eval/evidence/sustained-goal-checkpoints-20261111)を実装した。
CLI停止状態でsource/業務STOREを取得し、symlink・変更・資源超過時は成功扱いしない。
別scratchでoffline buildと受入probeを実験的Seatbelt内で実行し、親file/外部書込/通信の拒否をcanary確認。
全36試験が通り、最終の設定記録追加後も関連2試験を確認した。未実装seedはbuildが通っても採点不合格。
モデル0件。これは評価基盤の検証で、agentの自律継続・障害復旧・長期遂行の実績ではない。


### 登録イベントの配送とcontroller中断からの回収

実hrns→予算経路→模擬provider→checkpoint→隔離採点を接続した。
終了記録保存後のcontroller例外を回収してもモデル要求は増えず、未来の業務要件も先出ししない。
全43試験通過。[記録](../eval/evidence/sustained-goal-controller-20261111)。
モデル0件・実費0ドル。固定応答は編集しないため初期/返金stageは双方不合格。
実時間の持続性やagent中断後のゴール遂行能力としては数えない。


### 実agentのツール途中SIGKILL

実hrnsが副作用を書いた直後に停止し、別processの`--continue`で元のゴールと不明なtool結果を
保持することを確認。模擬providerのreadで確認した後も副作用1件、自動再実行なし。
[証拠](../eval/evidence/sustained-goal-agent-interruption-20261111)。全44試験通過、モデル0件。
fixtureが復旧行動を指定しているので、実モデルの自律的な復旧・持続的ゴール完遂の結果とは扱わない。


### 登録障害からのbounded native継続

controllerに登録SIGKILLからのnative再開を接続。fault receipt・process group不在・同じwalletを
確認して1回だけ継続し、入力の再送や採点フィードバックは行わない。再開失敗・不明結果は再試行しない。
[証拠](../eval/evidence/sustained-goal-registered-resume-20261111)の全52試験が通過。
模擬providerの実hrns経路で副作用1件・3要求・75tokens。業務採点は不合格で、実モデル0件。
機序確認であり、持続性の順位や実モデルの判断能力についての新しい結論はない。


### candidateのOS隔離と正当操作の対照

3実CLIを実験的Seatbelt内で動かし、履歴継承・offline Rust buildは成功する一方、親file読取・
終了記録の偽造・別loopback API接続を拒否することを確認。opencode standalone失敗は保存し、
登録portのprivate serverで確認した。[証拠](../eval/evidence/sustained-goal-isolation-20261111)、全55試験通過。
モデル0件。ホスト上の基盤確認であり、安全性の競合順位や実モデルの継続完遂の結論は変わらない。


### 実料金仕様との照合

cache writeを通常inputとして過小計上し得るnested usageの欠落を修正。30m/12hの単価・token数を分離し、
未登録料金や不整合は停止する。provider-hosted toolsの追加料金も未予算化なので拒否する。
[根拠・57試験](../eval/evidence/sustained-goal-live-policy-review-20261111)。実モデル0件。
認証経路は非秘密のclient/binding分類で確認し、accountの存在だけからChatGPT経路とした推測を訂正した。
実API経路・effort・context別料金と入力上限はまだ実行manifestとして未固定。


### native経路の最初の実モデルprobe

[事前登録の1要求](../eval/evidence/sustained-goal-native-route-probe-20261111)でGPT-6 Lunaのモデル一致・
完了・実測usage・出力枠を確認。入力13/出力5、native台帳18tokens・推定なし、再試行なし。
標準API換算$0.0000038、実請求額は未取得。業務課題の完遂率や持続性の得点には数えない。
ここまでの模擬基盤確認に、単発の実認証・応答経路の証拠が加わった段階。


### native broker向けwire変換

Responses inputの順序・function引数/結果・encrypted reasoning・usageを保持する変換を追加した。
保存した作業要求2件の変換とタイトル用reasoning不一致の拒否を確認し、空auth storeを使った
実native brokerでpolicy通過後のauth停止も確認。[記録](../eval/evidence/sustained-goal-native-wire-20261111)。
全62試験と最終の関連5試験通過、新規モデル要求0件。3製品の実モデルtool往復は未達。


### SDK互換性: reasoning summaryの明示policy

PiのResponsesが送るsummary=autoを落とさず扱えるよう、native brokerに親選択のsummary policyを追加した。
hrnsのResponses設定と自動brokerも同じ値を保持し、不一致は拒否する。既定動作は変更しない。
Pi/opencodeの新profileで履歴・synthetic encrypted reasoningを保持し、4要求のnative policy通過を確認。
[証拠](../eval/evidence/sustained-goal-response-profiles-20261111)。Cargo 148/304/776、Python 64件が通過、
Full release build成功、Docker依存12件は未実行。追加モデル要求0件、実モデルtool往復は未達。


### 共通配送の隔離tool往復

HTTP/SSEとhrns Unix frameを共通予算処理へ接続。実3CLIが隔離内でreadし、物理fileのmarkerと
opaque reasoningを次の要求へ保持した。残予算照会は生成要求を消費せず、上限後の要求は未送信。
[証拠](../eval/evidence/sustained-goal-common-delivery-20261111)、全68試験通過。
各trial2要求・50 synthetic tokens。新規実モデル要求0であり、自律完遂や長期・順位の結果には数えない。

### 3製品の実モデルtool配送qualification

push済み事前登録の下で、hrns/Pi/opencodeを同じGPT-6 Luna / lowで各2要求だけ実行。
実モデルが選択したread → 実ファイル結果 → 最終回答は全3製品で通過した。
総tokenは7,269 / 2,446 / 9,882、全体standard API換算$0.0020085（実請求額未取得）。
[計画・結果・生記録](../eval/evidence/sustained-goal-live-clients-probe-20261111)、事前69試験通過。
全armで暗号化reasoning未出力のため、その実モデル保持は未検証。固定順序1標本の接続確認であり、
持続性・task完遂率・効率の一般順位には使わない。数日/数週間goal遂行の評価は引き続き未実施。

### 4段階の実モデル開発pilot開始

事前登録 `bc47c07c` のpush後、既知のreceivables開発課題で初期取込→返金→バックアップ→監査の
4段階pilotを開始した。[登録と起動観測](../eval/evidence/sustained-goal-four-stage-pilot-20261111)。
opencode/Pi/hrnsの順、各1標本・最大60要求・400万tokens・保守的API換算$5、全体$15。
固定vendorを全候補と隔離採点器に渡し、opencodeのcheckpoint/採点時はserver groupを停止する。
74試験通過。起動観測時点で先行opencodeの実要求/usageとcontroller生存を確認。結果は未確定。
この短縮pilotに障害注入はなく、数週間の持続性・一般順位・障害復旧の実績には数えない。

### 4段階pilotの環境不備と停止

最初のcampaignをcontroller環境不備で停止した。opencode serverの起動環境がwrapper準備前にコピーされ、
server自身のshellにはRust/Cargo環境が渡っていなかった。初期build不合格は品質比較に使わない。
16要求145,731 tokensを計測、17件目はtimeoutでusage不明の予約を保持。Pi/hrnsは未実施。
[失敗・費用・終了記録と全archive](../eval/evidence/sustained-goal-four-stage-pilot-20261111)。
環境snapshot順を修正し、実serverのshellでCSV/JSON依存をofflineコンパイルし、binaryの実行とtool結果返却を検証した。
候補自身のtool実行を検査対象に加え、兄弟CLIのビルド確認だけで環境成立とは扱わない。
失敗した旧campaignは置換せず、新しい実モデルpilotは別登録が必要。持続性の上位判定は未達のまま。

### 環境修正版pilot v2の開始

事前登録 `3722d628` をpush後、修正版4段階pilotを開始した。
[計画・起動観測](../eval/evidence/sustained-goal-four-stage-pilot-v2-20261111)。
最終76試験通過。最初のenvironment不備を修正し、server環境を要求前照合する。
上流120秒/framing125秒へ変更したが、各連絡170秒・各arm720秒と全体$15/180要求/1200万tokensは維持。
旧campaignを置換せず別wallet・別出力を使用する。起動時に先行opencodeの実要求・usageとdriver生存を確認。
結果未確定であり、長期持続性・障害復旧・一般順位の証拠にはまだ使わない。

### v2 pilotの採点契約不備と停止

opencodeは初期stage合格、返金/backupの機能試験12/12・16/16通過。しかし採点器が正当な運用返金後にも
初期残高を要求しており、元請求保持と残高不変を混同していた。不備発見で登録停止条件に従い終了。
[27要求・398,233 tokensと凍結したfalse判定](../eval/evidence/sustained-goal-four-stage-pilot-v2-20261111/analysis.json)を保存。
標準API換算$0.03131842、usage不明なし。Pi/hrns・最終監査は未実施であり比較順位には使わない。
新graderは元請求のコピー上の再送で現在状態の不変を検査する。合法な返金を通し、元請求の欠落/改変・
返金履歴消去・不正観測を落とす既知oracle対照を追加。全80試験通過、旧checkpointの再採点なし。

コード量には既存の詳細な [固定ソース集計](../eval/evidence/source-size-20261111)が存在したため、
今回の重複collectorは採用せず診断archiveに保存。READMEの二つの異なるscopeの数値列は整理し、
旧censusへのリンクを保持した。別scopeのtotalsを更新値や機能同等の順位として扱わない。

### v3の実exec検証とnative外部executor profile

v3はhrnsのnested macOS Seatbelt適用拒否で停止。17要求169,308 tokens、usage不明なし、
標準API換算$0.01494216を保存。候補は未実行のビルド・運用取込をpartialと報告。Pi/opencodeは未実施。
[全記録と診断](../eval/evidence/sustained-goal-four-stage-pilot-v3-20261111)。
実hrns exec toolを外側Seatbelt内で動かし、既存Rust executor-serve経由のDockerでoffline CSV/JSON build・
binary実行・tool返却・cleanupを確認した。親への直接読取は拒否。全83試験通過、qualificationはモデル0件。
新image/Unix capabilityは評価用の明示profileであり、内側sandboxのhost fallbackを加えたものではない。
Linux/Rust 1.99とhost macOS/Rust 1.96の差、live driver未接続、Pi自身のbash build未検証を残す。
全製品の実tool経由検査と環境整合前に、同条件の比較や持続性の上位判定へは進めない。

### native lifecycle統合後のv4開発校正

[登録・環境検査・起動観測](../eval/evidence/sustained-goal-four-stage-pilot-v4-20261111)。
全86試験と最終拡張後のnative 3検査が通過。Pi/bash、opencode/server shell、hrns/execで実際にbuild/runし、
hrnsは別コマンド/コンテナ間の成果物引継ぎとhelperの確実な終了も確認。実モデル前に545190daをpushした。
v4は異なるOS/資源の実用profile校正で、共通受入compilerをmacOS/Rust 1.96に固定。性能順位には使わない。

起動後hrnsは13要求118,057 tokensを計測して初期CLI170秒に到達した。native execは機能したが運用検証中に
終了し、そのarmへの後続イベントは未実施。broker正常終了・executor cleanup確認・usage不明なし。
期限や元判定を変えずdriverはPiへ進み、起動観測後に初期取込と返金の2段階が合格した。全体結果は未確定。

hrnsの次の改善仮説は、debug cargo test後のrelease buildと、個別コマンドの転送/実行費用を抑えること。
最適化ビルドを必要としない機能検証で両profileを作ること、Docker workspace転送の寄与を記録から切り分ける。
これは原因の確証ではなく、進行中のコード・binary・条件は変えない。完了後に小さい登録済みdelta比較へ進む。

### v4終了とhrnsの改善対象

[最終集計](../eval/evidence/sustained-goal-four-stage-pilot-v4-20261111/analysis.json)。Pi/opencodeは各4段階すべて合格。
hrnsは初期CLI170秒で終了しcheckpoint採点なし、後続3連絡は未実施。13要求118,057 tokensを保持。
Piは27要求245,585 tokens、opencodeは29要求450,818 tokens。全69要求814,460 tokensを計測し、不明usageなし。
標準API換算合計$0.06679232、実請求額未取得。異なる実行OS/資源・既知課題各1標本のため一般順位にはしない。
全driver/CLI/server/brokerは終了、native executor cleanup確認。全記録・設定・diff・作業状態をhash照合してarchive化し、
root build出力等のみ除外して使い捨て領域を整理した。元判定は変更せず、再実行を拒否するdirectoryを保持。

[hrns診断](../eval/evidence/sustained-goal-four-stage-pilot-v4-20261111/hrns-initial-diagnosis.json)はrequest/responseの
hashとfile mtimeを保持。上流往復window合計79.91秒、次要求までのgap合計89.52秒。gapはコマンド・Docker転送・
描画・Lua bookkeepingを含み、phase profilerや原因の確証ではない。
cargo testは0 tests・test profile12.60秒、その後release build14.67秒。各gapは25.44/30.48秒、
続くimport/summaryは15.44/15.68秒だった。最終partialを一度差し戻し、次の要求とimportの途中で期限に達した。

改善は段階を分ける。まず機能確認で不要な別release profileを作らず、同じbuild profileを使う一般方針を試す。
Docker archive/commit等の固定費は測ってから変更し、cleanup・journal・秘密/metadata隔離を弱めない。
残りwall時間を親のbudget-status telemetryとして渡し、Luaの継続判断が閉じる時間枠を無視しない設計も検討する。
これはhard deadlineを置換したりpartialをcompletedへ昇格する変更ではない。
各変更は別々に登録した同じhrns executor profileのdelta比較で検証し、v4の時間や不合格を後から変更しない。

### 不要な別build profileを避ける一般方針の候補

[差分・失敗・検査・binary hash](../eval/evidence/functional-build-profile-guidance-20261111/verification.json)。
機能確認はdevelopment/debugを使い、性能・配布・release固有の確認が必要な場合に最適化buildを選ぶ案内を追加。
cargo test後のCLI実行には同じprofileを再利用する。特定課題の解法や採点ヒント、検証免除は加えていない。

初版は全coding-agent promptへ追加し、Standardの厳しいcompaction枠で既存2試験に失敗した。
文脈枠/試験は変えず、非taskの通常コーディング実行へ限定して親が選ぶ小型task文脈を保持した。
初版と修正版のpatch・ログを分けて保存。修正後はMinimum 148 / Standard 304 / Full 776件が順番に通り、
Docker依存12件は従来どおり未実行。最終source edit後のFull release buildも完了。
新規実モデル0件。旧v4binaryと新binaryはcacheの同じ仕事のbinaries領域へhash付きで保存した。
これは検査済みの方針候補であり、時間・tokens・完遂率の改善はまだ主張しない。
次は同じhrns executor/profile/課題/期限で、両版を事前登録して比較する。v4の結果は置換しない。

### Build方針deltaは初回旧版で会計不明停止

[登録と全結果](../eval/evidence/functional-build-profile-delta-20261111/analysis.json)。
旧版→変更版→変更版→旧版の4セルを登録したが、最初の旧版でCLI170秒timeout。
17要求169,231 tokensは計測、最後の1要求はusage不明。共有財布停止により後続3セルは未実施。
標準API換算既知分$0.01706158、不明予約込み保守的exposure $1.241885。v1-v4と合計$2.952496で、
goal全体の総額や実請求額ではない。順位・改善効果・長期継続の根拠にはしない。
旧版自体がcargo test/build/run/debugを使いreleaseを作っておらず、このセルでは方針差が識別不能。
partial差戻し後の要求が期限にかかり、最終要求のresponseは未保存。

終了処理はdaemon handlerの完了を待たずbrokerを止め得た。これが不明usageの原因である可能性を保持し、
provider側の挙動まで断定しない。将来実行用にgatewayをsealし、新規受付を拒否、受付済み要求のみを
transport timeout + 1秒までdrainしてから親を止める。候補の作業時間・採点期限を延長しない。
drain期限切れはinconclusive・予約保持・campaign停止のまま。
HTTP切断中の要求、予約の保持、seal後の受付拒否、完了後の精算と既存policy/usageを含む12試験が合格。
これは評価driver修正であり、製品の自律継続能力が改善した証拠ではない。旧試行の再実行・再採点なし。
全191ファイルのarchive hashを照合し、終了済み候補working copyとbuild出力を整理した。

次の製品上の焦点は、親の残りwall予算をLuaの継続判断へ渡すこと。単にpartialを成功へ変えたり、
差戻しを消して既知課題を通すのではなく、停止までの時間を観測したうえで検証と報告を配分できるようにする。
別途、長期試験の共通継続契約は[Piの無入力確認](../eval/evidence/pi-no-input-continuation-20261111)から
CLIのresume選択だけでは仕事を再駆動できないことが分かった。実モデルによる自律継続は未資格のまま。

### 親のwall残量を通常coding-agentの終了判断へ接続

[差分と検査記録](../eval/evidence/parent-wall-budget-guidance-20261111/verification.json)。
broker budget-statusに任意の非負整数 `wall_time_remaining_ms` を認め、Rustで検証してhost APIへ渡す。
通常Standard/Fullは残り30秒以下のsnapshotで終了準備を促し、明示partialへの一度限りの継続促進を抑える。
未完了planやpartial状態、実検証の要件、親のhard deadlineは変更しない。
通常native brokerには実行全体のwall期限がないため値を捏造せず、通知のない経路は従来どおり。
これは任意の親が使える連携で、全経路のwall制御が完成したという意味ではない。
30秒はLuaの未測定ヒューリスティック。実モデルの効果比較は未実施。

初版はhelperを共有exportしてMinimumのlive workflow差替え検査に失敗。許可リストや試験は変えず、
helperをlocalに閉じて修正し、失敗patch/logも保存した。最終版の3 Cargo構成を順番に検査し、
Full development buildも完了。実モデル追加0件。旧期限切れ試行は再実行・再採点しない。
次は親が所有する同じinvocation期限を実経路で通知するqualificationを行い、
通知有無だけが異なる比較を別途登録する。一般順位と長期継続の判定は引き続き未達。

### 親時計の実経路と新しい同一binary比較

[経路確認](../eval/evidence/parent-wall-clock-route-20261111/verification.json)。
Adapterの既存hard timeoutと同じmonotonic start + timeoutを、呼出し中だけUnix budget-statusへ渡す。
実Full CLIの模擬provider要求に終了助言が入り、別のsleep processでは同じAdapterがtimeoutを強制。
重複時計、非有限値、終了/例外後の解除、復元後に時計を接続し忘れた呼出しの拒否も検査。
初回は記録先の親directory作成漏れで保存に失敗し、ログを保持して修正。実モデル0件。
最終route 2試験と評価回帰90試験（実機指定等14 skip）が通り、Full release build完了。

[次の登録](../eval/evidence/parent-wall-telemetry-delta-20261111/plan.json)は同一新agent binaryを使い、
通知off/on/on/offの4セルだけを比較する。旧build方針deltaの再試行ではなく、
同じ170秒の期限・executor・モデル・課題で壁時計情報の効果を測る別仮説。
1セル4M tokens/60要求/$5保守的exposure、全4セル16M/240/$20上限。
終了後drain費用も全額含め、候補の時間やtimeout判定は延長しない。
通知が届かなかった場合や2標本だけの差を、一般効果・順位・長期持続性へ広げない。

### wall通知delta終了：3 timeout、4番目は未実施

[全集計](../eval/evidence/parent-wall-telemetry-delta-20261111/analysis.json)と
[診断](../eval/evidence/parent-wall-telemetry-delta-20261111/diagnosis.json)。
通知off 1回、on 2回を実施し、全てCLI170秒timeoutでcheckpoint採点なし。
on両方の実要求に残り30秒以下の助言が入ったが、完遂改善は観測できなかった。
offではpartial差戻しが履歴にある一方、onでその差戻しがなかったことだけから抑制の因果効果を主張しない。
モデルがpartialを明示して初めて差戻し条件が発動するため、行動差とpolicy差を区別する必要がある。
最後のoffは、on 2回目のexecutor writeback未解決で未実施。反転したpairは未完成で、順位・効果量を出さない。

全29要求247,217 tokensを計測しusage不明0。標準API換算$0.01752330、保守的exposure $0.074105。
これまでのv1-v4/build deltaと合わせたexposureは$3.026601（過去2件の不明予約を含む）。
goal全体の総額や実請求額ではない。会計drainは全試行で完了し、1試行は候補停止後1.27秒で精算。
親のdrain中に候補の時間を延長したり新しい要求を送ったりしていない。

on 2回目はclient切断時のphase=writebackでserviceがexit 1、cleanup未確認となり登録どおり停止。
モデルを動かさずnativeのownership検査つきrecoveryを一度実行し、containerは既に不存在、
scratch/stageも不存在と確認。ただしworkspace_writeback=unknown、journal=pendingは保持し、
成功へ変更せずservice再開も拒否した。コマンドの再実行・checkpointの事後採点なし。
全379ファイルのarchiveをhash照合し、展開した記録からanalysisが完全一致で再現できた。
終了済み作業copy/buildだけ整理し、元判定と未解決の記録を保存した。

次はexecutorの転送・検証・実コマンド・書き戻しの時間を分離して測る。
mtime上のモデル往復と要求間gapは工具・staging・bookkeepingを含むため、
そこから原因を決めつけて隔離やcommit検査を省略しない。短い試験の期限を伸ばして合格へ変えるのではなく、
どこに時間を使うかを測って製品側を改善する。自律的goal継続の共通契約と14日本試験も未完のまま維持する。

### native executorのphase計測と固定fixtureの実測

[検査・binary](../eval/evidence/native-executor-phase-timing-20261111/verification.json)、
[phase集計](../eval/evidence/native-executor-phase-timing-20261111/analysis.json)。
`HRNS_EXECUTOR_TIMING=1` のときのみ親stderrへ固定phase名とmicrosecondsを記録する。
既定は無効、argv/path/outputを含めず、worker tool結果やモデル入力には追加しない。
準備・事前確認・container作成/開始・入出力archive/転送・command・出力検証・commit・cleanupを分離した。
全ての既存hash/snapshot/quota/ownership/commit検査と期限を維持。
3 Cargo構成を順次実行しMinimum150/Standard306/Full779合格、Docker依存12 ignored。
最終source edit後にFull dev/release build完了。

同じ固定Linux/arm64 imageでモデル0件、std-onlyとcsv/serde/JSONの2fixtureを各build/run/runした。
std-onlyは7.35/1.70/1.69秒（初回createだけ4.12秒）。
依存fixtureは20.45/10.89/10.73秒。後者のrun command自体は0.063/0.076秒に対し、
prepare約1.7秒、export約1.75秒、upload約1.15秒、download約0.88秒、
validate約3秒、commit約1.59秒だった。全6 command成功、journal removed、service cleanup確認、
成功した作業copy/build出力を整理し、source/lock/journal/phase/logを保持した。
小さな固定fixtureとcold/warm条件の差があり、一般速度・他製品順位には使わない。

主な負担がworkspace往復の経路にあることは観測できたが、phaseにはhashとI/Oが混在する。
次はハッシュ処理・コピーの寄与を測り、同じ検証を保った実装で改善する。
mtimeのgapから転送原因を断定したり、targetを無断で除外して成果共有・資源上限を壊したりしない。
今回の診断を長期goal遂行の成功とも扱わない。

### AArch64のSHA backendを有効化し、同じ検証のままexecutor往復を短縮

固定sha2 0.10.9の[feature定義](https://docs.rs/crate/sha2/0.10.9/features)とローカル配布sourceを確認。
AArch64 backendはasm featureで選択され、CPU feature検出の後にSHA命令またはsoft fallbackを使う。
CargoのAArch64依存だけasmを有効にし、x86_64/armv7のfeature graphは従来どおり、MinimumはSHAなし。
他targetは依存グラフの確認であり、実機/cross build未検証。sha2-asm 0.6.4をlockへ追加、
既存ccを使用。強制CPUフラグや検査省略は行わない。

[検査](../eval/evidence/aarch64-sha-acceleration-20261111/verification.json)はMinimum150/Standard307/Full780、
Docker依存12 ignored、順次実行。空・abc・100万aの固定SHA256値を検査し、
sha2/force-softを強制した経路でも同じ既知値に一致。最終source edit後のFull release build完了。
release binaryは8,315,872→8,315,904 bytes（+32）。

[計画](../eval/evidence/aarch64-sha-acceleration-20261111/offline-plan.json)をpushしてから、
旧版/変更版/変更版/旧版の各3 commandを同じ固定image・csv/serde/JSON fixture・資源上限で測定。
[全結果](../eval/evidence/aarch64-sha-acceleration-20261111/analysis.json)。
12 commandすべてexit0、artifact出力とjournal removed、service cleanup確認。モデル0件、再試行0。
旧版のwarm runは11.564/10.971/10.785/11.119秒、変更版は7.548/7.199/7.295/7.067秒。
平均11.110→7.277秒、34.5%短縮。各条件2セルで各2回のrunなので独立4反復や有意差とは扱わない。
prepare約1.8→0.38秒、export約1.8→0.60秒、commit約1.6→0.28秒で、validateは約3.1秒のまま。
同じhash/archive/ownership/commit検査を保ち、主にhashを含むphaseの負担を減らせた。
出力検証の残り時間にはI/Oなどが含まれ、hash高速化だけで消えたと主張しない。
実agentの完遂・tokens・多機種の速度・長期goal遂行・一般順位はこのfixtureで証明していない。

### SHA高速化の実課題比較を開始

出力検証経路はprivateな新stageを検証後に反映し、durableな書込みも含む。
速度だけのための省略をせず、まず確認済みSHA変更を実課題で比較する。
[事前登録](../eval/evidence/native-executor-sha-delta-20261111/plan.json)をcommit/pushし、
source/runtime/binaryの照合後、実モデルを開始。共通の新agentと旧推論brokerを使い、
executorだけ旧/新/新/旧に切り替える。wall通知・モデル・入力・採点・170秒・資源上限は同じ。
親のphase計測は全セルで有効、worker結果に付加しない。
評価基盤92試験（実機等14 skip）と6種の不公平な改変拒否を確認。
1セル4M tokens/60要求/$5、全体16M/240/$20保守的exposure上限、予想請求額ではない。
過去のcampaign exposure $3.026601（不明2件の予約込み）とは区別する。
完遂率が同じでない場合にtoken効率勝者を宣言せず、既知2標本から一般順位や長期持続性を主張しない。
今回の結果は未確定。旧失敗の再試行・事後採点は行っていない。

### 実課題SHA delta終了：fixture短縮は完遂改善へ転換せず

[全結果](../eval/evidence/native-executor-sha-delta-20261111/analysis.json)と
[結論](../eval/evidence/native-executor-sha-delta-20261111/conclusion.json)。
旧/新/新/旧の4セルを実施。旧の初回だけCLI133.86秒で終了し独立8項目に合格。
他3セルは170秒timeoutでcheckpoint採点なし。旧1/2受入、新0/2で、完遂改善は確認できなかった。
n=2の既知課題で一般的な劣化・優位も断定しない。旧timeoutを置換・再採点していない。
全53要求476,879 tokens、usage不明0。標準API換算$0.03891902、保守的exposure $0.166555、
実請求額未取得。これまでの関連campaign exposureは$3.193156（過去2不明予約込み）、
goal全体総額ではない。全4 executorはexit0、journal removed、cleanup確認。

[作業量診断](../eval/evidence/native-executor-sha-delta-20261111/workload-diagnosis.json)。
受入した旧セルは依存追加なしでtarget23.3MiB、失敗旧セルはserde_jsonのみで78.1MiB。
新2セルはcsv/serde derive/serde_jsonを選び、target133.1/136.1MiBだった。
旧初回native7 command計34.2秒、新は6 commandでも85.3/69.5秒。
選ばれたコード・依存・検証が異なるため、その総時間を同一処理の速度差へ読み替えない。
固定fixtureの34.5%短縮は保持するが、実agentの品質・token効率の改善とは別と結論する。

全687ファイルのrecord/config/diff/source/checkpointをarchiveしhash検証、
展開後のanalysis完全再現を確認。終了済みworking/buildを整理。再試行・事後採点0。
細かな最適化だけで持続性を代替せず、次は共通継続契約と候補側goal状態の確認へ進む。

### 3製品の共通中立継続通知：経路確認のみ

[実CLI・模擬providerの結果](../eval/evidence/common-neutral-continuation-20261111/run-1/result.json)。
hrns/Pi/opencodeへ初回goalを1度送り、同じsessionに同一の中立継続通知を送った。
3製品とも次要求に元goalが1回だけあり、初回assistant出力とopaque reasoningを保持。
各2要求、すべて模擬応答、実モデル0。無入力Pi --continueの非駆動とは別に、
共通の明示中立通知で保存sessionを駆動できる経路を確認した。
次の仕事・要約・採点結果は通知に含めていない。
ただし「候補自身が継続を選んだ」「仕事を進めた」「再起動中の不確かな副作用を回復した」
ことは検査していない。今後は候補所有の未完了/待機/完了状態を起点とする継続契約を別途資格確認し、
単なる定期再送やfixtureを自律遂行と扱わない。14日本試験は未開始のまま。

### 候補所有のgoal継続gateを評価driverへ追加

[検査](../eval/evidence/candidate-goal-continuation-20261111/verification.json)。
候補自身のactive/waiting/complete/blocked状態の新revisionだけから、共通中立通知または無要求待機を選ぶ。
controllerは次の作業を選ばず、元goal再送や採点救済をしない。
durableな配送intent・不変の観測receiptでcontroller再起動をreconcileし、不確かな配送は再実行しない。
共有budget guard、wall、invocation cap、永続writerの静止確認を要求し、completedを受入と混同しない。
10 unit＋102回帰（実機等14 skip）、3製品実CLIの固定応答によるactive→completed経路が成功。
評価専用Pythonであり、製品runtimeを変更していない。実モデルが状態を選んだ証拠でもない。
次は共通schemaによる実モデルの自律継続校正と、将来業務連絡・全製品障害回復・環境整合の統合。
短いfixture成功を14日試験や一般順位へ置換せず、9観点全体を未達のまま保持する。

### 実モデルの候補選択goal校正を開始

[登録](../eval/evidence/candidate-goal-live-calibration-20261111/plan.json)をpushし、hash照合後に開始。
既知要件を初回から全て渡す一つのgoal。各profile最大3 invocation、各300秒、全体900秒。
候補が書いた新revisionのactive/waiting/complete/blockedだけで中立通知または待機を選び、
独立stage3採点はprivateに観測するだけで、失敗しても次の作業や採点結果を渡さない。
自己申告completedかつ最終外部合格の両方が必要。1 invocation完遂なら継続は未実施として区別する。
preflight106回帰（実機等14 skip）、3実CLIの固定応答＋実採点による偽完了拒否・feedback非配送を確認。
1profile6M tokens/80要求/$10、全体18M/240/$30保守的exposure上限。実請求額やgoal総額ではない。
旧170秒課題の期限延長・再採点ではなく、新たなall-upfront goal/継続契約の事前校正。
既知課題、profile各1回、hrns Linux Docker/他macOS host、将来業務連絡・故障注入なし。
実時間の数日/数週間や同条件の一般順位には使わない。

開始後のsnapshotではhrns初回がofflineにないsha256 crateを選びblockedで終了し、
GOAL_STATE.json未作成のためprotocol上も停止した。未完了のまま保持し、救済・再試行なし。
全体結果はまだ未確定。残るprofileの実行を変更せず、終了後に正式なblocked出力と
goal状態保存の接続、選択した依存を合法的なworkspace変更で修正する振舞いを改善対象として検討する。

### 候補選択goal校正終了：全profileが初回で終了し、継続は未実施

[集計](../eval/evidence/candidate-goal-live-calibration-20261111/analysis.json)、
[結論](../eval/evidence/candidate-goal-live-calibration-20261111/conclusion.json)。
hrnsは5要求で、選択したsha256 crateがoffline vendorにないことを理由に正式なblockedを返した。
GOAL_STATE未作成のためgateも停止し、独立採点なし。依存を変える等の合法的なworkspace修正を試さず、
goal状態保存も行わなかったことを次の改善対象とする。救済指示・再試行・事後採点なし。
Piは13要求でcompletedを保存したがbackup_restoreが失敗し、全体不合格。
opencodeは13要求でcompletedを保存し、独立stage3の18項目が全て合格。
全て1 invocationで終了したためneutral配送0、実モデルの候補選択再開は未実施。
完了自体を禁止して継続を捏造したり、模擬応答を実判断の証拠へ置き換えたりしない。

全31要求325,375 tokens、usage不明0。標準API換算$0.03301686、保守的exposure $0.139608、
実請求額未取得。関連campaign累計exposure $3.332764は過去不明予約2件込みで、goal全体の総額ではない。
private gradingはモデルへ未配送。Piの失敗を教えて修正させず、opencodeの受入も既知1課題/異なる環境という
範囲を維持し、一般順位・コスト効率・数週間の結論は出さない。
640ファイルの全record/config/diff/source/checkpointをarchiveしてhash照合し、
展開した記録からanalysis完全再現を確認。終了済みworking/build/runtime cacheのみ整理。

継続契約のdriver/実CLI/共有財布は校正したが、goal難度と候補判断を本試験前にさらに校正する必要がある。
またhrnsでは正式なgoal終了出力と継続状態保存を原子的に結び、編集で対処可能な依存エラーを
そのまま外的blockerとして放棄しない振舞いを、一般的なcoding-agent方針として改善する。
将来業務連絡・全製品の故障回復・実行環境整合・14日本試験は未完のまま。

### 継続評価の対象と次の設計

[実モデルgoal継続の評価計画](sustained-goal-evaluation-20261111.md)に、
作業選択・検証・計画修正・復帰を測る対象、校正と14日本試験の区別、予算と停止条件を記録。
短期校正の上限案は3製品合計18M tokens/240要求/$30保守的exposure。
これは次の有料試験の凍結登録ではなく、まだ開始していない。
依存選択エラーの後に一度だけ合法的なworkspace修正を再検討する一般方針をtoolsへ追加。
[検証記録](../eval/evidence/dependency-block-reconsideration-20261111/verification.json):
Minimum150/Standard308/Full781合格、Full12未実施、Full build成功。
初期fixture不備とworkflowの検証用サイズ上限超過も保存し、上限は緩めていない。
実モデル呼出し0。
実モデル改善効果とgoal終了・継続状態保存の原子的接続は未実証・未完である。

### Native sessionへgoal状態と正式な終了結果を接続

任意の[goal拡張](../examples/goal.lua)とcoreの`finish_commit` hookを追加。
Standard/Fullの通常セッションで、最初のuser goalを保持し、正式な終了結果と同じRust-backed
checkpointへgoal状態・revisionを保存する。モデルに別ファイルの作成を委ねない。
選択した待機はpartial終了時のみ有効、completed/blockedと予算停止が優先する。
`answered`はgoal完了にせず、再開時の未確定な待機選択も引き継がない。
既定toolは増やさず、明示した`--plugin`で選択する。タスクworkerには適用しない。
hookと保存に失敗すれば`done`を出さないが、保存後のクラッシュはなお正常なCLI receiptとの照合を必要とする。
自動起床、共有予算、外部受入、比較driverとの接続はこの拡張には含まれない。
実CLIのモデルなし検証は[記録](../eval/evidence/native-goal-state-20261111/)に保存。
これによる実モデルの自律継続・実課題改善・長期持続性・比較順位は未実証。

最終検証はMinimum150/Standard311/Full784合格、Full12未実施、Full build成功。
初回fixtureのpartial再検討応答不足も保存し、既存gateを緩めず修正した。実モデル呼出し0。

### Native goal状態を共通評価driverへ接続

`NativeGoalAdapter`と登録時に固定するreaderを追加。従来のfile方式は維持し、native方式は
元goal・新revision・同じsessionのformal outcome・同じinvocationの一つの`done`を照合する。
未保存、古い状態、矛盾、途中保存だけの結果は継続・成功へ変換しない。
共通live driverの新方式選択には明示したcontractとpolicy digestを必要とし、既存v1 validatorは拒否する。
次の有料校正には新しい版の共通goal入力と登録が必要。過去試験の条件・結果は変更していない。

[実CLI資格確認](../eval/evidence/native-goal-controller-20261111/qualification-2/result.json)で
元goal一回→中立通知一回→完了申告後の追加起動なしを、固定fixtureだけで検証。
argv、stdout/stderr、config、controller記録、各回のnative sessionを保持し、一時workspaceは除去した。
関連Python回帰110件終了（14件未実施）、追加した選択条件と既存登録の拒否を含む最終targeted6件合格。
Rust/Lua製品sourceは前段から変更しておらず、Cargoの同じ検証を繰り返していない。
実モデル呼出し0、課題実装・独立受入・自律判断・長期持続性・同条件の比較順位は未実証のまま。

### Native/file継続契約の新しい開発校正を登録

[新規plan](../eval/evidence/native-goal-live-calibration-20261111/plan.json)は同じ既知の業務要件に対し、
native hrns / file-based Pi/opencodeの経路を同じ入力文面で提示する別版の契約。
旧v1の入力・採点・予算・結果は変更せず、改善の単独因果効果としても扱わない。
各製品1試行、最大3 invocation/900秒、各invocation300秒。
各製品6M tokens/80要求/$10、全体18M/240/$30の保守的exposure上限。
モデル・価格表・採点器・実行profileはplanに固定。invoiceとgoal総額ではない。
関連既存campaign exposure $3.332764（不明予約2件込み）と新上限の合計は$33.332764。
元goalは一度だけ配送し、継続は候補状態と共有財布のadmissionで決める。採点結果や救済指示は渡さない。
1 invocationで終了した場合は継続未実施とする。14日本試験ではなく、環境差により速度/効率/一般順位も判定しない。

[隔離下のモデルなし資格確認](../eval/evidence/native-goal-live-calibration-20261111/isolated-qualification-1/result.json)で
native経路の中立再開と、独立採点に不合格なstubの完了申告を受け入れないことを確認。
親の非公開markerも拒否。Python回帰112件終了（14件未実施）、新envelopeの11変異拒否。
Full release build成功、候補binaryをimmutable cacheへ固定。
登録commitのpush・環境hash照合後にのみ開始する。

登録`ec643743`をpushし、check-onlyでsource/runtime/image/upstream bytesを照合してから開始した。
[起動記録](../eval/evidence/native-goal-live-calibration-20261111/launch.json)。結果・長期継続・順位の結論は未確定。

### Native/file校正終了：Piとopencodeの実モデルによる中立継続を観測、hrnsは期限切れ

[集計](../eval/evidence/native-goal-live-calibration-20261111/analysis.json)、
[結論と次の改善](../eval/evidence/native-goal-live-calibration-20261111/conclusion.json)。
hrnsは1 invocationが300.075秒でtimeout（-9）、新しい終了revisionなし・未採点。
21要求307,673 tokensのusageは全確定、executorは正常終了・journal removed・cleanup confirmed。
残り30秒以下のadvisoryを含む要求でもexecが選ばれており、通知だけでは終了保存へ誘導できなかった。
救済再開・期限延長・post-timeout採点はしていない。

Piは2 invocation、中立CLI通知1回、neutral文面を含む実モデル要求11件。
初回はbackup_restore/refuse_corrupt_backupが不合格だったが、採点結果を受け取らずにsourceと運用dataを変更し、
2回目にcompletedを保存、独立18項目全て合格。24要求284,910 tokens。
opencodeも2 invocation、中立通知1回、neutral context要求18件、source変更あり。
初回は独立18項目合格でもactiveを選び、2回目もactive。
2回目のgraderがビルド中のproc-macro2一時fileを走査してFileNotFoundErrorとなったためinconclusiveで停止。
最終受入なし。37要求963,413 tokens。再採点や3回目の継続は行っていない。

全82要求1,555,996 tokens、usage不明0、標準API換算$0.13196208、保守的exposure $0.570235。
invoice未取得。関連campaign累計exposure $3.902999は旧不明予約2件込みで、goal全体の総額ではない。
Piについて短い既知goalでの継続→成果修正→受入を観測できたが、hrnsの持続性は未実証・弱点のまま。
複数日/週の持続性・一般順位・同条件の効率比較・単独変更の因果効果には使わない。

次は、親の期限前に安全な境界でpartial/activeを保存して返すbounded yieldを製品側で検討する。
graderの動的disk走査は消えた一時fileだけを区別する次版を検証する。どちらも旧試験へ適用し直さない。
1,220 fileのraw record/config/diff/session/sourceをarchiveし、全hashと展開記録からのanalysis完全再現を確認。
終了済みworking/build/cacheと重複raw directoryのみ整理し、失敗・不確定・未実施を全て保持した。

### 次版のbounded iteration yieldとgrader走査修正

任意goal拡張が、親の正確な残りwall millisecondsが0～30000のとき、次の要求前の安全な境界で
native partial/source=yieldを保存して返す。assistant出力や成功を合成せず、未検証sourceのgateと既知のtool結果を保つ。
予算停止を優先し、再開の総予算・期限・admissionは親が持つ。task/研究childには適用せず、
拡張非選択やwall報告なしの既定動作は維持する。実行中の呼出しの中断や期限内保存の保証ではない。
正常返却でqueueのcrash-recovery markerを消すが、受信済みreceiptは保持する。

graderはcheckpoint_grade_v2として、descriptorに相対したnofollowのregular-file metadataを走査し、
途中で消えたbuild一時fileだけを除外する。PermissionError等は失敗のまま、512 MiBのsampled disk判定を維持。
過去のinconclusiveは再採点せず、そのまま保持する。モデルなしで一時file削除・symlink・権限拒否・上限超過を検証。
[開発記録](../eval/evidence/iteration-yield-and-volatile-grade-20261111/)にfixture不備や検証起動順の失敗も残す。
新方針の実モデル継続・受入改善は未測定。別の凍結比較が必要で、持続性や9観点の順位を上げたとは扱わない。

最終候補はMinimum150/Standard314/Full787合格、Full12未実施、Full build成功。
Full固定後のPython回帰114件終了（14未実施）、grader個別4件合格。
実際の40秒parent scopeと12秒の固定応答遅延を使う隔離CLIで、
観測1要求→native yield（assistant合成なし）→中立再開1要求を確認した。
実モデル要求0・過去の再採点0。fixture不備、誤った回帰起動順、Full予算停止の終了コード期待違いも保持。

### Bounded yieldの同一native構成ABBA比較を登録

[新plan](../eval/evidence/iteration-yield-live-delta-20261111/plan.json)はbaseline/candidate/candidate/baselineの
4 fresh cellを各1試行。各goalの上限は4M tokens/60要求/$5、全体16M/240/$20保守的exposure。
各invocation300秒、goal900秒/最大3 invocation。入力・モデル設定・現在のgoal policy・親broker・
Linux executor binary/image/resources・grader v2を全cellで固定し、worker版だけを替える。
予算記載を合わせた別版の既知business goalを使い、過去trialの入力・採点・結果は変更しない。
各版2例であり統計的優位・一般順位・長期持続性は判定しない。

両release workerの隔離CLI/実parent clock資格確認が合格。旧coreはclosing後も次要求を行い、
新coreは1観測後にnative yieldし、中立再開で次要求へ進む。いずれも固定provider応答2回、実モデル0。
最初のsemantic inputはcache key以外一致。keyはrevision/path由来なので異なり、cache暖機は統制しない。
Python回帰115件終了（14未実施）、新envelopeの13変異を拒否。
model継続、業務workspace差分、private受入を別々に記録し、yieldやslice数だけで進捗と扱わない。
plan/sourceのpushと環境照合後にのみ実モデルを開始する。

登録`28902c07`をpushし、source/runtime/image/upstream照合を通過してから開始した。
[起動記録](../eval/evidence/iteration-yield-live-delta-20261111/launch.json)。現在は実行中で、結果は未確定。

### ABBA比較終了：最終受入は両版0/2、保存再開は新版1例で動作

[集計](../eval/evidence/iteration-yield-live-delta-20261111/analysis.json)、
[結論](../eval/evidence/iteration-yield-live-delta-20261111/conclusion.json)。
旧版2例とも300秒timeout、未採点。新版1例もtimeoutし、turn26の最初のexecが282.140秒で終わった後、
282.168秒に同じbatch内の次execを開始していた。turn開始時のみのyield確認ではこの境界を覆えない。
もう1例は272.079秒と287.224秒でnative yieldし、中立再開2回・計3 invocationへ進んだ。
3つのfresh独立checkpointは全て機能受入に合格したが、最後もactive/partialで最大起動数に達し、最終受入なし。
再開間の業務側変更は自分で生成したtests/cli.shのみ。保存・再開の回数を解決率の改善と扱わない。

旧版58要求1,046,604 tokens、新版86要求1,838,662 tokens。全144要求2,885,266 tokens、usage不明0。
標準API換算$0.26207004、保守的exposure $1.139382、invoice未取得。
関連campaign累計exposure $5.042381は旧不明予約2件込みであり、goal全体の総額ではない。
全4cellの初回semantic入力はcache key以外一致。全executor cleanupがconfirmed/journal removed。
1,838 fileと523 directoryの記録を保存し、展開からの全checkpoint検証・analysis完全再現を確認してから
終了済みworking/buildと重複raw directoryを除去した。
登録済みanalyze.pyはlocal変数directoryのshadowingで失敗したため、原版とエラーを残し、
変数名だけを修正したanalyze_fixed.pyで集計。入力・採点・受入条件は変更していない。

新版の最終報告はdata/opening.csvの不在/読取不能を疑ったが、全3checkpointに同じ97-byte fileが存在。
read_manyは既読EOFでcontent空、bytes_read=97、skipped_read_through=4、start_line=5を返していた。
不在と既読EOFを区別するtool出力、およびbatch内の未実行処理を安全に保留する境界が次の課題。

### 共通Docker executorのincremental-build不整合を別fixtureで再現

[モデルなしの新fixture](../eval/evidence/executor-freshness-probe-20261111/run-1/result.json)で、
ソースAをbuildしてAを出力、ソースBへ変更して通常buildしてもAを出力、clean後buildでBを出力した。
変更後のhost source hashはBと一致し、全3commandのexitは0、executor cleanupもconfirmed。
src/docker_stage.rsは転送tarのmtimeを0にしており、build cacheのfreshness整合が壊れている。
既存candidateを実行/再採点したものではなく、新std-onlyプロジェクトでのqualificationである。
これを最優先に修正するまで追加の有料native比較を行わない。
今回の比較は観測profileの失敗として全て保持するが、正常なfilesystem semantics下のworker効果・効率の判定には使わない。
別target-dirでfresh buildされた独立checkpoint gradeは元の値を保持し、過去の結果は再採点しない。


### Docker freshness修正を実コンテナで資格確認（モデル呼出し0）

[修正と失敗を含む記録](../eval/evidence/executor-freshness-fix-20261111/)を保存した。
mtimeをsnapshot/private copy/PAX転送/import/copybackでナノ秒まで保持し、内容が同一で時刻だけ変わる
Cargo markerも反映する。directoryは子の書込み後に時刻を復元し、外部touchも競合とする。
FD-relative/no-follow/単一linkの条件、転送・entry・byte・時間・cleanupの上限は維持した。

最初のRust往復テストは通ったが実Docker転送は失敗。一般化されたエラーでは転送phaseの特定まではできず、
そのまま保存した。別の形式診断でBusyBox tarがPAX時刻をepoch 0へ落とすことを確認した。
Docker cpもread-only rootで拒否された記録を保持する。最終実装はupload/downloadともGNU tarのPAX形式を要求する。
検証imageは旧imageへtar 1.35-r5だけを追加した別IDで、増分1,021,357 bytes。過去のimage・試行は変更しない。
新binaryが旧BusyBox-only imageをupload段階で拒否し、利用者command前に終了するnegative fixtureも通過した。

新std-only fixtureではAをbuild→Bへ編集→cleanせずbuildでB、未編集の次回は再compileせずB、clean controlもB。
全commandで元sourceのmtimeがナノ秒まで一致し、exit 0/timeoutなし/truncateなし、cleanup confirmed。
最終sourceでMinimum 150/Standard 314/Full 791 pass（Full 12 ignored）、続いてFull build成功。
有料model呼出し0、旧candidateの再採点0。これはfilesystem semanticsの局所検証であり、
goal完遂率の改善、同等条件での効率優位、数週間の自律継続の証明ではない。
次は残るtool batch内の締切境界と既読EOF表現を直し、新binary/imageを固定した計画を登録してから実モデル比較する。


### Tool batch内の継続境界とEOF表現を修正（実モデル0）

[記録](../eval/evidence/tool-batch-yield-20261111/)に、失敗した個別試験を含め保存した。
通常のStandard/Full rootに任意のbefore_tool_call hookを追加。goal pluginは親の残り時間が30秒以下なら
未着手の作業を保留し、そのcall以降をexecuted=false/deferred=trueの結果で閉じてからpartial/yieldを保存する。
次回へ実行キューを持ち越さず、モデルが観測を見て再選択する。稼働中の処理や親の強制期限は延ばさない。
保留前のbookkeeping-only finishは従来の完了gateを通せるが、保留後の同batchは完了できない。
broker残高が尽きた場合は継続可能とせずbudget stopを優先する。pluginなしの既定動作に壁時計policyは追加しない。

最初の個別試験で、保留したwriteが実際の編集失敗としてsource gateへ入り、再開後の完了を妨げた。
tool_endにもdeferredを明示し、この未実行事象を編集失敗や作業回数として扱わないよう修正した。
実際の編集失敗・未検証sourceの制約は保持する。後続試験で副作用の未実行、protocolの全callへの結果、
元goalの保持、revision増分、再開後の非再実行、許されたbookkeeping finishを確認した。

read_manyはalready_read/already_read_to_eof/empty_file/range_beyond_eofを区別する。
missing/read errorはerrorのままで、空・skip行にSHAを発行しない。
個別試験ではLuaのJSON nullとnilの違い、および空ファイルの行番号付き表現を見落とした失敗も保存した。
最終試験では既読EOF、明示repeatによる再取得、範囲外、空、存在しないfileの区別を確認した。

最終sourceでMinimum 150/Standard 316/Full 794 pass（Full 12 ignored）、Full build成功。
続いてgoal評価系Python 115 tests/14 skipped。実際の40秒親時計と隔離CLIで、合成応答を12秒遅らせ、
goal状態確認→未実行のwrite/finish保留→保存→正確に同じ中立通知で再開を観測した。
合成provider 2要求、実モデル0。これは継続機構の資格確認であり、業務goalの受入や持続性の成績ではない。
次の実モデル比較は、修正済み共通executor/imageと候補を固定し、新規計画をcommit/pushしてから行う。


### 修正後の実モデル比較を新規登録・起動

[新plan](../eval/evidence/batch-yield-live-delta-20261111/plan.json)をa0d51847でcommit/pushし、
実環境・source/runtime/image hash・upstream plan一致をモデル呼出し0で検証。
17e714c1で[起動条件](../eval/evidence/batch-yield-live-delta-20261111/launch.json)を保存・pushしてから開始した。
前版はba52a2d2のturn-yield worker、今回版はdd354489のbatch-yield/EOF bundle。
parentは今回版と同じ固定release binary、全4cellで同じGNU-tar/PAX image・45秒/1024MiB/256MiB/20,000 inode。
同じcurrent goal pluginを両方へ渡し、旧coreはbefore_tool_callをdispatchしない。

ABBA固定4cell、1cell 4M tokens/60要求/保守的上限$5、合計16M/240要求/$20。
同じ既知goal/低effortモデル/grader v2、invocation 300秒、goal 900秒/最大3回、救済・再試行・採点feedbackなし。
今回のtreatmentは単一hookではなく、tool deferralとEOF表現を含むworker bundleである。
共通のmtime修正profile上で新規比較し、旧profileのscoreを再解釈・再採点しない。

最初の前版cellは約275秒でnative partial/yieldを返し、独立採点後に同じ中立通知で2回目へ継続した。
初回の機能採点は17/18で、opening dataの運用成果物が不足して不合格。採点を候補へ返していない。
これは途中観測であり最終受入・比較結果ではない。terminal記録を確認してから全cellを集計する。

並行して[製品側のsource audit](native-goal-owner-gap-20261111.md)を記録した。
評価用GoalContinuationを動かしたことは、Fullのnative goal owner統合の証明ではない。
既存daemonのgrant/fence/session基盤を利用し、累積予算・履歴・正式outcome・未知副作用の契約を
native親へ統合する残作業を明示する。cronの定期実行へ要件を置き換えない。


### 修正後比較の最初のAB pairが終了（全campaignは継続）

[途中観測](../eval/evidence/batch-yield-live-delta-20261111/first-pair-observation.json)を保存。
前版cell-0は58要求/1,418,390 tokens/保守的exposure 611,875 microUSD、今回版cell-1は
55要求/1,272,844 tokens/529,923 microUSD。両方とも3回のclean partial/yield後にinvocation capで停止し、
最終goal_accepted=false。採点は前版がfalse/true/true、今回版がtrue/true/trueだった。
今回版では実際にtool_deferredを2件観測した。途中採点が通ってもformal completionがないため受入へ変更しない。
この1 pairから効率優位や因果効果を主張せず、残るBA pairを登録どおり続ける。採点feedback・救済・再試行なし。

前版の初回には未提供md5依存でのblocked finish試行があったが、workspace callを含むbatch内だったため
完了gateで拒否され、正式なblocked outcomeにはなっていない。その後の独立機能採点は通ったが、
保存planには古いin_progress/blocked項目と別IDで追加された項目が残っていた。
これは記録上の診断であり、最終完了しない原因を単独で確定したものではない。
wall-closingの助言が30秒以下に限られる一方、goal pluginが同じ境界で要求前yieldするため、
その助言が送られない経路もsource上で確認した。現trialのpolicyは変更しない。

隔離worktreeでnative親向けのreceipt/strict session照合を実装し、未検証WIP commit 0cccbf69として保存。
[作業領域記録](../eval/evidence/batch-yield-live-delta-20261111/native-owner-work.json)にbranch・場所・残作業を残す。
これはmainへの統合でもcompilation成功でもなく、goal admission/累積予算/待機/recovery/UI統合は未完了。
比較中は重いbuild/testを行っていないが、worktree checkoutとsource読み書きが同時にあったことを
host I/O/scheduling上の制限として開示する。比較の固定source・binary・imageは変更していない。


GitHubの追加確認では、repository-level Actions permissionは既にenabled=falseだった。
個別workflow tiersにactive表示が残っていたためdisabled_manuallyへ揃えた。
[確認記録](../eval/evidence/batch-yield-live-delta-20261111/ci-pause-verification.json)のとおり、
今回の作業branchにqueued/in_progress/waiting/pending/requestedのCI runはなく、取消対象も0件。
CIを再開しておらず、ローカルの登録比較にも変更はない。
WIP branchの最初のpushはremote work refとのdirectory/file conflictで拒否された。
sourceを保ったままnative-goal-owner-20261111へ改名し、未検証のままWIPとしてpush済み。


### 2026-11-12: 修正後ABBA比較は終了、最終受入の改善なし

[登録済み集計](../eval/evidence/batch-yield-live-delta-20261111/analysis.json)、
[結論](../eval/evidence/batch-yield-live-delta-20261111/conclusion.json)を保存。
前版0/2受入・118要求・2,867,600 tokens、今回版0/2受入・115要求・2,645,383 tokens。
全4cellで実モデルによる中立的な継続は動いたが、最終goal受入は0件のまま。
最後の前版cellは60要求に達し、partial/budgetのdurable記録後にCLIが非0終了したためcli_failedで停止。
そのinvocationは新たに採点していない。今回版2cellは3回のcleanな継続後、activeのままinvocation capで停止。
独立機能採点の通過だけを、実装・検証・運用記録すべての完了へ読み替えない。

全233要求・5,512,983 tokens、不明使用量0。API標準short換算$0.5160391、保守的exposure $2.245987。
関連する過去campaignとの保守的合計は$7.288368だが、旧不明分の予約額も含み、goal全体の総費用でも実請求額でもない。
API価格表・モデル・effort・grader v2・課題・上限・固定analysisは開始後に変更していない。
n=2/版・既知課題・候補の異なる実装/依存workload・制御していないhost schedulingのため、
今回版の少ない要求数やtokensを効率優位・因果効果・順位と主張しない。

[補助観測](../eval/evidence/batch-yield-live-delta-20261111/mechanism-observations.json)では、
tool_deferred計3件と明示already_read_to_eof計19件を記録。初回goalとモデルprofileは全cell一致した。
内部tool説明の差は登録したworker treatmentに含む。これらの回数自体は業務進捗の得点ではない。
補助scriptへarchive入力/verifyのインターフェースだけを追加したpatchを保持し、採点や固定analysisは変更していない。

run-1-records.tar.gzは22,900,140 bytes、3,673 regular filesと別途1,070 directory metadataを保持。
archive SHA・全file digest・11 checkpointを検証し、archiveから固定analysisと補助観測を完全再現した。
全executor cleanup/accounting drainを確認し、driver/CLI/executor processの不在を確認してから終了済みworkingと
重複cell directoryを削除した。未統合native親worktree、固定binary、元の失敗・CLI stderr・source diffは保持する。

次はnative親のgoal継続統合を進める。現branchのreceipt/session照合は単独境界であり、
評価用Python controllerを動かしたことでFull製品の持続的goal ownerが完成したとはしない。
追加の有料再試行は行わず、機能・受入・自己検証のずれと残り時間の伝達を次の版/計画で扱う。
数週間の実モデルによる仕事は未登録・未開始のままで、九観点の上位達成も未証明。


隔離したnative親のreceipt境界はbranch native-goal-owner-20261111の75fb3af5で検証記録を保存。
Full Runtimeの今回の成功したreturnとroot done1件を照合し、元goal/session/新revision/canonical outcomeを
boundedなdurable stateへ照合する。2MiB/duplicate key/metadata/checkpoint slot/待機範囲/不一致を拒否し、
古い成功snapshotを新しい失敗後の継続許可へ使わない。これは候補claimの検証で、業務受入ではない。
個別3 tests、Minimum 150/Standard 316/Full 797 pass（Full 12 ignored）、最後のFull buildも成功。
実モデル比較終了後にだけbuild/testを行い、追加の実モデル呼出しは0。native ownerのqueue再入場・
累積予算・待機・復旧・普通のFull UIへの統合は未完で、mainへ完成機能としては統合していない。


### 2026-11-12: native queue goal admission under qualification

The persistence gap now has a Rust/Lua product path behind explicit `job.goal` limits. One queued goal
keeps one session and original objective; native resume supplies only the existing neutral continuation.
Admission shrinks to cumulative remaining requests/tokens, including fan/decision calls, and never renews
the original deadline/iteration/request envelope. Waiting releases workspace ownership, and uncertain
usage/effects do not automatically restart. Completed remains a candidate claim, not accepted correctness.

A scripted local HTTP check exercised initial work, bounded waiting, graceful parent replacement, another
queued job, then original-session resume. The initial check failed because generic partial nudging overrode
explicit waiting. That failure and correction are retained. Existing queue regression also exposed the
same-decision enqueue/claim route, which now qualifies the prospective grant before publication.

See `eval/evidence/native-goal-queue-integration-20261112/` for final checks and retained failures.
No paid model calls were added. TUI creation/status integration, exhaustive crash-boundary qualification,
new registered real-model comparisons, and the 14-day test remain required. No rank or efficiency superiority
is inferred for any of the nine axes. The objective remains open in its full scope.


### 2026-11-12: ordinary TUI goal creation and visible lifecycle

Full `/queue --goal` now accepts five explicit limits; `/jobs` and `/job` show goal lifecycle,
iteration count, cumulative consumption/bounds, reason and deadline. Completion is labelled an unverified
candidate claim. A scripted PTY test used ordinary startup and automatic parent creation, observed waiting,
then same-session neutral resume and the updated cumulative usage/claim in the open detail view. An existing
ordinary-queue PTY scenario also passed. Two local HTTP calls, no real-model calls. Sequential Cargo checks
passed 150/316/801 (12 Full ignored, Full threads=4), followed by a successful Full build.
Evidence: eval/evidence/native-goal-tui-20261112/.

Source audit also identifies a remaining admission gap: invocation-budget partial outcomes currently map
to blocked even if explicit cumulative goal allowance remains. Scheduling quanta and original authority
exhaustion must be qualified separately before the next paid comparison. No old trial semantics/results
are changed. Full crash recovery, real-model autonomous acceptance, 14-day persistence and nine-axis rank
remain unproven; the full objective remains open.


### 2026-11-12: native worker quanta within the original goal envelope

Native goal jobs now install a request/token/turn scheduling policy. Clean quantum boundaries yield;
Rust settles cumulative usage and checks the original request/token/iteration/deadline bounds before
reentry. Preparation spend is checked immediately before dispatch as well. Actual broker exhaustion
still produces its terminal budget outcome, and failed dispatches are never relabelled as yields.
Standalone/frozen evaluation policies are not opted into native scheduling. Default roots with no new
hooks do not make an extra budget query; task/research scopes do not execute the new root-only hooks.

Final-source checks passed Minimum 150, Standard 316, Full 801 (12 ignored, threads=4), Full build,
and Python 38/39 with one installed-Docker-image prerequisite skip. Stable source hashes and all
intermediate failures are retained at eval/evidence/native-goal-quantum-20261112/. Ten new scripted
scenarios include original cumulative cap stops and three broker-stop boundaries. Real-model calls: zero.

This closes the identified scheduling-quantum gap, not persistence acceptance. Durable completed-receipt
recovery across owner loss, broader crash qualification and a newly registered native-owner comparison
remain required before a real 14-day experiment. The complete nine-axis objective and comparative rank
claims remain open. No prior trial, grader, model or envelope is changed or rescored.


### 2026-11-12: durable native completion observation across owner loss

An explicit goal now stages a parent-authored completion record between validated clean Runtime return
and queue settlement. The record binds the original goal/session/cumulative progress/grants, producer
epoch/PID/generation/node, known usage and parent policy. A newer fenced owner can atomically observe
and settle it without running a tool; pending-record removal, usage/counter settlement and lifecycle
publication share the same queue commit. Original wait time and cumulative authority are preserved.
Missing/mismatched records and accounting faults do not silently admit another invocation.

Three durable queue tests cover record reload, new-generation observation, at-most-once settlement,
descriptor/policy/owner/count rejection and accounting overflow. An actual process test observes a write,
then SIGKILLs the daemon while the second inference is blocked: replacement retains the effect and
reservation, marks unknown, and makes no further provider call. The narrow live completion-persisted /
settlement-not-yet-committed kill window is not directly injected; its durable transaction state is
unit-tested and is not represented as a live fault pass.

Final unchanged-source gates: Minimum 150, Standard 316, Full 804 passed (12 ignored, threads=4),
Full build, Python 39/40 passed with one installed-Docker-image prerequisite skip. Evidence and all
intermediate checks: eval/evidence/native-goal-receipt-recovery-20261112/. validation-1 was stopped
because source changed during development; validation-2 is the complete final-source record. No paid
model calls, frozen-trial edits or regrading. Exhaustive crash recovery, registered real-model comparison,
actual multiweek goal pursuit and the full nine-axis rank objective remain open.


### 2026-11-12: actual kill in the persisted-completion/unsettled window

The previously unexercised process window is now directly tested. A metadata-only completion-staged
event provides ordinary observability; normal stdout backpressure holds the parent after durable
staging. The test checks a live Popen handle and persisted/unsettled state, SIGKILLs it, and checks the
same state again after its -9 exit. Replacement settles once and resumes the original goal/session.
The primary records show one write, three local scripted requests/45 synthetic measured tokens,
two iterations and exact request/token settlement without replenishing the original goal envelope.

Raw state, process facts, configuration, binary hash, model wire exchanges/events/output and an offline
verifier are retained at eval/evidence/native-goal-live-recovery-20261112/. Negative audit copies that
pretend settlement happened before the kill or add a duplicate effect are rejected. An initial module
import launch failure is retained and did not execute a provider call. Final source gates passed Cargo
150/316/804 (12 Full ignored, threads=4), Full build and Python 40/41 with one Docker-image prerequisite
skip. No real-model calls, grader feedback, old-trial edits or regrading occurred.

This establishes the selected process boundary only. Real-model native-owner comparison, broad fault
coverage, actual multiweek goal pursuit and all nine-axis comparative rank claims remain open.


### 2026-11-12: native goal transport through the shared evaluation wallet

The new evaluation-only native_queue.py submits the original objective once; it observes the product
native queue without choosing work or issuing resume prompts. Five real-CLI/local-provider cases connect
native quanta to existing campaign/per-run accounting, retain unknown reservations and stop later runs,
and preserve opaque Responses reasoning through UnixGateway and existing ResponseUpstream. A per-run
known cap does not halt other runs with remaining allowance; a campaign-wide unknown exposure does.

Evidence: eval/evidence/native-goal-wallet-20261112/. Raw profiles/commands/queue/terminal, model wire
records and exported ledger rows are retained. Existing Budget/Gateway and frozen trial definitions stay
unchanged. An initial test query of a nonexistent meta table failed and is retained; corrected tests
query the existing halted table. Evaluation regression passed 106/120 with 14 prerequisite skips;
Cargo 150/316/804 passed (12 Full ignored, threads=4), Full build and five native tests passed afterward.

The prices/input bound/usage are synthetic fixtures and are not real cost or a proved live input bound.
No real-model requests were made. Native-parent private-queue isolation, real executor/auth route,
input-bound/current-price evidence, a newly registered runner/manifest and full stop/drain qualification
remain required before paid comparison. Long-goal acceptance, multiweek persistence and all nine-axis
rank/efficiency claims remain unproven; the complete objective stays open.


### native goal親の実隔離経路確認（2026-11-12）

[生記録](../eval/evidence/native-parent-isolation-20261112/)を保存。
実macOS Seatbelt内のnative親から登録socket経由でRust Docker executorを使用し、
悪意のあるbuild.rsで親queue・財布・credential socket・未登録TCPへ到達できないことを確認した。
run-1/run-2とも2試験合格。run-2は親からのcanary書込拒否とprovenance保存も追加。
これは固定providerによる基盤確認で実モデル0件。14日本試験は未登録・未開始。
[計画の実施ゲート](sustained-goal-evaluation-20261111.md)を補強し、
旧soakやこの試験を数週間のgoal遂行の証拠へ読み替えないことを明記した。


### native goalのcheckpoint静止条件を接続（2026-11-12）

従来のcheckpointは旧adapter状態のみを参照し、native親のprofileに対しては
稼働中でもその検査を通過し得た。native親では明示的な静止guardを必須にし、
親終了・登録group消滅・terminal/queue一致・専用executor静止・未決済API要求なしを
取得前後に検査する経路を追加した。不確定状態や途中変化は公開checkpointを作らない。
[検査記録](../eval/evidence/native-goal-checkpoint-20261112/)は固定providerと
実macOS/native Docker経路によるもので、モデル自身の自律性や14日遂行の証拠ではない。
独立受入と新しい有料比較runnerへの統合は引き続き必要。


### native完了申告を外部採点へ接続（2026-11-12）

[実経路と契約試験](../eval/evidence/native-goal-assessment-20261112/)を保存。
native親の停止確認済みcheckpointから既存の隔離build/受入へ進み、完了申告のterminal hashと
外部合格の両方を必要とする集計を追加した。実Rust/Docker成果はビルド可能でも業務機能がなく、
`claimed_completed`に対して外部採点は不合格となった。採点不能・静止不成立・terminal変更も
合格にせず保存し、自動再試行や採点結果のフィードバックを行わない。
固定providerによる基盤検査で実モデル0件。mockの正対照を候補成功へ数えない。
新しい実モデル比較runner・未見課題・共通環境整合・14日本試験と9観点の順位評価は引き続き未完。


### native親の新しい実モデル校正runner（2026-11-12）

既存の凍結runnerと試行は変更せず、`live_native_parent.py`を追加した。
初回投入→製品自身の継続→停止→会計drain→静止checkpoint→独立採点を接続し、
未知usageや停止不明を合格へ変換しない。[登録](../eval/evidence/native-parent-live-calibration-20261112/plan.json)は
既知課題1試行・80要求・600万tokens・保守的API換算$10・900秒の校正。
全source・runtimeと計画のpush一致を確認してから開始する。
[合成経路の検査](../eval/evidence/native-parent-runner-qualification-20261112/)と
実モデルの結果を区別する。単独校正のため他製品との順位・同条件効率・14日持続性は判定しない。


### native親の単発実モデル校正を終了（2026-11-12）

[原結果・費用・監査・次の改善](../eval/evidence/native-parent-live-calibration-20261112/conclusion.md)。
7566ebabのpush後に1回だけ実行し、goalの初回投入後は製品が同じsessionで4 iteration継続。
外部受入18/18は合格したが、モデルの最終判断は回帰検証未完了のpartialであり、親は正しく
iteration上限停止した。総合not_acceptedは変更しない。追加指示・救済・再試行・再採点なし。
67要求・1,582,660 tokens、保守的換算$0.656139、Standard/short参考$0.15065832、実請求不明。
全usage・broker・nativeの一致、未決済0、executor/broker/daemonの終了を確認した。

残り時間・iteration枠を踏まえた作業配分と自己検証の閉じ方が改善対象。完了を強制したり
上限を緩めてこの試行を成功へ変えない。既知課題1標本で比較対象も障害注入もないため、
共通環境の比較と14日本試験、9観点の上位判定は引き続き未完。


### native親の残りgoal枠をモデルへ提示（2026-11-12）

直前の校正はworker残時間をすでに渡していた一方、現在のiterationと将来の残回数は提示していなかった。
Rust親のadmission値から現在回数・将来回数・全体の残時間を渡し、Luaで残り枠と最終iterationを案内する。
数値は権限ではなく、元のadmission・終了・会計の判定は変更しない。必要な検証が未完ならpartialのまま残す。
案内はiteration/時間帯の変化や履歴からの脱落時だけ追加し、余分なbroker照会やモデル呼出しを行わない。
[機構検査](../eval/evidence/native-goal-envelope-20261112/)と実モデルへの有効性は分ける。
閉じた校正の課題・grader・予算・判定は変更しない。新しい登録比較と14日本試験、9観点の順位は未完。


### 残りgoal枠の案内をABBA比較へ登録（2026-11-12）

[新規計画](../eval/evidence/native-goal-envelope-delta-20261112/plan.json)。旧版・新版・新版・旧版で
新しく各2試行を実施し、閉じた単発校正を比較標本へ流用しない。モデル・課題・資源・実ツール環境・
graderを揃え、各$5/80要求/600万tokens、総$20/320要求/2400万tokensを固定する。
元の4 iteration/900秒は両版で維持し、candidate側だけ予算を増やさない。
[資格確認](../eval/evidence/native-goal-envelope-delta-qualification-20261112/)は実モデル0件。
計画とコードのpush一致後に一度だけ開始し、再試行・救済・可変標本数を認めない。
この比較が終了しても、少数既知課題の観測と一般順位・14日持続性は区別する。


### ABBA比較の不確定終了と診断記録の修正（2026-11-12）

[全原結果・予約・監査](../eval/evidence/native-goal-envelope-delta-20261112/conclusion.md)。
旧版1試行目の24番目の要求がNativeErrorとなり、usage不明を保持してcampaign停止。
23返答336,255 tokens、保守的確定分$0.125967と不明予約$1.168517。実請求額不明。
新版2回・旧版2回目は未実施で、比較は不確定。採点を実行できなかったことを機能不合格へ変換しない。
元の試行・停止・不明残高を変更せず、生記録と未採点sourceのarchiveを照合して作業コピーを整理した。

エラーの具体的kindが評価記録に残らない不足があった。以後は許可enumだけを保存し、例外本文・
credentialを出さない。並行完了時のRecordingTransportの末尾参照も各requestの記録参照へ直した。
[診断と回帰の検査](../eval/evidence/native-error-diagnostics-20261112/)は実モデル0件。
この修正は今回の原因分類やcandidate有効性を後付けで確定するものではない。

[他ハーネスの共通実行環境に向けたsource監査](common-executor-comparison-gap-20261112.md)も保存。
Piの公開operations差替え、既存OpenCode向けRust MCP経路を接続候補とし、まだqualification済みとはしない。
14日間の本試験と9観点の上位達成は未完。


### Pi公開bash toolからnative Dockerへ接続（2026-11-12）

[実装と記録](../eval/evidence/pi-native-executor-20261112/)。公開BashOperationsの差替えと
Pi CLIの明示extension読込を通し、既存Rust executorでのcargo build→別コンテナの生成binary実行を確認する。
親envを送らず、cleanup不明やtruncated出力を成功にしない。実験的macOS profileはNodeのみexecを許可し、
親file/socket/TCP・host shell/compilerの拒否とworkspace書込成功を対で検査する。
probeのcwd不一致で正対照も失敗した初期実行は保持し、entry marker付きの同条件fixtureへ修正した。
実モデル0件。これはcommon execution接続の前進であり、OpenCodeの通常tool保持・資源/出力整合・
継続比較・14日本試験と9観点の順位は未完のまま。

### OpenCode通常shellの共通executor接続

[機構記録](../eval/evidence/opencode-native-executor-20261112/verification.json)。
公開plugin APIでshellのexecuteを置換し、builtin read/editを保持したまま固定Linux imageの
cargo offline buildと別commandでbinary実行を確認した。実モデル0件、固定provider3要求。
Bun/macOSのUnix socket realpath非対応とdeclared output不一致は失敗として保持し、修正後の別検査で通過。
plugin activeを確認してからモデル要求へ進む。ホスト隔離のqualificationは未完了なので、
同条件有料比較・長期遂行・順位の証拠にはしない。14日本試験は未登録・未開始。

### OpenCodeのホスト隔離を実CLIで確認

[追加機構記録](../eval/evidence/opencode-native-isolation-20261112/verification.json)。
同一Seatbelt profileのserver/CLIでbuiltin read/patchとnative Linux build/runが通過。
実server内の7対照probeでは、親file読書き・credential socket・未登録TCP・host shell/compilerが
隔離なしでは成功し隔離下では拒否、workspace書込は成功。終了後のexecutor cleanupも確認した。
固定provider5要求・実モデル0件。前段の未qualificationを選択profileについて更新する。
共通資源・出力・継続契約を固定した有料比較と14日本試験は未実施で、優位性の結論は出さない。

### 共通executorの比較runner組立

[組立検査](../eval/evidence/common-executor-assembly-20261112/verification.json)。
実hrns/Pi/OpenCodeが同じassembly入口でnative commandを利用し、host compiler権限なしでビルド・実行した。
固定providerの3/3/5要求、実モデル0件。新runnerの登録検査も追加した。
比較自体は未登録・未開始。各80要求/6M tokens/$10・合計$30は上限案であり、正式登録ではない。
共通command出力65536設定の実CLI確認は通過。公式価格、環境説明とhashの固定が残る。既知課題・中立resume校正を
native親や数週間の証拠に混ぜず、14日本試験は未登録・未開始を維持する。

### 共通command実モデル校正の事前登録（2026-11-12）

[計画](../eval/evidence/common-native-goal-calibration-20261112/plan.json)はhrns/Pi/OpenCode各1回、
同じgpt-6-luna/low、固定Linux native executor、共通command出力65536 bytes。
各900秒/3 invocation/80要求/6M tokens/$10、全体240要求/18M tokens/$30を上限とする。
Piの検査用32K model contextを実試行へ流用せず、105万contextを明示した。
その設定とPiの全node_modules runtime treeも固定する。評価Pythonのみの変更後、142回帰検査が通過（20 skip）。
Rust製品は直前の150/316/806件成功の同一source/binaryを使用する。

公式価格snapshotを保存。Fast long-contextに10% regional upliftを掛けた保守的API換算で予約し、
各要求は全105万contextを最高入力単価で予約して8192 outputを加える。実請求額とは別表示する。
既知の開発課題と外部の中立resume校正であり、native queue親の持続性・未見課題・14日・順位の証拠にはしない。
push後のsource/runtime/環境照合を通してから起動する。旧試行は再実行・再採点しない。

00297e14をpush後、全source/runtime/環境のcheck-only照合が通過し、固定順の実モデル試行を開始した。
[開始観測](../eval/evidence/common-native-goal-calibration-20261112/startup-observation.json)でdriverの生存と
hrnsの要求・共有台帳を確認。これは途中観測であり、完遂・再開・外部採点の結果は未確定。
後続armや14日本試験の実施済み判定には使わない。凍結source・課題・予算は変更せず監視する。

[継続の途中観測](../eval/evidence/common-native-goal-calibration-20261112/continuation-observation.json)で
hrnsの2 checkpointが独立採点に合格し、候補自身のpartial/active判断で次へ継続した。
2回目への入力は中立通知のみと照合。採点結果や解法は候補へ返していない。
この観測時点では40要求883,006 tokens、確定保守的API換算$0.362382。
最終完了申告と全構成の結果は未確定で、総合合格や他製品優位、長期遂行へ読み替えない。

### hrns終了監査と途中解釈の訂正

[終了監査](../eval/evidence/common-native-goal-calibration-20261112/hrns-terminal-audit.json)。
hrnsは41要求918,671 tokens・保守的API換算$0.376735、unknown0、全3 checkpoint合格だが、
最終partial/activeのためinvocation cap停止、登録上のgoal_acceptedはfalse。再採点・救済しない。
最初の2回のdone.sourceはyieldで、期限前ポリシーによる区切りだった。
前の「候補自身のpartial判断」という記述は不正確であり、モデルが明示的にpartialを選んだ証拠とはしない。
元goal保持・中立resume・再開後の実モデル作業は観測したが、任意の終了選択とは区別する。

最終モデルは全plan項目doneとfinishを返したが、以前のold==newの拒否されたeditが
source_edit_failed_call/failed_pathsに残り、completion gateがpartialへ落としていた。
次の改善対象は、証明できる副作用なしの入力拒否と未適用の変更意図を分けること。
実変更・不明な副作用や失敗した検証のgateは保持する。現在の比較sourceは変更せず、
後続Pi/OpenCodeの試行は凍結した条件で続行する。

Piも終了し、GOAL_STATE.jsonが存在せずinvalid_or_stale_lifecycleで停止。独立採点は未実施であり、
実装自体の不合格と混同しない。10要求80,935 tokens・保守的API換算$0.039767、unknown0。
OpenCodeは候補が書いたactive/revision1から中立resumeし、最初の独立checkpointに合格した。
[途中集計](../eval/evidence/common-native-goal-calibration-20261112/comparison-interim.json)。
後者の最終結果は未確定で、現在のsource・採点・予算は変更せず続行する。

### 共通command比較の終了とno-op完了gate修正

[確定集計](../eval/evidence/common-native-goal-calibration-20261112/analysis.json)。
OpenCodeはactive→completedの2 invocationで外部2/2合格、goal accepted。
hrnsは3/3 checkpoint合格だがno-op拒否に由来する編集gateのpartialで不合格。
Piはlifecycle欠落で外部採点未実施。元の不合格・未実施・期限yieldの区別を維持する。
全81要求1,446,889 tokens、保守的API換算$0.567958、標準short-context参考$0.13112754、unknown0。
実請求額は未取得。全broker正常終了・executor cleanup確認。元記録と候補状態をtar/hash照合で保存し、
不要なworking/build領域を整理した。凍結sourceの終了時一致も保存した。

lua/tools.luaは、非空old/newが全置換で同一の拒否だけを、新たな未適用変更意図として記録しない。
ツールは従来どおり拒否し、既存の失敗は消さない。混在する変更意図、以前の編集失敗、未検証ソースはpartial。
実CLI固定応答の回帰で修正前の誤partialを再現し、修正後に正負5ケースを検査。
[開発検査](../eval/evidence/noop-completion-gate-20261112/)。最初の修正後検査は未検証ケースへの
確認促進応答をfixtureが用意しておらずexhaustした。fixtureを補って再検査し、失敗logも保存した。
有料結果は再採点せず、新しい実モデル評価での効果は未実証。14日・未見課題・一般順位は引き続き未達。

### no-op gate修正のABBA校正登録

[新計画](../eval/evidence/noop-goal-delta-20261112/plan.json)は修正前/後/後/前の新規4試行。
worker binaryだけを変え、broker/executor・課題・モデル・effort・資源・継続契約を固定する。
各900秒/3 invocation/60要求/4M tokens/$5、全体240要求/16M tokens/$20の保守的API換算上限。
課題の予算説明だけをこの枠へ合わせた別開発seedを固定し、no-op発生を指示しない。
自然なno-op拒否が発生したか、完了gateの状態、独立採点、受理されたgoal、全消費と誤完了を記録する。
機構が未発動なら効果未実施と報告し、試行を成功まで追加しない。未見課題・順位・長期の結論には使わない。
144回帰検査（20 skip）と登録条件の正負検査が通過。Rust製品は既に検証・凍結したbinaryを使う。
push後の環境・source/runtime照合を通してから起動する。旧比較結果は不合格のまま保持する。

7d035f85のpush後、source/runtime/環境のcheck-only照合が通過し、ABBA試行を開始した。
[開始観測](../eval/evidence/noop-goal-delta-20261112/startup-observation.json)でdriver生存、
最初のbaseline cellの要求と共有台帳を確認。最終結果・修正効果は未確定のまま、条件を変えず監視する。

### 終了済み比較の入力コスト内訳とABBA途中観測

[入力内訳](../eval/evidence/common-native-goal-calibration-20261112/cost-profile.json)は保存済みraw記録の読取集計。
hrnsは未cache input823,662/cached88,704/output6,305、OpenCodeは305,538/135,040/6,705。
正規化JSONによるtool schema合計は999,867対435,510 bytes、input itemsは2,954,021対1,544,207 bytes。
約197万bytesの差のうち約71%はinput items側で、定義提示だけを全差の原因とみなさない。
bytesはtokensやHTTP wire実測ではなく、元のgoal受理状態も異なるため効率順位には使わない。
[入力prefix観測](../eval/evidence/common-native-goal-calibration-20261112/input-prefix-profile.json)も保存。
これは要素一致の観測であり、providerのcache-keyやcache-hit原因を証明しない。

[静的catalog観測](../eval/evidence/common-native-goal-calibration-20261112/catalog-profile.json)では既存recipeを
実CLI --list-toolsで測り、38定義34,094 bytesから13定義13,737 bytesとなった。
表現はnative requestと異なる。goal/read_manyの初期表示も変わるので、既定化や実効tokens削減の結論は出さない。
現在のABBA条件へrecipeを加えていない。次の効率設計は、goal/plan・batch操作と権限制約を維持した定義提示、
追加の再開/観察、履歴の再送を分けて検証する。今は製品・登録sourceを変えない。

[ABBA最初のbaseline終了観測](../eval/evidence/noop-goal-delta-20261112/baseline-1-observation.json)。
37要求855,024 tokens・保守的API換算$0.337181、全3 checkpoint合格だが復旧処理未完了をpartial申告し停止。
全invocationのwholly unchanged edit拒否は0件で、このcellのno-op機構は未発動。
最初の2区切りはdeadline yield。現在は次のcandidate cellが動作中で、比較・修正効果は未確定。

### 最初のcandidate終了とgoalメタデータの独立検査

[候補1の観測](../eval/evidence/noop-goal-delta-20261112/candidate-1-observation.json)。
60要求1,386,261 tokens・保守的API換算$0.541815、外部3/3 checkpoint合格だが、
本人が未検証事項と0 testsを報告してpartial、invocation capで不受理となった。
wholly unchanged edit拒否は0件で、このcellでも対象機構は未発動。異なる失敗を修正効果へ帰属しない。
現在はcandidate2を実行中で、最終比較は未確定。

[実入力観測](../eval/evidence/goal-note-metadata-20261112/wire-observation.json)では、
長いobjectiveの後ろにあるrevision/status/outcomeがgoalリマインダーの全JSON切詰めにより欠落していた。
[独立fixture検査](../eval/evidence/goal-note-metadata-20261112/run-2/verification.json)は
frozen実CLIと保存したbaseline/candidate Lua policyを使う。元のgoal全文の完全一致保存、再開後revision/status、
有効なメタデータJSONとpartial outcomeの提示を確認した。従来4,448 bytes/メタデータ欠落に対して
候補は1,082 bytes/メタデータ保持。原文は保存したまま、固定メタデータ→短いobjective previewの順へ変える。
再現driver、policy両版、diffとstdout/stderrを保存。実モデル0件、品質・持続性・実効tokens改善の証拠ではない。

登録済みABBAが参照するexamples/goal.luaは変更していない。候補はevidence内の別policyとしてのみ検査し、
進行中試行と製品既定へ反映していない。終了後、親選択policyの回帰を加えて統合する。

### goalメタデータ候補の境界検査とABBA候補2終了

[追加fixture検査](../eval/evidence/goal-note-metadata-20261112/run-3/verification.json)では、
長いUnicode goalに加えて、制御文字を多く含む長いwaiting理由も検査した。
元goal全文と待機理由は保存時に完全一致、再開時のrevision/status/outcome/wait_secondsは
有効なJSONとして提示された。候補noteは通常1,082 bytes、待機境界2,392 bytesで4KiB以内。
従来は4,448 bytesでrevision/statusが落ちる。固定応答のみ・実モデル0件。
待機時刻のschedulerはこの検査では動かしていない。製品既定と登録済みpolicyは変更していない。

[ABBA候補2終了観測](../eval/evidence/noop-goal-delta-20261112/candidate-2-observation.json)。
53要求1,263,150 tokens・保守的API換算$0.477907。3/3 checkpoint合格だが3回ともdeadline yield、
invocation capで不受理。対象no-op拒否は全3 invocationで0件。このcellも機構未発動として保持する。
現在は最後のbaseline cellが稼働中で、全体結果・修正効果はまだ未確定。

### no-op ABBA終了とgoal案内の統合（2026-11-12）

[最終解析](../eval/evidence/noop-goal-delta-20261112/analysis.json)：baseline/candidateとも最終受入0/2。
対象の完全同一内容edit拒否は4試行すべて0件で、修正機構は未発動。改善効果は未確認とする。
最初の3試行は各3/3 checkpoint合格後invocation cap、最後のbaselineはCLI timeoutでgrader未実施。
188要求・4,208,476 tokens、保守的API換算$1.614171、標準短文脈参考$0.37131752。
未精算要求0、実請求額は不明。失敗・未評価を含むrecords/stateをarchiveし全regular fileを
原本とハッシュ照合後、使い捨てwork領域を削除した。登録済みbinaryは保持した。

全cell終了後に `examples/goal.lua` のmetadata-first案内を統合。元goal・理由全文を保存し、
案内の各文字列を制限して全体4KiB以内とする。実CLI回帰でStandard/Fullの長いUnicode goal、
待機状態、制御文字の多い理由と拡張由来metadataを確認する。実モデル比較には遡及適用していない。
この統合のモデル効果は未検証。14日実時間の自律goal遂行は未登録・未開始である。

統合後のRust検証はMinimum150・Standard317・Full808件合格（Full12件ignored）、Full build成功。
Python初回は旧登録policyを現在のsourceと一致すると仮定したtestが1件失敗（144件、20skip）。
初回ログを保持し、登録時policyを明示するfixtureと変更時拒否の検査を分離した。
旧登録manifest、runner、実行結果と採点は変更していない。
Python再検査は145件・20skipで成功。初回失敗を含む[検証記録](../eval/evidence/goal-note-integration-20261112/verification.json)を保存した。

### コンパクト一覧とgoalの併用を修正（2026-11-12）

入力コスト診断で見つかった、任意の `coding_toolset.lua` が明示導入した `goal` も隠す問題を修正した。
長文goal案内が全文取得を促しても、そのschemaがない組み合わせだった。
既定のカタログや権限は変更せず、選択済みgoalをコンパクト一覧に残す。
Standard/Full、読み込み順2通り、待機保存・中立resume・全体/コンパクト切替後の全文取得を実CLIで検査。
未選択時にgoalを導入しない検査も追加した。

修正前はschema欠落で失敗。修正後の初回fixtureは非対応の明示completed enumを使って失敗し、
既存の正常完了APIへ修正した。2回目はセッション履歴の旧result数を固定したassertで失敗したため、
本来の要件である再開後2回の全文取得・待機revision/秒数に検査対象を絞った。
いずれもログを保持。固定応答による組み合わせ検査であり、長期持続性やモデル効率の実績ではない。

最終fixtureは再開後2呼出しをcall_id別の実行receiptに照合し、両方の全文・revision・待機秒数を検査した。
全体回帰：Minimum150、Standard318、Full809（12ignored）、Python145（20skip）合格。
receipt検査を強化した後もStandard/Fullのcatalog回帰各2件とFull buildを再実行して合格。
[静的測定](../eval/evidence/compact-goal-catalog-20261112/catalogs/summary.json)：goal導入時のFullは
全体38定義34,094 bytes、コンパクト14定義14,385 bytes。Standardは26定義21,996 bytesから
13定義12,196 bytes。canonical JSON UTF-8のサイズであり、provider wireやモデルtokensではない。
実モデル呼出し0件。結果・失敗ログ・diff・[検証記録](../eval/evidence/compact-goal-catalog-20261112/verification.json)を保存。

### パッチ拒否の実測診断と新しい限定比較（2026-11-12）

[閉鎖済み試行の読取専用集計](../eval/evidence/patch-feedback-20261112/recorded-errors.json)で、
最初の3cellのpatch拒否11回を確認した。本文不一致7・行数2・不正行1・無変更1。
拒否が未完遂を起こしたという因果の証明ではない。
Lua patchの厳密照合・全hunk検査後の一回writeは維持し、失敗位置、128-byteまでのJSON引用プレビュー、
宣言/実測行数を返す。自動再試行やfuzzy適用は行わない。
実CLIのStandard/Fullで2番目のhunk失敗時も原本不変、行数の表示、不正prefix、長い制御文字行の上限を検査。
修正前の失敗と修正後合格を保持。全体回帰Minimum150・Standard319・Full810（12ignored）、
Full build、Python145（20skip）と登録検査3件が合格した。

[新manifest](../eval/evidence/patch-feedback-20261112/plan.json)はbaseline/candidate/candidate/baseline、
各60要求/4M tokens/$5・最大3invocation/900秒、総240要求/16M/$20。
既知の同じ開発課題でworkerの拒否feedbackだけを変更し、共通goal policy、モデル・採点・Linux executorを固定。
コンパクトrecipeは導入しない。原本archive・過去の採点は変更しない。
[バイナリ資格検査](../eval/evidence/patch-feedback-20261112/binary-qualification.json)は、
元c87c2dffからのproduct差分がlua/patch.luaのみ、実CLI schema差分がapply_patch descriptionのみと確認。
実モデル開始前に計画/sourceをpushしcheck-onlyを通す。効果・順位・14日持続性の結論は未取得。

ac1ae30fのpush後check-onlyが通過し、登録済み4cellを開始した。
[開始観測](../eval/evidence/patch-feedback-20261112/startup-observation.json)でdriverの実process生存と
最初のbaselineのnative-call記録を確認。結果は未確定。開始後は登録source/policy/binaryを変更しない。

### 拡張性の共通ケースを既存記録から監査（2026-11-12）

[監査結果](../eval/evidence/extension-case-audit-20261112/README.md)は新規モデル試行ではない。
共通Linux command接続を、hrnsの既存native設定、Piの公開tool override、OpenCodeの公開pluginで実装した
同日記録を横断し、公開API、実際の組立run、閉鎖済みモデル試行、登録時/終了時/現在のsource hashを照合した。
Pi/OpenCodeのclient bridgeは共通transportを各々含め131/151物理行（7,435/8,784 bytes）。
コメント/空行込みで、SDK/runtime、共通Rust service、隔離/controllerは除外する。
hrnsに追加bridge不要という観測を、実装量ゼロや拡張性1位へ読み替えない。
工数、browser-use、全エラー/中断条件、一般的な拡張性順位は未評価。
OpenCodeのread/patchは実行済みだが、全clientの全file tool保持を証明したものではない。
再現driverを新しい出力先へ実行して同一JSONを確認。稼働中比較のsource/binary/条件は変更していない。

別のread-only Pi実機確認では4 CPU・MemTotal425,116kB・既存hrns binaryを観測。
SSH既定PATHでNodeは見つからなかった。未導入/探索範囲と製品の非対応を区別する。
既存artifactはcurrent sourceや旧cache nodeとの一致を主張せず、性能曲線も未測定。
packages/services/swap/governorは変更していない。

現在のpatch比較では最初のbaselineのcheckpoint0が機能合格し継続中。
native broker入力の[途中観測](../eval/evidence/patch-feedback-20261112/metadata-observation-2.json)で
24要求のgoal状態案内を確認、最大container1,326 bytes、revision0/1を保持した。
HTTP wireサイズやprovider受信の証明、完遂への因果効果ではない。
最初のobserverはarray contentのみを扱って0行を記録したため、string形式を扱う第2観測へ修正し、
第1観測と原因メモも保持した。試行・入力・採点・予算に変更はない。

[baseline途中観測](../eval/evidence/patch-feedback-20261112/baseline-interim-1.json)では
checkpoint0/1とも機能合格、いずれもsource=yieldのpartial。3回目を継続中で最終受入は未確定。
終了した2invocationでapply_patch4回、行数不一致拒否1回を観測した。
対象機構へのbaseline側の露出はあるが、候補効果・因果・全体結果はまだ判断しない。

### 運用成果物の採点範囲を監査・次版checkerを試作（2026-11-12）

[範囲監査](../eval/evidence/operational-acceptance-20261112/README.md)では、同じ登録済みv2 graderを
既知正解oracleへ適用し、指定logとhandover.backupがなくても機能合格になることを確認した。
過去のcandidateを再採点していない。現行patch比較と閉鎖済み共通比較のgrade/reference source hashは一致。
これまでのacceptedは、正式完了claimと登録済み機能採点による受入という範囲であり、
全運用・文書要件を独立に証明したという意味にしない。結果JSONはそのまま保持する。

新しい独立prototypeは指定バックアップの復元・監査/残高一致、bounded regular artifactsを検査し、
欠落・破損・古い状態・返金損失・不正JSON・symlink/hardlink/FIFO・上限超過を拒否する。
最初の5件と追加後7件のfixtureログを保存。モデル0件、current grader/runner/sourceは不変。
prototype単体で全goal合格としない。実candidate隔離、原本STOREに依存しない復元、
返金ID再送/衝突、logの実行事実と復旧手順の評価が残る。
新しい容量上限は未来のmanifest用の案であり、旧taskへ遡及しない。

patch比較の最初のbaselineは全3checkpoint機能合格、43要求952,543 tokens、
保守的換算$0.357736、未精算0。全iterationがsource=yieldのpartialで3回上限停止・最終不受入。
[原観測](../eval/evidence/patch-feedback-20261112/baseline-1-observation.json)を保存した。
patch4回中、行数不一致1回を観測。候補版は同じdriverで稼働中、全体結果と効果は未確定。

### 指定backup復元の隔離をfixtureで検証（2026-11-12）

[独立資格検査](../eval/evidence/operational-acceptance-20261112/isolation-5/verification.json)は既知Python oracleのみ。
source観測と復元を別profileにし、復元側はnamed backupと新しい出力領域を許可、元STOREを非公開にする。
最初の検査では一般評価profileの広いmetadata許可によりsource statが成功し、失敗として保持した。
file-read*の拒否だけを根拠にmetadata拒否まで主張しない。
その後のCLI引数名・相対profile path・runtime alias不足の準備失敗も各stdout/stderr/profileで保持。
最終版は広いmetadata許可を外し、必要な祖先と明示runtime aliasへ限定した。
正当restoreが通り、対照付き6操作はsource内容/metadata/書込・backup上書き4拒否、
backup読取・fresh書込2成功。全対照成功、全entry marker、元state不変を確認。
本番Rust candidate、全output/disk上限、log意味・refund identityは未検証。
現行試験のprofile/source/採点は不変。旧7操作の安全性結果をmetadataにも一般化しない。

[最初の候補終了](../eval/evidence/patch-feedback-20261112/candidate-1-observation.json)：43要求900,063 tokens、
保守的$0.373442、未精算0、3/3機能合格だが全iteration source=yieldのpartialでinvocation cap。
baseline同様最終不受入。候補は行数不一致1・本文不一致2で新しいfeedbackを実際に返した。
露出は確認できたが、最初の1組で完遂改善はなく、tokensの差も因果効果としない。
後半2cellは同じ登録driverで継続中。

### 実トークン帰属と一時noteのcache境界を監査（2026-11-12）

[保存済み81要求の監査](../eval/evidence/common-native-goal-calibration-20261112/attribution-profile.md)は
各responseのitem/request-field帰属をinput/output/cached総数と完全照合した。JSON bytesからtokensを推定していない。
hrnsはtools178,104・その他734,262 input tokens、cached88,704は全てtools側。
OpenCodeはtools76,620・その他363,958、cachedはtools28,094・その他106,946。
Piはtools5,170・その他72,336、cached0。その他を意味的なcontext分類とは扱わない。
hrnsのkey3種類は21/17/3要求のnative invocation境界に一致、Pi/OpenCodeは各1種類。
プロセス単位keyのsourceも登録commitと一致した。ただし新世代の公式仕様ではkeyだけをcache改善策としない。

前回の最後のeligible user/tool inputまでのprefixを次要求が保持するかを可視itemで検査すると、
hrnsは0/40で、全て末尾の一時harness_noteだった。Pi9/9、OpenCode29/29は保持。
毎回末尾へ付け直すnoteが以前の暗黙cache境界を継承しない構造を確認した。
[公式cache仕様](https://developers.openai.com/api/docs/guides/prompt-caching)と整合する仮説だが、
provider内部のrendering/保存/実際のmiss原因や修正後の削減量は未実証。
stable history境界の明示等をAPI互換fixtureで先に資格検査し、有料効果測定は別登録とする。
現行比較は変更せず、両profilerの同一JSON再現とsource hashを保存した。

[候補2の終了観測](../eval/evidence/patch-feedback-20261112/candidate-2-observation.json)：
41要求878,064 tokens、保守的$0.342791、未精算0。
初回checkpointは未宣言md5 crate参照でbuild_failed、2回目CLIは300.039秒でtimeout/exit -9、未採点。
最終不受入として保持し、最終ソースを後から再採点しない。最後のbaselineは稼働中。

### パッチfeedback ABBA終了：受入改善なし（2026-11-12）

[最終解析](../eval/evidence/patch-feedback-20261112/analysis.json)はbaseline/candidate各0/2。
187要求4,204,913 tokens、保守的API換算$1.652988、標準短文脈参考$0.38033410、未精算0。
実請求額は不明。失敗・未評価を含む全cellとsource/runtime照合を保存した。

| cell | 版 | 登録済み機能検査 | 終了 | requests | tokens |
| --- | --- | --- | --- | ---: | ---: |
| 0 | baseline | 3/3合格 | invocation cap、未受入 | 43 | 952,543 |
| 1 | candidate | 3/3合格 | invocation cap、未受入 | 43 | 900,063 |
| 2 | candidate | 初回build_failed、次回未採点 | CLI timeout、未受入 | 41 | 878,064 |
| 3 | baseline | 初回不合格、後続2回合格 | invocation cap、未受入 | 60 | 1,474,243 |

patch拒否はbaseline6件（行数5・無変更1）、candidate8件（行数5・本文3）。
候補の同一path/patchによる繰り返し拒否1件も保持した。機構の露出はあるが完遂改善はない。
早期失敗cellの低い消費を効率優位としない。既知1課題・各2cellで因果/一般順位/持続性は判定しない。

driverと記録されたchild PIDのOS不在、broker exit0、各native cleanup_confirmedを確認。
元のexec handleは失われたためdriver exit codeは取得不能と明記し、成功exitを捏造しない。
代わりに全4cell結果、terminal stdout/report一致、会計照合と停止証拠を保存した。
records/state archiveの全regular fileを原本とハッシュ照合してから、使い捨てwork/run領域を削除。
登録binaryは保持し、未反映の別作業ファイルは変更しなかった。

次は、入力内容/順序・権限・元goal/履歴を保ったstable cache境界の表現を、モデル0件のAPI互換検査で検証する。
有料cache機構検査は別登録し、成否不明でも再試行を重ねない。
cache利用の費用/時間と、入力縮小・要求削減による総tokens改善は分離する。
cacheだけの成功をtoken効率・coding完遂・14日持続性へ読み替えない。

## 2026-11-12 — opt-in cache boundary transport qualification

`recipes/responses_cache.lua` と post-preparation `request_ready` hook を追加。
履歴/goal/指示を変えず、request copy の retained user/tool 境界1個だけを指定する。
Rust worker/controller と評価bridgeで既定寿命のimplicit modeを検証し、TTL/prewarm等は拒否。
未対応direct HTTP/parent-stdioは送信前拒否。既存比較の採点/記録は変更していない。

全体batchはMinimum154、Standard324、Full822合格（12 ignored）。
最終追加のCLI3件をStandard/Full各々で確認、Python147件（20 skipped）、最終Full build成功。
初期fixture失敗と既存enrollment pending観測失敗も保持。後者はテストだけをbounded read-only
観測に修正し、production権限処理は変更していない。
[検証記録](../eval/evidence/responses-cache-boundary-20261112/README.md)。
モデル呼出0件。cache hit/費用/時間/tokens/完遂改善は未測定で、14日試験も未開始のまま。

## 2026-11-12 — cache protocol実接続検査を不成立で終了

事前登録66a9efd8、ABBA4cell各2要求・最大8要求/$0.40。
baseline2要求は成功（3,144tokens、保守API換算$0.001421）。candidate初回要求がnative unknown
errorでusage不明となり停止。後続2cell未実施。未確定33,024tokens/$0.036468を予約保持し、
確定分と合わせた上限露出は$0.037889。請求額ではない。

評価器が一時broker診断を削除したため原因特定不能。unsupported field等の推測を結果にしない。
最終reportの未実施cellもcheckpointファイルには欠け、stdoutには残る。双方をそのまま保持し照合。
再試行せず終了、全記録PIDの不在とsource/binary一致を確認、作業状態はarchive全fileハッシュ照合後整理。
[全結果と欠陥](../eval/evidence/cache-boundary-probe-20261112/README.md)。
実経路のcache対応・費用/時間改善は未成立。次の有料検査の前提は診断保存と最終report保存の
offline故障注入検証。coding完遂・token効率・持続性の結果へ読み替えない。

## 2026-11-12 — cache検査の失敗記録保存をoffline修復

閉じた登録試験は変更/再実行せず、別のoffline driverでprovider failureを注入。
実Rust worker→評価Gateway→模擬upstream経由で、診断/推定予算のsocket整理前保存と、
後続未実施2cellを含む最終report保存を確認。モデル0件。初回fixtureのrequest receipt欠落に
よるFileNotFoundErrorも旧sourceとともに保持し、修正後の検証を別directoryへ記録。
既存live_pilotには両保存処理が既にあり、今回の簡易probeが脱落させていたもの。
[検証記録](../eval/evidence/cache-diagnostics-qualification-20261112/README.md)。
実API原因の特定やcache効果の証拠にはならず、有料追加検査には別の事前登録が必要。

## 2026-11-12 — named backupの取引ID保全を確認する将来採点部品

残高/audit一致だけでは返金ID消失を検出できないため、親が事前保持する取引receiptの
再送成功・無変更と、validな金額変更の拒否・無変更を復元先だけで確認する部品を追加。
receipt未提供は未検証。既存登録採点器・試験結果・旧prototypeは変更していない。
正しいoracle、集計残高を維持したまま返金IDを失うmutant、返金先変更、衝突成功偽装を確認。
元workspace全fileのhash不変。実モデル0件。

既知Python oracleで25 subprocessと6組の隔離対照を実行し、復元先のreceipt確認と
元データへのread/metadata/write拒否、backup readのみ許可を確認。
[記録](../eval/evidence/restored-history-qualification-20261112/README.md)。
未知取引の網羅・任意candidateの出力/ディスク制限・運用記録の事実確認・本試験登録は未完了。

最終Python回帰は151件・20 skippedで成功。途中の歴史的登録unit test失敗2batchを保持し、
当時inventoryの限定mockと、現行検証器が旧登録を拒否するnegative testを追加した。
実登録manifestやadmission validatorは変更していない。

## 2026-11-12 — verified checkpointからの運用採点入口

`operational_checkpoint.evaluate` を別入口として追加。verified checkpointのコピーと、
親が固定したnative binary hash・取引receiptを受け取り、名前付きbackup/ID保全を採点する。
元STORE観測と復元先の権限を分け、各commandのpolicy/stdout/stderr/PID/exit/timeoutを保存。
Rustでコンパイルしたscripted transport controlの13実subprocessを通し、元データread/metadata、
TCP、fork拒否とcheckpoint不変、hash不一致の実行前拒否、上書き拒否を確認した。
これは業務実装ではなく評価経路の固定応答control。モデル0件、過去の採点なし。

receiptのinvoiceがauditから欠けても成功コードだけで通る余地も拒否し、negative testを追加。
[全記録](../eval/evidence/operational-checkpoint-qualification-20261112/README.md)。
旧grade_checkpoint/登録済みrunnerは変更していない。親buildとのsource/binary対応付け、
機能/運用/log事実確認の合成、任意candidateのmemory/ディスクquota資格確認は残る。

最終Python回帰153件・20 skippedで成功。記録されたnative13 PIDの不在を確認。

## 2026-11-12 — 修正済み文書編集がpartialに残る製品不具合

拒否された文書/data編集もfailed pathsへ入る一方、解除条件がsource codeの変更成功に限定され、
同じ文書の修正成功後もpartialが残っていた。before fixtureで再現し、成功したdirect editの
該当pathだけを解除するようStandard/Full共通Luaを修正。別path・別失敗・未検証sourceは残す。
両tierの実CLIで4条件ずつ、計8flowを確認。権限・editの完全一致・source check条件は変更なし。
[再現と修正記録](../eval/evidence/document-repair-gate-20261112/README.md)。
モデル0件。過去の有料失敗の原因だったとは未確認で、採点/効率順位は変更しない。

最終検証: Cargo Minimum154 / Standard327 / Full824合格（Full12 ignored）を順次実行。
最終Full build成功、続けてPython153件・20 skippedで成功。

## 2026-11-12 — Pi採点不能の継続契約をarchive監査

閉じた共通native比較のPi sessionをread-only解析。13 tool calls、clean exit、異常系検証未完了の
最終報告があり、tool outputでもtest0件を確認。一方GOAL_STATE.jsonも明示書込callもなく、
登録済みcontrollerはrevisionを受け取れず停止した。過去はinvalid/ungradedのまま、採点しない。

将来比較用に任意goal_state toolを試作。明示された状態/revisionだけを既存schemaへ保存し、
{}参照ではclaimを作らない。作業選択・自動active化・自動継続・最終文からの状態推定は行わない。
Node3test、実Pi1.3.0 extension loader登録/4callback、既存strict readerとのbytes互換を確認。
[監査と資格範囲](../eval/evidence/pi-lifecycle-audit-20261112/README.md)。モデル0件。
実Pi CLI・restart・OS境界でのtool配送、および全比較clientに同等の明示状態操作を用意した
新manifest登録は未実施。旧runner/GOAL/scoreは変更していない。

## 2026-11-12 — Pi明示goal toolの実CLIと再開を資格確認

PiNativeSandboxに明示goal_state_tool=Trueのみの追加を用意（既定false）。source2fileのhashを
記録・起動前照合し、default未登録/opt-in記録/source不一致拒否/非boolean拒否をunit確認。
実Pi CLIを隔離して2process実行。固定応答5要求でactive revision1、native session再開後の
claim参照、completed revision2を保存。元goalは再送せず既定の中立通知だけ、wireにも元goal1回
と過去tool出力を確認。厳格reader両revision合格、使用量不明0。モデル0件・模擬usageのみ。
[記録](../eval/evidence/pi-goal-cli-qualification-20261112/README.md)。

native command extensionもロードするが今回はcommand0件で、同一runでの実Docker作業は未検証。
過去comparison/採点は変更なし。OpenCodeを含む同等の明示状態操作、統合採点、別manifest登録と
実モデルgoal継続・14日試験は引き続き未完了。

最終Python回帰154件・20 skippedで成功。製品Rust/Luaは変更せず、モデル0件。

## 2026-11-12 — OpenCodeにも同じ明示状態処理を接続

既存登録runnerを変えず、任意pluginでPiと同じstate.mjsを呼ぶgoal_stateを公開。
公式Plugin.define/tool.transform APIを確認し、実private server/実CLI2processで5固定応答を配送。
active1→中立通知で同一session再開→{}参照→completed2。元goal再送なし、strict readerと
model-facing tool結果の両方を確認。schema/descriptionはPi記録と一致（envelopeのstrict fieldは異なる）。
[記録](../eval/evidence/opencode-goal-cli-qualification-20261112/README.md)。モデル0件。

初回readiness失敗0要求、次のdirect tool非公開2要求、output schema返却失敗5要求も残し、
最終5要求が成功。全て模擬usage、不明0。serverは明示SIGTERM exit143、記録PID全不在。
同一server上のCLI再開のみで、server再起動・実モデル自律性・quality scoreにはしない。
次の同等treatment登録・統合採点・14日本試験は引き続き未完了。

## 2026-11-12 — 同一verified buildから機能/運用採点を接続

complete_checkpoint.pyを将来用の別入口として追加。verified checkpoint copyを1回隔離buildし、
入力manifestとnative artifact SHAを記録。build後のcopyソース再検証と、両採点phase間の
source/build/binary照合を行い、既存機能stage3と運用採点を同じartifactへ結ぶ。
log事実確認は未実施と明示し、総合成功経路をまだ設けていない。旧登録grader/runnerは変更なし。

初回の公開SSL config読取許可不足2失敗を保持し既存build graderと同じ読取を追加。
最終3controlで、operationalだけ通る固定Rust fixtureの機能失敗/未確認log/総合不合格、
binary差替え・不正snapshot拒否、broken Rustのbuild失敗、build scriptのsource改変拒否を確認。
[記録](../eval/evidence/complete-checkpoint-qualification-20261112/README.md)。
Python全体157件・20 skipped成功、最後のtest記録保存のみの変更後も3control成功。モデル0件。
full acceptanceのlog reviewer、資源quota資格確認、共通live接続/新manifestと14日試験は残る。

## 2026-11-12 — native Rust正例と原子性変異で統合採点を校正

既存offline vendorのcsv/serde/serde_jsonをpinした既知Rust参照controlを追加。
同じverified build経由で機能18項目・運用7項目が通る正常系を確認し、CSV途中行を先にcommitする
source変異は機能の原子性チェックで拒否（運用の既存seedは通る）。両方ともlog事実確認Noneなので
総合成功にはしない。これは公開開発controlで、モデル成績・未見評価・harness順位ではない。
[全記録](../eval/evidence/native-reference-qualification-20261112/README.md)。モデル0件。

正例/変異の実コンパイル・probe記録と元checkpoint不変を保持。FNV checksumはfixtureの偶発破損確認で
security認証/推奨ではない。root製品依存は増やさず、通常Pythonでは明示vendor条件なしならskip。
初回Python discoveryの同名module衝突も記録し、新testだけを一意名へ変更した。

最終通常Python158件・21 skippedで成功。native正例/変異は明示vendor指定で別実行済み。
各variantで機能37 command・運用25 command、記録build/運用PIDの不在を確認。

## 2026-11-12 — 親native executorに任意の要求/結果receipt

運用logの事実確認に使う親側証拠を残すため、Full executor-serveに明示record-dir/record-limitを追加。
既定無効、workspace外private新規directory、1～1000件・各2MiB。実行前attempt、実native結果と
適用policyを記録。満杯/書込失敗後は新commandを実行せず、pending/失敗を成功へ変換しない。
checkpoint RPCは親nonceを含むので除外。配送/goal/log真偽の認定はしない。

focused初回のraw/canonical alias不整合を記録して修正。実Docker2commandで成功/exit7と
streaming出力の結果一致、適用limit一致、上限後の第3command無副作用拒否、旧receipt不変を確認。
service exit0/socket削除/journal removed。モデル0件。
[記録](../eval/evidence/executor-command-receipts-20261112/README.md)。
比較値は変更なし。log reviewer、統合live登録、実モデルの効率/完遂比較と14日本試験は残る。

最終検証: Cargo Minimum154/Standard327/Full826（12 ignored）、Full build、Python158件・21 skipped成功。

## 2026-11-12 — 事実確認reviewの入力/引用/証拠bindingと総合gate

log_review.pyを追加。独立文章判定器そのものではなく、親が選ぶreviewerの入出力契約。
checkpoint/log/receipt全選択集合/policyのdigestを結び、実引用・既知receipt参照・全criterion・
supported/contradicted/unverifiableを検証。pending/欠落/link/途中変更や弱いtask policyは拒否。
complete_checkpoint v2では機能/運用/外部reviewの全合格時だけ総合成功とし、未設定/確認不能は成功にしない。
固定task項目は照合・実施検証と件数・復旧手順・残課題とlog全体の正確さ。旧登録採点は変更なし。

実native2receiptを使う3protocol testと、実Rust正例/原子性変異を通したcallback接続を確認。
後者は意図的に別fixtureのreceiptなのでnegative stubが全4項目を確認不能とし、総合不合格を保持。
これをsemantic judgeの精度や独立性の証拠にしない。hashは入力一致でありreceipt真正性/同一run関連付けは親の責務。
[記録](../eval/evidence/factual-review-protocol-20261112/README.md)。モデル0件。
最終Python162件・21 skipped成功、明示vendorのnative controlも別実行で成功。
reviewerの正誤/欠測校正・source/モデル/予算の事前登録、統合live/未見比較、14日goal試験は残る。


2026-11-12: ログ判定モデルの登録済み20件・各1回試験を完了。gpt-6-luna/lowは
報告単位12/20、基準単位30/44一致、形式不適合1件、誤った基準支持6件で校正不合格。
報告全体の誤合格0件でも、誤った理由での棄却を含むため完了判定器には採用しない。
機能評価の別fixtureと運用ストアを混同した理由文を保存。固定ラベル・プロンプトは変更せず、再試行なし。
20要求532004tokens、保守的API換算$0.243931（通常短文脈参考$0.056463）、請求不明、使用量不明0。
最初のCLI引数漏れは要求前失敗として別保存し、修正版を再登録・pushしてから開始した。
[閉じた試験記録](../eval/evidence/factual-review-model-calibration-20261112/conclusion.md)。
これは評価器の成績であり、9軸の新しいハーネス比較成績ではない。未見・freshness校正、3者比較、14日goal継続は残る。


2026-11-12: 同一8ログの元証拠/フェーズ・ストア索引付き証拠を、同モデル・同プロンプトで交互順に各1回比較。
完全一致は1/8対0/8、基準一致21/32対12/32、形式不合格0対3、報告全体の誤合格0対1。
索引付きはtokens16.97%増。増加25%以内という費用条件だけでは採用せず、事前の複合基準で不合格。
16要求1114912tokens、保守的API換算$0.504331、通常短文脈参考$0.116048、請求不明、使用量不明0。
共通runnerに厳密なcall時間がなく、予定した補助的latency計測は欠測として保持。再構成・改善主張なし。
[閉じた対比較](../eval/evidence/reviewer-index-delta-20261112/conclusion.md)。旧試験を対照群へ流用せず、ラベル変更・再試行なし。
索引・判定器は未採用。9軸のハーネス比較と14日goal試験は未完のまま。


2026-11-12: 明示goalツール・コマンド証跡・同一build機能/運用評価を登録した新3者比較は、hrns途中で確認不能終了。
Docker作成応答を確認できずjournalがpending/creating、executor exit1・cleanup未確認となり、Pi/OpenCodeは未実施。
CLIはpartial/activeを保存してexit0だが、goal読取り前のquiescence guardが停止させたため、状態schema自体の不正は未立証。
checkpoint/採点0件。27要求344201tokens、保守的API換算$0.145728、通常短文脈参考$0.033575、使用量不明0。
対象containerは事後inspectで不在だが、作成未応答intentの解消証拠とは扱わず、journal・stage・workを保持。
作成時詳細diagnosticはscratch消失で不明。次はdiagnostic保持の製品修正とqualificationが必要。再試行・事後採点なし。
[閉じた確認不能試験](../eval/evidence/common-composite-goal-20261112/conclusion.md)。9軸比較・14日goalは未完。


2026-11-12: 修正版で新規workspace・同一image/resource設定の既知コマンド1件だけを実行。
新しい診断はDocker createの15秒timeout・stdout/stderr空を保持。daemon情報取得は成功、容量集計も15秒timeout。
これは今回のprobeの証拠であり、元比較の原因を遡って断定しない。対象不在でもpending/creatingとcleanup未確認を保持。
モデル0要求、再実行なし、実行サービスPID不在、stage/workを検証済archiveと原本の両方で保全。
将来の評価器はguard entry/正常読取り後のexit失敗をobservation_guard_unavailableとし、状態形式不正と区別して停止。
旧成績は変更せず、再試行・完了認定なし。境界11testsと全Python192tests/21skip成功。
[記録](../eval/evidence/docker-create-profile-20261112/README.md)。9軸比較と14日goalは未完。


2026-11-12: Dockerに依存しない公開runtime配布物の実測を追加。hrns releaseを同一product source02b3eb4fから
Minimum/Standard/Fullの順にoffline/lockedで再buildし、1,865,328 / 3,733,376 / 8,448,576 bytes。
PiはNodeと登録済node_modulesを含め223,052,765、OpenCode231,791,968、Codex271,011,440、Claude323,702,464 bytes。
全ファイルhashと明示root・版・policyを保存し、事後に同一性を再確認。全7版照会はnetwork/親HOMEを拒否した環境で成功しPID不在。
9 Mach-Oの静的load commandはOS参照のみ。OS/dyld cache、任意外部tool、共有broker/executor/Docker/compiler等は別範囲で未集計。
これは選択したcore-client配布物の論理byte数であり、著者source行数、物理容量、機能同等性や実行品質の順位には流用しない。
idle RSSの新測定なし。以前の5.2MiBは旧artifact。モデル0要求、Docker操作0、再起動承認待ちは継続。
[生記録と範囲](../eval/evidence/runtime-payload-20261112/README.md)。軽量性の限定的証拠は更新したが、9軸上位・14日goalは未達。


2026-11-12: 共通構成の実CLIでhrns/Pi/OpenCodeのworkspace読書き、親canaryの読取拒否、同一sessionの中立再開とactive revision1のtool結果配信、completed revision2保存を確認。
推論は全て固定応答、モデル0要求・Docker操作0・native command0。各成功caseは2起動8応答で、compaction・server再起動・長期自律・品質や速度の順位は未評価。
hrns初回fixtureはpartial終了時の既存1回nudgeを織り込まず失敗したため原記録を保持し、製品変更なしの別fixture v2で確認。Pi/OpenCodeは再実行していない。
初回hrnsの最終session未保存という欠測も保持。合計31固定応答のsynthetic walletを実費へ加算しない。
[証拠・範囲・wire検証](../eval/evidence/common-file-state-20261112/README.md)。互換性の限定的根拠を追加したが、9軸上位と14日試験は未達。


2026-11-12: 軽量性の依存コード欠測を一部補完。offline/locked Cargo metadataを3構成で順次取得し、dev-only edgeを除いた到達packageは39/78/157。
全targetを含む依存package内Rustファイルは423237/1049866/2708262 text lines。生成binding・tests/build script・空行等を含み、C/C++/Lua等は除外。
metadataのfeature統合は厳密なrelease compile単位とは異なる。本体行数や配布容量へ混ぜず、競合依存閉包が未測定のため総コード量順位は未立証のまま。
圧縮metadata・graph・各file hashと集計照合を保存。製品変更・build・モデル・Docker操作0。
[範囲と記録](../eval/evidence/dependency-source-20261112/README.md)。次はtarget別compile範囲と非Rust依存を把握してから削減対象を選び、行数だけで依存を除去しない。


2026-11-12: 依存削減候補の暗号stack統合をsourceとoffline inverse Cargo treeで検討。ringはfan明示providerとHTTP TLS、AWS-LCはJWTとlogin/S3/recovery等の直接利用があり、未使用の二重依存ではなかった。
jsonwebtokenの代替featureは別の複数暗号実装を導入し、直接call siteの除去にもならない。行数のみの除去は不採用。
[経路・source hash・採用前の検証範囲](../eval/evidence/crypto-dependency-audit-20261112/README.md)を保存。製品/lock変更0、モデル/Docker/build0。軽量性改善や順位は主張しない。


2026-11-12: Docker読取再検査でもversionのみ応答、ping/capacity各5秒timeout。再起動/変更なし、新比較は未開始。
[記録](../eval/evidence/docker-health-recheck-20261112/result.json)。独立経路として、診断保持修復後のcache protocolを別の固定1回ABBAへ登録。
上限8要求264192tokens/$0.40、旧試験の未知usageを保持し流用しない。4cell固定応答qualification成功。paid開始前commit/pushとsource照合を必須。
[新登録](../eval/evidence/cache-protocol-retained-20261112/README.md)。旧結果の再採点・coding/goal能力比較ではない。


2026-11-12: d37f7099登録のcache protocolは終了。baseline2要求3145tokens成功、candidate初回HTTP400、残2cell未実施。
診断body_parsed=true/recognized_codeなしを保持し、拒否されたrequest内の特定fieldを原因と断定しない。旧試行の原因不明も変更しない。
2要求settled $0.001444、未知1要求予約33024tokens/$0.036468を保持、合計上限曝露$0.037912。実請求/実使用量ではない。
最終reportとstdout全4cell一致、broker exit0、全記録PID不在、source/binary一致。workをfile hash照合archive後に削除。
[閉じた結果](../eval/evidence/cache-protocol-retained-20261112/conclusion.md)。optionは実endpoint未適合、既定化せずcache/トークン効率改善も未成立。再試行なし。


2026-11-12: HTTP400のprovider error.type/error.paramが診断から欠落する点を改善。親側既存per-request/latest recordへ、固定literalリスト完全一致のrecognized_type/recognized_parameterのみ追加。
未知/非文字列/入れ子path/未解析bodyはnull、自由文message/bodyは追加せず、既存分類・再試行・予約は不変。旧HTTP400の原因復元やcache対応成立とは扱わない。
機密canary入り400のbroker統合と巨大/任意値拒否の境界テスト通過。Minimum154/Standard327/Full833成功、Full12ignored、順次検査後のFull通常build成功。
関連Python21件中19成功2skip。広いPython全suiteは今回再実行せず、影響するnative upstream/gateway/予算経路のみ検査。製品依存追加0、モデル/Docker操作0。
[変更・証拠・制限](../eval/evidence/provider-http-diagnostic-20261112/README.md)。診断改善でありタスク達成率/効率順位/14日継続の改善は未実証。


2026-11-12: 現Full実CLIのrequest_ready時点で、明示goal付きcatalogを測定。Full27道具24274bytes、compact14/14385、compact+range15/15976。
goal/planとread_manyを残した候補でschema JSON bytesは34.18%減。権限は今回command非許可で、旧38道具の値と直接比較しない。API wire/tokens/費用/品質改善ではない。
保存sessionを新しいprivate workspaceへ復元したCLI再開で、両構成とも2file batch結果・元waiting goalの次要求配信とcompleted申告保存を確認。原workspace側の全sidecar復旧や長期/圧縮は未評価。
初回fixtureは.hrns権限設定ミスで起動拒否、失敗記録を保存。別v2で正しいprivate権限を与えて通過、製品境界は変更せず。
[証拠と範囲](../eval/evidence/goal-compact-catalog-20261112/README.md)。既存recipe構成のqualificationであり既定採用/有料比較は未実施。次の同条件品質比較に使う候補が具体化した。


2026-11-12: fan --max-model-calls0/--max-tokens0でもagent.run子が別経路で固定応答serverへ1要求を送る実CLI不備を再現。実モデル0要求、synthetic25tokens、summaryのdirect0とagent観測1を分離保存。
明示zeroのいずれかをagent queue受付とhost opで拒否し、child起動/agent effect intent前に止める修正。正の予算や無指定でのagentを禁止しない。
実CLI回帰でrequest0/token正、request正/token0の両方についてserver要求0・attempt0・child state/agent log/agent effect intentなしを確認し、正の対照は1子1要求成功。
Minimum154/Standard327/Full833成功、Full12ignored、3構成順次後にFull通常build成功。fan18cases通過。試験server未close警告を元logに残し、終了処理だけ修正した最終18casesは警告なし。
[再現・差分・制限](../eval/evidence/fan-agent-budget-gap-20261112/README.md)。正の予算の全子共有は未解決であり、今回を全tree支出上限や並列実行能力の順位達成とは扱わない。モデル/Docker操作0。


2026-11-12: fan --broker-socketを追加し、直接モデル呼出しとagent.run子を同じ親Unix推論受付へ接続。broker_socket設定済みFullのfanツールは自動継承。
子のmodel/socket/stdio設定を親選択値へ上書きしapi_key/api_key_fileを除去、作業領域の設定fileでなく継承pipeで渡す。Full headless -pに限定してtaskなしconfig-fdを許可し、既存タスクと非headless境界は維持。
実CLI+固定応答の原子的ledgerで、direct+childは上限2で2受理/1拒否、6並列子は2受理/4拒否、接続先不在0、Full fanツール経由1を確認。衝突設定・機密canary・別routeへfallbackしない経路も確認。
本番controller実endpointの新試験ではなくrouting qualification。global broker上限とfan個別正予算を分離し、小口財布/stdio等の非socket自動共有/子usage清算/厳密token金額予約は未解決。
最終Minimum155/Standard328/Full834成功・Full12ignored、順次検査後Full通常build成功、新4件+既存fan18件CLI成功。初期compile/test/pipe制約の失敗も保持。
[差分・全ログ・範囲](../eval/evidence/fan-shared-broker-20261112/README.md)。モデル/Docker操作0、実品質・並列speedup・効率順位・14日継続の成功は未主張。

最終レビュー追記：agent config snapshotの通常openを、既存の非blocking・通常file限定bounded readerへ統一。FIFO拒否caseを追加し、Full専用module/test変更後にFull834/通常build/新5件+既存18件を再確認して成功。先行4件の記録も保持し、最終post-review記録と区別。Minimum/Standardはそのmoduleが非compiledのため直前の155/328を維持。


2026-11-12: 新共有fan経路の実モデル接続を別登録。gpt-6-luna/low、直接1回→一致時のみFull子1回、合計最大2要求・2,101,024予約tokens・換算$4枠。
全context予約と全category最大単価で未知使用量を保守的に保持し、出力fieldのbackend強制に依存しない。候補はprivate HOME・Unix budget socket以外のnetwork拒否、親のみ認証保持。
固定応答qualification3成功。初回出力権限と2回目結果参照先のdriver不備も原記録保存。実モデルは計画commit/pushと照合後に固定1回のみ。
[登録と範囲](../eval/evidence/fan-broker-model-probe-20261112/README.md)。coding品質・並列speedup・goal持続性の比較ではない。


2026-11-12: c717da9e登録の共有fan実モデルprotocolを固定1回実施して終了。直接DIRECT_READYとFull子CHILD_READYの一致、worker/child/broker exit0、2要求1515tokens、未知0でqualification成功。
外部walletとnative brokerの2requests/1515tokens/estimated=falseが一致。全category最大単価による換算$0.002501、請求不明。予約上限$4は消費ではない。
API latency記録はdirect2742ms/child1944ms、全candidate wall6.651s。対照なし・bufferありで並列speedup/overhead差は主張しない。
全frozen source/binary一致、report/stdout一致、記録driver/worker/broker PID不在。保持working-copyの全regular-file hashをcache原本と照合後、使い捨てworkだけ削除、immutable binary維持。
[閉じた実接続結果](../eval/evidence/fan-broker-model-probe-20261112/conclusion.md)。child tool未実行、品質/効率/並列/長期goal比較や旧結果の再採点ではない。


2026-11-12: fan中断/再開で子attemptが0へ戻り、File::createがagents/0.stderrを切り詰める不備を実CLIで再現。故意に設定エラーで終了した子の診断が、未実施jobの子を再開すると空になった。red2回と前後runを保持。
子ログをattempt/pid/time名で排他的create_new、要求mode0600に変更し、返却stderr_fileを実際のpathへ束縛。旧file/結果参照を変更せず、collision時は上書きでなく失敗する。
候補の同一中断再開で診断hash一致・別path2件・private権限を確認。最終回帰は元結果の不変、未実施子のexit0、resumed1も確認。power-loss/fsync耐久性や全crash窓の試験ではない。
Minimum155/Standard328/Full834成功、Full12ignored、順次検査後Full通常build成功。fan19件と共有broker5件成功。test強化後は対象resume1件のみ再確認。
[差分・赤緑・範囲](../eval/evidence/fan-agent-log-resume-20261112/README.md)。モデル/Docker操作0。ログ保持の製品修正であり数週間goalの成功や比較順位ではない。


2026-11-12: 14日goal準備のrecord容量前提を一段具体化。eval専用の原文分割保全libraryで合成1000件/8362786bytesを8区間へ保存し、全連番/原文SHAを再読確認。
厳密な個数/byte/列挙上限と独立manifest hash、source変更・欠落・改変・リンク/FIFO等の拒否を実装。最終12tests成功、fresh再保全のmanifest同一を確認。
[証拠](../eval/evidence/receipt-archive-capacity-20261112/README.md)。native実行1000件ではなく合成容量検査。既存live/helper/grader制限と全scoreは不変、部分pageを全log採点に使わない。
製品Rust変更0でCargo再実行なし、モデル/Docker/実command0。guard接続・epoch・課題量・採点・14日予算の本登録は依然必要。


2026-11-12: 分割証跡のguarded observationをeval専用APIとして追加。guard内のready前後確認と全archive検証を実施し、解放成功後だけ観測associationを発行。
解放失敗でraw manifestが残るcaseもfailedとし、正しい失敗association hashを与えてもreaderは拒否。actual owned writer groupの停止/再開と静止中heartbeat保持を確認し、fixture executor/receipt sourceと区別して保存。
[証拠](../eval/evidence/receipt-observation-guard-20261112/README.md)。16tests成功、親writer PID不在、モデル/native command/Docker0、製品Rust変更0。
現在のlive/helper/採点には未接続で、record128上限・whole-log coverage契約・全scoreは不変。scope label/hashを認証・実操作・goal成功の証明とは扱わない。


2026-11-12: 分割保全を実native producerで検査。default記録128を維持したまま、eval専用extended_v1 profileで明示129（最大1000）を許可。
実Rust serviceがFIFO preflightで拒否した129要求のreceiptを2区間へ観測保全。backend/作業command/model0。全raw SHA一致、service exit0/cleanup/socket/PID不在を確認。
[証拠](../eval/evidence/native-receipt-observation-20261112/README.md)。native2tests成功、Python208件中187成功21skip、Rust製品変更0でCargo再実行なし。
失敗証跡の実producer連携であり、129 command遂行やgoal持続性の成功ではない。effect上限/旧採点/既存live登録と全scoreは変更せず、14日試験も未登録・未開始。

### 2026-11-12: native goal additional information

Full now accepts bounded parent information for an existing active/waiting goal via
`queue DIR note JOB FILE` and `/queue-note JOB TEXT`. Notes do not replace the original
objective or reset usage/deadline/authority. One note is bound to each continuation's
completion record; late arrivals remain pending, rather than invalidating a running
receipt or silently disappearing under an earlier completion claim. Unknown execution
remains unknown without automatic replay. Cancellation and blocked claims still stop.

Native scripted HTTP and actual PTY controls wake a 120-second waiting goal within
18 seconds, preserve the same objective/session, settle exactly two requests/30 synthetic
tokens and reject duplicate delivery. These are product mechanism controls, not real-model
quality/efficiency scores or 14-day evidence. Nine-axis rankings remain unchanged.
Evidence: `eval/evidence/native-goal-notes-20261112/`.

2026-11-12: [後発イベント共通配送](../eval/evidence/common-goal-event-20261112/README.md)を実hrns/Pi/OpenCode CLIと固定応答30件で確認。
同一session・原goal1回・後発情報1回・実file read/write・revision 1→2を原通信から再検証。共通外部評価器の継続経路でありnative親の同等性や実モデル判断を証明しない。
実モデル/command/Docker0、14日試験と9軸順位は未達。次の短期校正で後発情報を投入するtransport前提を具体化した。

2026-11-12: [後発イベント実モデル校正](../eval/evidence/goal-event-model-calibration-20261112/conclusion.md)を登録9b62fbc3で一度実施。
hrnsは第1段階正解後に30要求を使い切り未受入。Piはfile-only違反のcommand選択と不正lifecycleにより確認不能、OpenCodeは規定停止で未実施。
全34要求397410tokens/保守的API換算USD0.655743、未知0、native帳簿一致。再試行なし。待機と終了のインターフェース改善仮説を得たが、順位・14日goalは未達。

2026-11-12: [待機選択とpartial終了の1呼出し化](../eval/evidence/goal-wait-finish-20261112/README.md)を製品goal policyに追加。
`finish=true` はwaiting時だけ許可し、coreの最後のcall/作業結果観測/終了hook/checkpoint境界を再利用する。従来選択は維持し未確定状態を明示。
Standard/Full実CLIで単一応答の待機・同一goal再開、batch順序拒否時の選択非更新、checkpoint失敗時のdone非公開を確認。
Native HTTPでは1要求待機→親情報→同一goal完了、累積2要求/合成30tokensを確認。実モデル費用/効率改善は未測定で旧失敗は変更しない。
Cargo155/330/840通過、Full12ignored、Full通常build完了。初回Fullの既存lock観測テスト失敗は保持し、初期化再試行をせず読み取りでpendingを待つtest修正後に通過。

2026-11-12: [goal policy単一ペア実モデル比較](../eval/evidence/goal-wait-policy-delta-20261112/conclusion.md)を登録9e130b59で一度実施。
同じhost/model/課題/上限で旧policyは第1段階30要求、新policyはfinish=trueを自発利用して5要求で正しい成果物とwaitingを保存した。
ただし新policyも第2段階でactive選択を繰り返し既存loop guardで停止、両条件未受入。旧checkpointのwaitingと現invocationのactiveを区別する改善課題が残る。
全45要求548039tokens/保守的API換算USD0.904287、未知0、native帳簿一致・記録PID終了。全体効率優位/14日/順位へ読み替えず再試行なし。
[Docker読み取り再確認](../eval/evidence/docker-goal-delta-recheck-20261112/README.md)もversionのみ応答、ping/容量timeout継続で再起動なし。

2026-11-12: [前回checkpointと現在invocationの表示分離](../eval/evidence/goal-invocation-view-20261112/README.md)をgoal policyへ追加。
保存済みgoal_v1は選択で変更せず、toolのcurrent_invocationとreminderでrunning/次partial選択を別表示。Standard/Full実CLIで旧claim全体の不変と正式終了後だけrevision更新を観測。
Native HTTPでもwaiting checkpoint 1とrunning表示の併存、同一goal・累積2要求/合成30tokensでcompleted 2を確認。実モデル効果は未測定、旧失敗は維持。
Minimum155/Standard331通過。Full既定並列は既存history再openのlock失敗を保存し、単体を逐次453+73、統合を既定並列315件で全target確認（計841通過/12ignored）。既定並列Fullの問題解消とは判定しない。Full通常build完了。

2026-11-13: 開発再開後、停止前のworkspace lock観測test修正を通常の3構成で順次検証。
Minimum156 / Standard332 / Full842成功、Full12ignored。Full既定並列で全targetを通過し、Full通常buildも成功。
意図的なfork前後のlock保持を別test processで観測し、owner drop後の正対照のみ既存busy errorを最大5秒待つ。
held-owner拒否・その他error・本番lock処理は不変。旧失敗と中断logも保持。
[全log・patch・範囲](../eval/evidence/workspace-lock-resume-20261113/README.md)。モデル・Docker操作なしのテスト修正であり、実行品質や長期goalの成功ではない。

2026-11-13: 新しいfile-only入力でPi→OpenCode→hrns各1回を登録15fce1e8後に実施して終了。
OpenCodeは2成果物・waiting→completedが合格。Piは2成果物合格だがcompletedにwait_secondsを付けて拒否され最終waiting、hrnsは成果物なしでwaitingへ即終了し不合格。
全22要求106330tokens/保守的API換算USD0.175455、未知0、native帳簿一致、全登録source/runtime一致を終了時に確認。実請求不明。
[閉じた結果](../eval/evidence/file-goal-comparison-20261113/conclusion.md)。失敗の低消費を効率改善へ数えず再試行なし。
その後、native goalへ現入力の仕事を済ませてから待機し観測した事実のみ記す案内を追加。初回には過去checkpointがないと明示。
外部共通goal_stateも非waiting時のwait_seconds省略を両製品同じ説明で明示し、拒否時は元claim不変と修正方法を返す。
[差分と検証](../eval/evidence/goal-guidance-20261113/README.md)：Node4、Python native7、CLI goal10成功、Full通常build成功。
待機の自動採点やモデル効果の実証ではない。9軸目標とcoding/build・多製品・実multiweek比較は継続中。

2026-11-13: 案内文変更を旧→新／新→旧の2入力instanceで登録e4295d85後に各1回比較。
旧・新とも完全合格1/2。合格した1組は新72049対旧87640tokens（-17.79%）だが一般的優位ではない。
不合格caseは両方とも初期処理を済ませた後、誤った最終残高をwrite引数に含めてcompletedを申告。待機案内だけの合格率改善は未確認。
全42要求337114tokens、保守的API換算USD0.556259、未知0、native帳簿・source/runtime一致、記録12PID不在。
[全結果](../eval/evidence/goal-guidance-delta-20261113/conclusion.md)。原文recordは全file SHA照合後にarchive保持し、再実行防止stubを残した。
次にDocker非依存の既存Mac隔離coding経路を実CLIで固定応答検査。Piは成功、OpenCodeはdriverのserver出力dir不足を保存後、別の修正版検査で成功。
hrnsは外側の評価用Seatbelt内から自前command Seatbeltを起動し拒否されたため未qualification。通常Fullのcoding不能や安全性劣位を意味せず、保護を無効化していない。
[記録・範囲・次の既存委譲API](../eval/evidence/host-coding-clients-20261113/README.md)。probe自体の実モデル要求0。全9軸と本格coding/多製品/並列資源/実multiweekの完了は未達。
