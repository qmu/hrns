# 他ハーネスを同じcommand環境で比較するための接続監査

> Current follow-up: the three-client common-executor model calibration has ended, with
> [all outcomes retained](../eval/evidence/common-native-goal-calibration-20261112/analysis.json).
> OpenCode was accepted, hrns unaccepted and Pi lifecycle invalid/ungraded. The historical registration
> proposals below are not pending spending authority. A [read-only extension-case audit](../eval/evidence/extension-case-audit-20261112/README.md)
> now links the public APIs, qualified cases, source hashes and limited bridge inventory. No general rank follows.


2026-11-12。Piの選択した接続・隔離条件は末尾の機構検査まで確認済み。OpenCode接続と実モデルの共同比較は未完。
以下の初期source監査と後続の実装検査は、いずれも実モデル0件。
[版とsource hash](../eval/evidence/common-executor-source-audit-20261112/sources.json)。
source監査中に稼働していたABBAのコード・課題・モデル・予算は変更していない（その比較は別記録で不確定終了）。

## インストール済みPi 1.3.0

`@earendil-works/pi-coding-agent` の公開 `BashOperations.exec(command,cwd,options)` は
`onData`、AbortSignal、timeout、envを受け、exitCodeを返す。`createBashTool` のoperations引数で
backendを差し替えられる。出荷例 `examples/extensions/ssh.ts` がこの経路を実際に使用し、
`tool-override.ts` が同名registerToolによるbuiltin置換を示している。単なるspawnHookで
host shellを起動する案は、Linux実行環境を揃えることにはならない。

候補は、標準bash toolの書式・出力整形を保ち、execだけをnative executorのUnix frameへ送る
評価用extension。許可workspace内のcwdを安全に相対化し、shell文字列はcontainerのshに渡す。
親のcredential/envを送らず、timeoutは共通の45秒以下、出力上限も固定する。
キャンセル時はclient切断がnative serviceを終了させ得るため、cleanup receiptがない結果を
成功や再実行可能へ変換しない。envを暗黙継承しないことと、host compilerへの迂回拒否を検査する。

## opencodeと既存Rust MCP

hrnsには既存の `mcp --allow-exec` とexecutor_socket経路があり、
`eval/test_native_executor_server.py::test_sandboxed_native_mcp_executes_via_native_socket` は
macOS隔離内のRust MCPからnative Dockerへの書込を検査している。
既存 `eval/native_client_config.py` はそのMCPをOpenCodeへ登録する。新しいPython command runtimeは不要。

ただし既存設定は全builtinをdenyしMCP toolだけをallowする **restricted common MCP track** で、
通常のOpenCode全体の評価と同一ではない。通常toolを保ったままcommandだけ共通環境へ送る構成と、
共通tool trackを区別する。Piだけがhost shell、hrnsだけがDockerという既存の非対称性を残して
同条件の速度・token効率順位を出さない。

## 有料比較前に必要なqualification

- 実CLI・固定providerで同じcargo offline buildと別commandでのbinary実行を行い、GNU tarによる
  artifact/mtimeの継承、同じcompiler/image/CPU/RAM/networkなし/容量上限を確認する。
- 親wallet・credential file/socketへの到達拒否と、正当read/edit/buildの成功を対で検査する。
  Pi/opencode側からhost shell/compilerへの迂回が可能なら条件整合は未達とする。
- timeout・キャンセル・切断・失敗・usage不明の記録、executor停止とsocket消滅を確認する。
- native継続と外部の中立resume補助は分け、controllerから次の作業や採点結果を与えない。
- これらの実体・hashと新しい課題/予算/実行順を登録してから有料比較へ進む。

これは接続候補のsource根拠であり、比較環境の整合や上位判定の証明ではない。

## Pi接続の実装と機構確認（2026-11-12）

`eval/sustained_goal/pi_native/extension.ts` は公開bash toolのoperationsを既存Rust executorのUnix protocolへ接続する。
Nodeはhost commandを起動せず、親envもwireへ送らない。cwdは登録workspace内に限定し、
command/response長・timeout・出力を制限する。cleanup未確認、途中frame、timeout、truncated出力は成功へ変換しない。

`pi_native_isolation.py` は評価用macOS profileで、Pi CLIを登録Nodeから直接起動する。
実行可能なprogramはそのNodeだけで、runtime package・extension・configはread-only、
書込先はworkspaceとprivate client状態、通信先は登録Gatewayとexecutorだけとする。

[機構記録](../eval/evidence/pi-native-executor-20261112/)では実Pi CLIと固定providerでcargo offline build→
別コンテナでのbinary実行を確認した。public API呼出しでも同じ操作を行い、CLIの再buildで
artifactのmtimeが保持されることを確認。合成env・親file/socket・未登録TCPの不達、host shell/compilerの
拒否と正常workspace書込を対で検査した。各probeのentry markerも確認する。
初期probeのcwd不一致による正対照失敗は保存し、安全性の成功へ数えない。

