# 導入

macOS または Linux で、Rust 1.89 以降と C コンパイラを用意します。Lua 5.4 は実行ファイルに組み込まれるので、Lua や Python を別にインストールせずに hrns を実行できます。

## Full 版をインストールする

```sh
git clone https://github.com/qmu/hrns.git
cd hrns
sh scripts/install_full.sh
export PATH="$HOME/.local/bin:$PATH"
hrns --help
```

このスクリプトは変更のないチェックアウトから Full をビルドし、`~/.local/bin/hrns` に配置します。異なるバージョンを置き換えるときは、以前の実行ファイルを同じディレクトリの `hrns.prev` に保存します。ヘルプに `interactive interface` と表示されれば Full 版です。他のビルドの選び方は[三つの版](./editions)を参照してください。

## 接続なしでファイル操作を試す

リポジトリのルートで次を実行します。新しい作業ディレクトリに、同梱の固定応答の指示どおりにファイルが作られます。

```sh
demo=$(mktemp -d)
hrns --root "$demo" --fixture examples/offline.json -p "smoke test"
cat "$demo/hello.txt"
```

`Hello from hrns.` が表示されます。これはインストールとツール呼び出しを確かめる例です。

## 自分のプロジェクトで始める

```sh
hrns --root /path/to/project
```

`/login` で[モデルを接続](./models)して、最初の指示を入力します。会話や実行記録はその作業ディレクトリの `.hrns/` に保存されます。別の端末から会話を開き直す場合も同じ作業場所を指定します。

## 別のマシンに持ち出す

同じ OS・CPU 向けの実行ファイル、Lua の参照用ファイル、ハッシュ付きの一覧をひとまとめにするには、リポジトリで次を実行します。Python は梱包作業に使います。出力先には未使用のディレクトリ名を指定してください。

```sh
mkdir -p dist
python3 scripts/package.py --profile minimum --transport broker --output dist/minimum
```

この例では親に推論を中継する Minimum ワーカーを作ります。配布先では `bin/hrns` を実行します。

## 配布バイナリ

来歴付きの配布が利用可能になったら、レビュー済みの固定リビジョンから取得した `install.sh` を `sh install.sh` で実行できます。GitHub CLI の来歴検証機能が必要です。来歴付きのリリースがまだない場合は、ソースから Full をビルドしてください。
