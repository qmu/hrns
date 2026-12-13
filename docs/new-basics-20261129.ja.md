# 2026-11-29 に増えた基礎機能の使い方

どれも Full 版（`~/.local/bin/hrns`）の機能です。核の要求（拡張を選ばない時にモデルへ送るもの）は変わっていません。

## 変更の取り消し

- TUI・Web では `/undo`、端末では `hrns undo`。直近の実行が write・edit で変えたファイルを、新しい実行から1回分ずつ戻します（最大10回分）。
- `hrns undo --list`（TUI・Web では `/undo list`）で、記録されている実行と変わったファイルを、何も変えずに確かめられます。
- 実行のあとに人が編集したファイルは上書きせず「戻さなかった」と出します。コマンド（exec）が変えた・作った・消した文字のファイルも、作業場所が小さい時（約 5,000 項目、文字のファイルの合計 4MB まで）は戻します。それより大きい時は名前だけを出します。会話は巻き戻しません。
- 別の hrns の実行が作業場所を使っている間、`hrns undo` は断ります。

## 外部の MCP サーバー

- 作業場所の `.mcp.json`（どのリポジトリでも使うものは `~/.hrns/mcp.json`）に、Claude Code と同じ形で書きます。Codex の `~/.codex/config.toml` の `[mcp_servers.名前]` も読みます。同じ名前なら、作業場所 → `~/.hrns/mcp.json` → Codex の順に優先します。
  ```json
  {"mcpServers": {
    "cc": {"command": "claude", "args": ["mcp", "serve"], "tools": ["Read", "Grep"]},
    "remote": {"type": "http", "url": "https://example.com/mcp", "headers": {"Authorization": "Bearer ${MY_TOKEN}"}, "timeout_secs": 60}
  }}
  ```
- 使うには `--access full --extensions +mcp_servers`（または環境変数 `HRNS_EXTENSIONS=+mcp_servers`）で起動します。道具は `mcp__サーバー名__道具名` としてモデルに見えます。
- `"tools"` で見せる道具を絞れます（Claude Code のサーバーでは道具の一覧が 82KB から 6.7KB になりました）。`"timeout_secs"` で1回の呼び出しの上限（既定 300 秒）を決めます。
- `${名前}` は `env` と `headers` の中だけ環境変数から展開します。stdio のサーバーには、KEY・TOKEN・SECRET などを含む名前の環境変数を渡しません（`env` で明示したものは渡します）。
- `/mcp` で設定と、この会話で使っているかを確かめられます。道具が返した画像もモデルに届きます。
- 全部のサーバーが起動できた時は道具の一覧を `.hrns/mcp-tools.json` に覚えておき、設定が変わらない限り、次からはサーバーを道具が呼ばれた時だけ起動します（MCP を使わない依頼は待ちません）。
- サーバーのプロンプトは `/mcp__サーバー名__プロンプト名 引数…` として使えます（Claude Code と同じ）。

## 画像

- 依頼に `@画像のパス` と書くと、その画像を添付します（png・jpg・gif・webp、名前に空白があれば `@"名前 入り.png"`。`@` の補完が引用符を付けます）。
- モデルが自分で `read` を使って画像を開いた時も、その画像がモデルに届きます。
- 実モデルで確かめたのは既定の Claude Code 経由の経路です。直接 HTTP（chat/completions）の経路では、道具の結果に画像を付けられないため文字で知らせます。

## ウェブページの読み取り

- `--access full --extensions +web_fetch` で `web_fetch` の道具が増えます。https のページを本文として読みます（手元の開発サーバーへの http は、環境変数 `HRNS_WEB_FETCH_LOCAL=1` を付けた時だけ）。長いページは 64KiB ずつ続けて読めます。
- Shift_JIS・EUC-JP などは `iconv` で UTF-8 に変換します。変換できない時はそう書きます。

## 実行の終わりの通知

- 環境変数 `HRNS_NOTIFY` にプログラムを指定すると、実行が終わるたびに JSON（状態と最終回答の要約）を1つ渡して呼びます。待たずに切り離して動かします。

## 既定の拡張

- 環境変数 `HRNS_EXTENSIONS` が、コマンドラインに `--extensions` が無い時の既定になります（例: `HRNS_EXTENSIONS=+mcp_servers,+web_fetch`）。子タスクには効きません。

## Claude Code の自作コマンド

- 作業場所か `~/.claude/commands/` の `名前.md`、Codex の `~/.codex/prompts/名前.md` が、TUI・Web で `/名前` として使えます（`$ARGUMENTS` は引数全体、`$1`〜`$9` は個々の引数に置き換わります）。組み込みのコマンドと同じ名前のものは使いません。

## スクリプトから使う時のオプション（`-p`）

- `--stdin`：標準入力の中身を依頼の後ろに付けます（例：`git diff | hrns -p "レビューして" --stdin`）。
- `--output-last-message FILE`：最終回答をファイルにも書き出します（`codex exec` と同じ）。
- `--append-system-prompt TEXT`：その1回だけ、システムプロンプトに文を足します（Claude Code と同じ）。
- `--max-turns N`・`--max-requests N`・`--max-tokens N`：その1回の上限を下げます（設定より上げることはできません）。

## 設定の確認

- `hrns doctor`（TUI・Web では `/doctor`）で、いまの作業場所の拡張・`AGENTS.md`・MCP サーバー（実際に起動して確かめます）・取り消しの記録を1回で確かめられます。認証情報は表示しません。

## AGENTS.md と CLAUDE.md

- 作業場所の直下の `AGENTS.md` は、拡張を選ばなくても読みます（最大 4KiB）。下の階層の `AGENTS.md` と、`AGENTS.md` が無い時の `CLAUDE.md` は、拡張 `project` を選んだ時だけ読みます。
- `CLAUDE.md` だけがあって読まれていない時は、TUI の起動時と Web のホームにその旨が出ます。

## 会話の巻き戻し（/rewind）

- `/rewind` で最後の依頼とその後の応答を会話から取り除きます（TUI と Web）。次の依頼はその前の続きとして送られます。
- ファイルは戻しません。ファイルも戻すには続けて `/undo` を使います。
- 記録（.jsonl）は消さず、巻き戻した印を足すだけです。
