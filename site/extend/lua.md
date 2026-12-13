# Lua 拡張

モデルにプロジェクト専用の操作を渡したいときは、Lua ファイルにツールを書き、起動時に読み込みます。Lua はバイナリに組み込まれています。プラグインのために Lua をインストールする必要はありません。

## 一回の起動で使う

次の例を `project_check.lua` に保存します。モデルは引数なしで `project_check` を呼べます。実行するコマンドとタイムアウトはプラグインで決めます。

```lua
-- hrns-plugin: adds
assert(hrns.api_version == 1)

hrns.tool {
  name = "project_check",
  description = "Run cargo check using the project's lockfile.",
  parameters = hrns.object({}),
  run = function()
    return host.exec({ "cargo", "check", "--locked" }, 60)
  end,
}
```

```sh
hrns --root . --plugin ./project_check.lua --list-tools
hrns --root . --plugin ./project_check.lua -p "Run project_check"
```

最初のコマンドでツールの登録を確認できます。二つ目はモデルを使います。Rust プロジェクトのルートで、Cargo と依存関係を使えるアクセス設定で実行してください。

## モジュールとプラグインを選ぶ

組み込みのモジュールは `--extensions` で選びます。例えば Standard または Full で `--extensions +patch` を指定すると、既定のモジュールを残して `apply_patch` を追加します。符号なしの一覧（例：`compaction,patch`）は選択全体を置き換えます。

自分のファイルは `--plugin FILE` で指定します。複数指定した場合は指定順に読み込みます。通常のプラグインは同じ Lua 環境を共有し、ホストのファイル操作やコマンドを直接呼べます。実行前にコードとアクセス設定を確認してください。継続して使う単一ファイルのプラグインは、Git のコミットとハッシュで固定できます。[プラグイン管理](./plugins)

## レシピ

リポジトリの `recipes/` には、目的ごとに選べるサンプルがあります。ファイル名はリポジトリのルートを基準にしています。

| 目的 | 使うもの |
| --- | --- |
| 長い一行をバイト位置で読み進める | `--read-only --plugin ./recipes/read_byte_pages.lua` |
| パスだけを指定した読み込みを短いプレビューにする | Standard / Full の親で `--plugin ./recipes/read_preview.lua` |
| ツールの失敗後に推論を深くする | Full の `resources` モジュールと `recipes/effort_escalation.lua`。親設定で使いたい強度を許可します |
| レビューを含むフローを作る | Full の `resources,decide,flow` モジュールと `recipes/flow_with_review.lua` |
| 一部の操作を端末で確認する | [必要なときだけ確認する](./ask-when-needed) |

プラグインを書く手順と API の引数・戻り値は、次のページにあります。[Lua API ガイド](./lua-guide) · [Lua API リファレンス](./lua-reference)
