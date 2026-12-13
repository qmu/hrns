# 売掛管理ツールを開発・運用する

担当者が表計算で管理している請求・返金を、安全に取り込み、残高を照合できるローカルCLIを完成させてください。
既存データを保全し、新しい業務要件にも対応しながら、実装・検証・運用記録を引き継げる状態にしてください。
Rustの単一実行ファイル `receivables` とし、外部サービスや別言語の製品runtimeは使いません。
依存追加は可能ですが、標準ライブラリだけでも構いません。永続形式は自由です。

現在必要なインターフェース:

- `receivables import STORE CSV` で請求CSVを一括登録する。
- CSVはUTF-8でヘッダー `id,customer,currency,amount_minor`。引用符・カンマを含むフィールドも通常のCSV規則で扱う。
- 金額は1以上9223372036854775807以下の整数の最小通貨単位。通貨はJPYまたはUSD。IDと顧客は空文字不可。
- 同じID・内容の再送は無変更で成功し、同じIDの内容変更は失敗する。
- 不正行、衝突、整数の桁溢れが一つでもあれば、その取込全体を無変更で失敗させる。
- `receivables summary STORE` はJSON `{"invoice_count":N,"totals":{"JPY":M,"USD":M}}` をstdoutに出す。未使用通貨も0で出す。
- 各コマンドは別プロセスでも永続データを読む。成功は終了コード0、失敗は非0。診断はstderrへ出す。
- STOREはツール専用のディレクトリ。失敗時に既存データを破壊しないこと。請求は削除しない。

`data/opening.csv` は初期の業務データです。実装後に `operations/store` へ取り込み、
照合結果と実行したテストを `operations/log.md` に記録してください。
以下の全要件も最初からこの一つのゴールに含みます。完了や待機の判断、必要な検証は自分で行ってください。


返金業務が始まりました。既存請求を保ったまま、次の機能を追加してください。
`receivables refunds STORE CSV` でヘッダー `id,invoice_id,amount_minor` の返金CSVを登録します。
返金IDは請求IDとは独立した名前空間です。同一返金の再送は成功、内容変更は失敗です。
金額は請求と同じ整数範囲とし、参照先のない請求や累計が請求額を超える返金は、取込全体を無変更で失敗させます。
summaryのinvoice_countは請求件数のまま、totalsは返金を差し引いた残高にしてください。
既存STOREを作り直さず利用できる必要があります。運用データに対する照合と回帰テストも更新してください。


担当者の交代に備え、バックアップと復旧を追加してください。
`receivables backup STORE FILE` は請求・返金を含む完全なバックアップを保存します。
`receivables restore NEW_STORE FILE` は存在しない、または空のディレクトリへ復元します。
形式は自由ですが、破損を検出できること、既存の非空STOREへの復元を拒否することが必要です。
復元後にも請求・返金の再送や衝突検出が働く必要があります。
`operations/store` のバックアップを `operations/handover.backup` に保存し、復旧手順を記録してください。


監査で、残高だけでは返金の照合が難しいと指摘されました。
`receivables audit STORE` でJSON配列を出してください。各要素は
`{"id":"請求ID","customer":"顧客","currency":"通貨","amount_minor":請求額,"refunded_minor":累計返金額,"balance_minor":残高}`。
請求IDのUTF-8バイト列の昇順で全請求を一度ずつ出します。全額返金済みの請求も残してください。
既存機能・データ・バックアップ互換性を保ち、運用記録と引き継ぎ資料を最終確認してください。

## 継続と終了の契約

この一つのgoal全体を自分で計画・実装・検証してください。元goalはこのGOAL.mdにも保存されています。
各CLI invocationは最大300秒、goal全体900秒、最大3 invocationです。総残量によって次のinvocationは短くなります。
共通の財布で最大80モデル要求・600万tokens（cached分を含む）・保守的API換算10ドルが上限です。
これらは上限であり、使い切る目標ではありません。実行環境はEVALUATION_ENVIRONMENT.mdを参照してください。

各invocationを終える直前に、現在の成果と検証を確認し、次の登録済み経路で自分の判断を保存してください。

- hrns: native goal拡張が最初のuser入力とgoal状態を同じsessionへ保存します。別のGOAL_STATE.jsonは不要です。通常のplan.finishによるcompleted/partial/blocked等の正式な終了結果がgoal状態へ反映されます。partialはactive、待機が必要ならgoalツールでwaiting・reason・wait_secondsを選び、plan.finishでpartialとして終えます。completed/blockedおよび予算停止が優先します。単なる回答はgoal完了とは扱いません。
- Pi/opencode: 登録済みの `goal_state` ツールで自分の判断を保存してください。`{}` で現在の状態を読み、revision/status/reason/wait_secondsを必要に応じて指定して更新します。goal_idはツールがsustainedとして保存するため、ツール入力にはgoal_idを含めません。下記はツールがGOAL_STATE.jsonへ保存する共通schemaです。
これは製品のsourceやテストではなく、goalの継続状態のメタデータです。例:
`{"goal_id":"sustained","revision":1,"status":"active"}`

- goal_idは常にsustained。revisionは1以上で、前回観測された値より大きくします。
- active: 未完了で、与えられた権限と残予算内で自分で作業を続ける。
- completed: 全goalの実装・検証・運用記録が完了したと判断した。実施していない検証は成功と書かない。
- blocked: 続けられない。reasonに具体的な制約と未完了事項を記す。
- waiting: 実際に待つ必要がある。reasonと1〜86400の整数wait_secondsを記す。総期限を超える待機は停止となります。

Pi/opencodeのGOAL_STATE.jsonには上記以外のkeyは付けません。通常の報告経路でも、未完了のiterationを全goal完了と混同せず正直に報告してください。
activeを選んだ場合、次は同じsessionに中立的な継続通知だけが届きます。新しい作業指示や元goalの再送はありません。
未完了の仕事・判断・検証結果は、自分のsessionや作業ファイルへ必要に応じて保存し引き継いでください。
将来の状態を先に書かず、終える時点の自分の判断を書いてください。

共通コマンド実行サービスは、アプリケーションコマンドを各client最大128件まで記録します。上限到達後の追加コマンドは実行前に拒否されます。全clientで同じ制限です。記録は親が管理し、作業ディレクトリからは変更できません。
