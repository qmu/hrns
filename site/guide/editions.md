# 三つの版

端末で対話するには Full、無人のコーディング作業には Standard、親が指示を渡す小さなワーカーには Minimum を選べます。三つとも同じ Rust と Lua のソースからビルドします。

| 版 | 主な用途 | ソースからのビルド |
| --- | --- | --- |
| Minimum | ファイル操作とコマンド実行を行うヘッドレスの子 | `cargo build --release --locked --no-default-features` |
| Standard | CI やスクリプトからの利用。会話の圧縮と追加の Lua モジュールが使えます | `cargo build --release --locked` |
| Full | ターミナル UI、Web UI、ログイン、推論中継、キューの処理や子の配備 | `cargo build --release --locked --features full` |

## モデルへの接続

上の Minimum ビルドでは、モデルへのリクエストを親のブローカーに渡します。直接 HTTP で呼ぶには `--features http` を加えます。Standard は既定で HTTP に対応します。中継専用の Standard を作るには `--no-default-features --features standard` を指定します。

## プリセットと拡張

ビルドは使える機能の範囲を決めます。プリセットはその範囲で、実行時の上限や既定値を選びます。Full の対話起動では Full プリセットが選ばれます。ヘッドレスで Full の設定を使う場合は明示できます。

```sh
hrns --preset full --root . -p "テストの実行方法を調べてください"
hrns --preset standard --extensions +workflow,+memory --list-tools
```

通常の書き込み可能な Standard と Full で既定の拡張は `compaction` です。計画、記憶、委任などが必要なときは `--extensions +名前` で追加します。`--extensions none` は組み込みの追加モジュールを外します。モデルに渡るツールは[組み込みツール](./tools)、予算の調整は[設定ファイル](../reference/config)を参照してください。
