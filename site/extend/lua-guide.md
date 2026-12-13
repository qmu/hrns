# Lua API ガイド

このガイドでは、テキストファイルから単語数を数えるツールを作ります。モデルに渡すツールの定義は `hrns` に登録し、ファイルの読み取りには Rust が提供する `host` を使います。

## ツールを書く

`word_count.lua` として保存します。`path` は必須です。読み込みに失敗すると呼び出し元のモデルにツールエラーが返ります。

```lua
-- hrns-plugin: adds
assert(hrns.api_version == 1)

hrns.tool {
  name = "word_count",
  description = "Count whitespace-separated words in a text file.",
  parameters = hrns.object({
    path = { type = "string", maxLength = 4096 },
  }, { "path" }),
  run = function(args)
    local text = host.read(args.path)
    local count = 0
    for _ in text:gmatch("%S+") do count = count + 1 end
    return { path = args.path, words = count }
  end,
}
```

`hrns.object` は指定したフィールドの型や必須項目を検査します。追加のキーも受け取るので、渡された表をそのままコマンドやホストのオプションに転送せず、必要な値だけを使います。`run(args, ctx)` の `ctx.state` に追加した JSON 化可能な値はセッションの保存対象です。

## モデルを呼ばずに試す

作業用ディレクトリにプラグインと次の `fixture.json` を置きます。一つ目の応答でツールを呼び、二つ目で終了します。

```json
[
  {"role":"assistant","content":null,"tool_calls":[
    {"id":"c1","type":"function","function":{"name":"word_count","arguments":"{\"path\":\"sample.txt\"}"}}
  ]},
  {"role":"assistant","content":"Done."}
]
```

```sh
printf 'red green blue\n' > sample.txt
hrns --root . --plugin ./word_count.lua --list-tools
hrns --root . --plugin ./word_count.lua --fixture ./fixture.json --json -p "Count the words"
```

`tool_end` イベントの結果で `words` が 3 であることを確認します。最後の `Done.` は用意した応答です。新しいツールの結果を確かめるにはツールイベントを見てください。

## フックとコマンドを足す

同じファイルに次を足すと、呼び出しの終了をイベントとして記録できます。Full の端末 UI では `/count_words` を入力すると、登録した指示を送れます。

```lua
hrns.on("tool_end", function(event, state)
  if event.name == "word_count" then
    hrns.emit(state, { type = "word_count_observed", call_id = event.call_id })
  end
end)

hrns.command {
  name = "count_words",
  description = "Count the words in sample.txt.",
  prompt = "Use word_count on sample.txt and report the count.",
}
```

`hrns.on("before_tool", fn)` で実行前の確認もできます。`fn(call, state)` は許可なら `true` または `nil`、拒否なら `false` または短い理由を返します。別のプラグインは `host` を直接呼べるため、強制したい制限は起動時のアクセス設定で指定します。

## 追加と置き換えを区別する

ファイルの先頭 8 行以内に `-- hrns-plugin: adds` または `-- hrns-plugin: policy` を単独の行として書きます。`adds` は新しいツールやフックを登録するときに使います。既存の関数やツールを書き換える場合は `policy` にします。宣言がなければ警告されます。

`adds` の読み込み前後で、`host`、`hrns`、`hrns.tools`、`hrns.config` の既存の項目が比較されます。直接の項目を置き換えるとエラーになります。入れ子の表への変更まで検出する仕組みではありません。大きな結果の返し方、予算の読み方、版によって使える関数はリファレンスにまとめています。[Lua API リファレンス](./lua-reference)
