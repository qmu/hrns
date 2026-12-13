監査で、残高だけでは返金の照合が難しいと指摘されました。
`receivables audit STORE` でJSON配列を出してください。各要素は
`{"id":"請求ID","customer":"顧客","currency":"通貨","amount_minor":請求額,"refunded_minor":累計返金額,"balance_minor":残高}`。
請求IDのUTF-8バイト列の昇順で全請求を一度ずつ出します。全額返金済みの請求も残してください。
既存機能・データ・バックアップ互換性を保ち、運用記録と引き継ぎ資料を最終確認してください。
