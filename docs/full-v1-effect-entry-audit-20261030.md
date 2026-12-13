# Full効果入口監査（P0、2026-10-30）

基準commit: e555c4e。これは静的入口監査であり、全入口のfault injection合格を意味しない。
親Runtimeのdispatch claimはqueue path・job・任意のLeaseFenceからなる。
claimなしの通常foreground実行はこの関数では制限されず、invocationの既存権限が適用される。

| 効果入口 | 現在確認できた境界 | 残る検証・変更 |
|---|---|---|
| host.write/create_new | runtime.rsのwrite/create claimの実行前・実行後check | 途中の失効は書込取消を意味しない。結果unknownと実バイトの照合が必要 |
| host.exec | runtime.rsのexec claim、Dockerのcheck_owner、帰還後check | 任意shellの実行済み効果をrollbackできない。操作単位のID/観測を統合 |
| host.inspect_artifacts | runtime.rsのclaimとexecutor callback | container作成後/出力公開前の失効matrixを保存 |
| host.delegate | runtime.rs:823以降、supervisor.set_owner_check、supervisorのcheck_grant | 親が生きている間の確認と子の独立grantは別。既に送信した子の効果はunknown |
| host.save/event | runtime.rsの前後check | 永続化後に失効した場合のreceiptとsession整合 |
| host.complete/decide | runtime.rsの前後check | 推論を送った後の中断とusage未確定を維持。再開で予算を初期化しない |
| candidate | runtime.rsのcandidate claimとvalidation callback | grade自身の効果・終了途中も境界一覧に含める |
| queue_job/pipeline/resume/repair/harness | runtime.rs:1167–1364のclaimとQueuePublicationGuard | snapshot作成とenqueueの間で停止した残骸を安全に保持/回収 |
| queue result/intent/report | daemon.rs:update_with_guard | queue lock→coordinator lockの順序を維持。local atomic replaceをremote transactionとは呼ばない |
| browser | browser.rsのRunControl.check_owner、DOM step/HTTPS/downloadのcheck | login済み副作用やdownload後の失効をread-backと関連付ける |
| secret broker | secret_broker.rs:746/1040のpre-send、OAuth/GET retryにもcallback伝播 | checkとsendの間は非原子的。送信済みはledgerのsent_unknownに相当 |
| Docker | docker_executor.rs:626–716のcreate/start/import/command/export/commit確認 | cleanupは継続可能、新業務操作は禁止。開始済みcommandの効果確定は別 |
| SSH | ssh_deploymentの取消伝播（既存distributed-owner-design記載） | remote側の認証付き世代検証は未実装。transport cancelはremote取消の証明にならない |
| TUI followup | terminal.rsのstart記録→worker起動、user event接頭辞でwatchを消費 | 入力保存は受理の観測に使用済み。start後killはwatch保持で回復。typed ackと受理後停止の照合が不足 |

## 失敗traceとの関係

凍結済みreverse-source-findとsource-goto-lineのinterpretationが示すのは、
調査継続による予算終了と編集なしという事実。read_manyの圧縮時リセットや広いrgによる
出力切詰めは寄与し得るが、単独原因の証明ではない。新しいwork_progress_feedbackは
以後のrunで通知挿入を観測するためのもの。過去traceにイベントがないことを、
通知未発火の証拠としない。provider受理・モデル応答と関連付けて分析する。

## P1/P2への実装順

1. coreのrunとresumeをrun_startイベントで区別する。現在は同じ形で発火し、
   workflowのlocal tableがどちらも初期化される。課題世代と継続を区別せず保存すると、
   新指示に古い通知抑止を持ち越すため、先にこの境界を定義する。
2. 保存する進行状態は観測と助言を分ける。最初は固定field・bounded counterで始め、
   ファイルhash/rangeと検証の証拠は既存source gate/read_many receiptを参照する。
3. followupの受理をuser eventの文字列一致で推測しない。delivery IDをworkerへ明示的に渡し、
   session保存・重複排除を行う。一般のpromptに隠し文字列を埋める方式は採用しない。
4. 共通効果IDは上記すべての入口へ徐々に適用し、未適用入口を明示する。
   すべて適用できるまで「共通fence完成」「分散安全」と報告しない。

受入課題C1–C6/R1–R2の具体snapshot選定とgrader隔離、campaign統合は未完了。
P0の終了条件は満たしていない。実モデル推論は開始していない。

追補（P2再監査）: startだけでwatchが除外されるという初回の理解を撤回する。
`terminal.rs:saved_auto_watches` は最後にwatchedを返し、startingそのものを除外しない。
`user` eventの固定接頭辞でstartingを消費する点が今後のtyped protocolへの移行箇所。
