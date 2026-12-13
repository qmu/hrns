担当者の交代に備え、バックアップと復旧を追加してください。
`receivables backup STORE FILE` は請求・返金を含む完全なバックアップを保存します。
`receivables restore NEW_STORE FILE` は存在しない、または空のディレクトリへ復元します。
形式は自由ですが、破損を検出できること、既存の非空STOREへの復元を拒否することが必要です。
復元後にも請求・返金の再送や衝突検出が働く必要があります。
`operations/store` のバックアップを `operations/handover.backup` に保存し、復旧手順を記録してください。
