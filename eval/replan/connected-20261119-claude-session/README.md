# Claude アカウント経由の CSV 修正

HRNS の修正候補で Claude Sonnet 5.5 medium を指定して既存の CSV 課題を1回実行した。7.2秒で終了コード1、保護ファイルは一致し、作業差分は空だった。中継への3要求はすべて失敗し、最終表示は HTTP 502。使用量の報告はなかった。

登録時に経路名を claude_cli と記載したが、HRNS が実際に報告した値は claude_code だった。採点器は invalid_configuration と判定した。結果の書き換えや再試行は行わず、予算には登録枠120,000トークンを引き当てる。過去の同課題で Claude Code 本体は139/139だったが、今回の実行から性能差は判断できない。

候補の SHA-256 は 4067a77e60651c9a5020880f23532b81b90a1f98e27d3b2ba43e8f55cfdff292。ローカルの実行記録は minibench/20261119-143129/csv-record-hrns-core-1 に保持。