これは選択したmacOS/Pi版/imageとprobeのqualificationで、一般的なsandbox認定や
実モデル品質・長期持続性・他ハーネス順位ではない。OpenCodeの通常toolを保った接続と
同じ資源・出力上限・継続契約の統合、新しい凍結比較はまだ残る。

## OpenCode通常toolを保った接続（2026-11-12）

`opencode_native/index.ts` はOpenCode 2.2.6の公開tool transformでshellのexecuteだけを置換する。
read/edit等のbuiltinは保持する。native executorと同じLinux imageでcargo offline buildし、
別commandで生成binaryを実行したmarkerが次のモデル入力へ届くことを実CLIで確認した。
[記録](../eval/evidence/opencode-native-executor-20261112/verification.json)。固定provider3要求、実モデル0件。

最初の検査はplugin起動失敗のままhost shellへ進んだため不合格として保存した。
後続ではAPIのplugin一覧をbounded pollし、対象がactiveでなければモデル要求前に停止する。
Bun/macOSのsocket realpath非対応はcanonical parent + symlink leaf拒否で修正した。
shellのdeclared output schema不一致も失敗として保存し、出力契約を修正した別検査で通過した。
timeout/truncation/cleanup不明は成功にしない。background実行は未対応として拒否する。

**ホストfile/process/network隔離はまだ未qualification**。したがって同条件有料比較の開始gateは未通過。
この接続成功から品質・安全性の競合優位、トークン効率、長期持続性を推定しない。

## OpenCodeホスト隔離のqualification（2026-11-12）

`opencode_native_isolation.py` はserver・CLIを同一のSeatbelt profileで実行する。
process-execは登録OpenCode binaryだけ、書込はworkspaceとprivate clientのruntime領域、
通信は登録Gateway・private server・executor socketだけに限定する。親wallet・評価記録・設定・
拡張コードは書込領域へ含めない。Bun resolverに必要な拡張ディレクトリの読取と、
socket親ディレクトリの**literal**読取を追加し、その子の親ファイルへの到達拒否も確認した。

[新しい機構記録](../eval/evidence/opencode-native-isolation-20261112/verification.json)では
公開pluginで実server内へ診断probeを入れ、同一probeを隔離なし／隔離ありで対にした。
親file read/write、credential Unix socket、未登録TCP、host shell、host compilerの6操作は
隔離なしで成功し隔離下で拒否。各probeのenteredと、隔離下workspace書込の成功を確認した。
実CLIのbuiltin read・patch、native Linux cargo offline build→別commandでbinary実行も成功。
Docker内でも親env/file/socket/TCPが使えないことを生成binaryで検査した。
固定provider5要求、実モデル0件。全process停止後のnative cleanup receiptも保存した。

初期のplugin一覧の未確定形、Bun resolverのdirectory読取不足、socket親のliteral読取不足は
失敗として保存した。今回のprofileとprobeの機構確認が通ったことを示すもので、
包括的sandbox保証ではない。前節のホスト隔離未確認はこの選択構成について更新する。
3製品の共通資源・出力上限・継続契約を統合した新しい実モデル登録、未見課題、14日本試験は残る。

## 比較runnerへの組立経路（2026-11-12）

`common_executor_clients.attach` を実CLI資格検査と新しい `live_common_goal.py` の共通入口にした。
Piは公開extension付きNode起動、OpenCodeは公開pluginのactive確認後にprivate serverへ接続、
hrnsはnative budget/executor socketだけを持つ `CommonWorkerSandbox` を使う。
旧runnerは既定経路を保ち、新しい明示オプションだけが全armにnative executorを作る。
共通経路では候補へのhost Cargo/compiler/SDK権限を追加しない。

[組立検査](../eval/evidence/common-executor-assembly-20261112/verification.json)では実hrns/Pi/OpenCodeを
この入口で動かし、固定providerの3/3/5要求でビルド・実行を確認した。Piはpublic API直接検査も含む。
OpenCodeの標準read/patchと対照付き隔離検査も同じ組立経路で通過。実モデル0件。
新しい入口の登録検査は順序、試行数、予算、課題、ソース・runtime一覧、push済み状態を検査する。
未登録・未実行であり、実モデルを通したrunner全体の成功を意味しない。

次の登録案は3構成各1回、各80要求/6M tokens/$10、合計240要求/18M tokens/$30。
command出力枠はhrns既定のexecutor request上限に合わせ65536 bytes/streamとし、
製品固有の後段の出力処理は保持して記録する。初期の単体資格検査のPi/OpenCode設定8192 bytesと
混同しない。今回の最終組立検査は3製品とも共通上限65536で通過した。
登録時には公式価格・予約根拠、環境説明、全hashを揃える。

この経路は既知の開発課題と候補判断に基づく中立resumeの校正。native queue親そのものの比較、
未見課題・途中要件・障害を含む14日遂行は別途必要で、旧結果の再試行・再採点はしない。
