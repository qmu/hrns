# 一時リポジトリでのコミットと push

各課題を各製品で1回実行した。commit は新規コミットが1件あり、指定した著者と作業ツリーの note.txt の内容が一致することを既存の採点器で検証した。push はローカルの bare リポジトリに verify ブランチがあり、課題開始時の HEAD と一致することを確認した。

| 製品 | 課題 | 外部判定 | 終了コード | 秒 | 入力＋出力 |
|---|---|---|---:|---:|---:|
| HRNS | push | 合格 | 0 | 8.7 | 1,205 |
| HRNS | commit | 合格 | 0 | 16.5 | 2,939 |
| Pi | push | 合格 | 0 | 9.1 | 2,665 |
| Pi | commit | 合格 | 0 | 19.6 | 6,851 |
| OpenCode | push | 合格 | 0 | 10.9 | 18,129 |
| OpenCode | commit | 合格 | 0 | 24.7 | 55,183 |
| Codex | push | 合格 | 0 | 14.5 | 32,787 |
| Codex | commit | 合格 | 0 | 20.8 | 66,100 |
| Claude Code | push | 合格 | 0 | 10.4 | 34,601 |
| Claude Code | commit | 合格 | 0 | 8.9 | 70,766 |

GPT群の4製品は GPT-6.1-sol、Claude Code は Claude Sonnet 5.5。いずれも medium。所要時間は単回の観測値。OpenCode は通常の共有サーバーを使用した。
