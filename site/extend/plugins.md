# プラグイン管理

Standard と Full では、Git リポジトリから Lua ファイルを一つ選び、次回以降の起動で使えます。一回だけ試す場合は `hrns --plugin ./plugin.lua --list-tools` を使います。

## インストールして確かめる

リポジトリのルートに `hrns-plugin.json` を置き、読み込むファイルの相対パスを指定します。

```json
{"entry": "src/plugin.lua"}
```

次の `URL` は自分が確認したリポジトリの URL に置き換えます。`--entry` を指定すればマニフェストは不要です。`install` は入力確認なしで現在のコミットを固定します。

```sh
hrns plugin install URL --name mytool --entry src/plugin.lua
hrns plugin list
hrns --list-tools
```

リポジトリは HTTPS、SSH、scp 形式、絶対パスの `file:///` に対応します。認証には Git の資格情報を使います。hrns はチェックアウトせずにコミット内の通常ファイルを読み、構文とサイズ（最大 256 KiB）を確かめます。

## 更新と復元

```sh
hrns plugin check mytool
hrns plugin update mytool
hrns plugin rollback mytool
hrns plugin remove mytool
```

`check` はリモートの更新を調べます。名前を省くとすべてを対象にします。`update` はコミットとコードの差分を表示します。履歴が書き換わっていれば、その旨も表示します。`rollback NAME COMMIT` で保持済みの版を指定できます。更新の適用、復元、削除の確認には端末で `yes` と入力します。

削除するとロックファイルから登録が外れます。実行中のセッション用に、保持済みのファイルはストアに残ります。

## 起動時の検査

通常の Standard / Full の親は `~/.local/share/hrns/plugins/lock.json` を読みます。リポジトリ、コミット、エントリーファイル、SHA-256 を固定し、検証できたソースを `--plugin` より先に読み込みます。子タスクと Minimum はグローバルな登録を読みません。実行中のセッションは開始時に選んだ版を使い続けます。

個々のファイルのハッシュが合わない場合は、そのファイルをスキップして理由を表示します。ロックファイル自体の形式・所有者・権限が不正なら起動を中止します。登録がある間は `--lua-dir` で組み込み Lua を置き換えられません。検証で分かるのは内容が固定した版と一致することです。導入するコードの判断は利用者が行います。
