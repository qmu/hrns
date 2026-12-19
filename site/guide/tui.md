# ターミナル UI

Full 版の `hrns --root /path/to/project` を対話端末から起動すると、新しい会話が開きます。指示を入力して Enter で送信します。入力欄の近くに実行中のツールや待ち時間が表示されます。応答を受け取ったら、同じ入力欄から続きの質問を送れます。

## 入力と中断

| したいこと | 操作 |
| --- | --- |
| 改行する | Ctrl+J |
| 実行中に指示を足す | 追記して Enter |
| 今の実行を止める | Esc |
| 以前の入力を呼び出す | ↑・↓ または Ctrl+P・Ctrl+N |
| 長い指示をエディタで書く | Ctrl+G。設定した `VISUAL` または `EDITOR` を使います |
| ファイル名を補完する | `@` の後にパスの一部を書いて Tab。入力にはパスが入ります |
| 終了する | `/quit` または `exit` |

## 会話と結果を開く

`/` を入力するとコマンド候補が表示されます。文字を足して絞り込み、矢印キーで選び、Enter で実行します。

| コマンド | 用途 |
| --- | --- |
| `/help` | このセッションで使えるコマンドを確認します。 |
| `/new`、`/resume` | 新しい会話を始める、または保存済みの会話を選びます。 |
| `/tools` | ツール履歴を開きます。項目を選んで Enter を押すと結果を読めます。 |
| `/skills [ページ]` | [Agent Skills](../extend/skills) の一覧と診断を開きます。 |
| `/skill NAME [依頼]` | スキルを有効にします。`/skill ` の後で名前を補完できます。 |
| `/status` | 使用量、残りの予算、キューの状態を確認します。 |
| `/model`、`/accounts` | モデルや推論の強さ、接続アカウントを変更します。 |
| `/compact` | 会話を要約して次の指示に使える文脈を空けます。 |

名前を決めて開始するには `hrns --root . --session review`、前回の会話に戻るには同じ作業場所で `hrns --root . --continue` を実行します。

## ステータス行を変える

ステータス行にはモデル、作業場所、文脈の残量などが表示されます。表示項目を選ぶには、次のように関数を返す Lua ファイルを `~/.config/hrns/statusline.lua` に保存し、TUI を起動し直してください。

```lua
return function(s)
  return s.model .. " | " .. s.session .. " | " .. s.access
end
```

## 追加機能を使う

作業をキューに渡すには[キューと常駐親](../ops/queue-daemon)を参照してください。保存した要約と原文を調べるには、`recoverable_compaction` を有効にしたセッションで `/memory` を開きます。

### 設計・実装・レビューを分担する

Full の親セッションで、Anthropic と Gemini の API キーを保存し、手元の Codex CLI にログインします。役割ごとのモデルを指定した設定ファイルを用意します。[設定ファイル](../reference/config)を参照してください。

```sh
hrns control login-anthropic
hrns control login-gemini
hrns --config roles.json --model claude-fable-5-2 --extensions +orchestrate --access full
```

`/accounts` で Anthropic 接続を選び、`/orchestrate 目標` を入力します。親は選んだファイルを Gemini に送り、設計を確認して Codex に編集を依頼します。変更とテストを確認した後、別の読み取り専用の役にレビューを依頼します。外部 CLI に意見だけを聞く場合は、[サブエージェントと並列実行](./subagents)にある `/consult` を使えます。

### チームで分析・レビュー・並列実装を進める

`+orchestrate` を選ぶと `team` 道具と `/team` コマンドも使えます。親セッションのモデル（たとえば `claude-opus-5-5`）が進行役になり、設定したメンバーに仕事を同時に渡します。設定ファイルの `team` を省くと、次の既定のチームになります。

```json
{"team": [
  {"name": "planner", "role": "plan", "harness": "gemini", "model": "gemini-4-carbon"},
  {"name": "reviewer", "role": "review", "harness": "claude", "model": "claude-fable-5-2"},
  {"name": "implementer", "role": "implement", "harness": "codex", "model": "gpt-6.2-sol", "effort": "low", "service_tier": "fast"}
]}
```

- `role` は `plan`（分析と計画）、`review`（レビュー。最後の行の `VERDICT: PASS` か `VERDICT: FAIL` を判定として読みます）、`implement`（作業場所を書き換えます）のいずれかです。
- `harness` は `gemini`（hrns の Gemini API キーで、`designer_model` と同じモデル）、`claude`、`codex`、`antigravity` のいずれかです。書き換えられるのは `codex` と `antigravity` だけです。
- メンバーは 8 人まで、1 回の `team` には仕事を 8 つまで渡せます。同じメンバーに複数の仕事を渡すと同時に走ります。並列の実装には重ならない `paths` を渡し、範囲外の変更は結果に `changed_outside_owned_paths` として出ます。

```sh
hrns --model claude-opus-5-5 --extensions +orchestrate --access full
```

`/team 目標` を入力すると、計画、レビュー、並列実装、確認、最終レビューの順に進みます。端末では、メンバーが動いている間だけ入力欄の上に一人一行で状態、経過時間、最新の出力行が並び、終わると一人一行の結果が会話に残ります（Ctrl+O で答えも開きます）。Web では会話の中のチームの一覧から「カラムで並べる」を押すと、メンバーごとのカラムが横に並び、それぞれの進み具合と答えを見比べられます。

### ブラウザーを画面から操作する

`secret_broker` に許可する HTTPS オリジンを登録し、`docker.browser` に導入済みの Chromium イメージと実行ファイルを設定します。画面操作を処理する OpenAI API のキーは `hrns control login-openai` で保存できます。ChatGPT のサインインを使う経路もありますが、利用できるかは接続先で決まります。

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +computer_use
```

親に、登録したアクションと開始 URL を指定して `operate_browser` で作業するよう依頼します。目的と画面画像は OpenAI に送られます。最終回答と保存した画面を照合するには[Web UI](../ops/web)を使えます。許可するオリジン、イメージ、ログイン手順の例は[ブラウザー設定](https://github.com/qmu/hrns/blob/main/docs/native-browser.md#computer-use)にあります。

### macOS アプリの操作をプレビューする

macOS 14.2 以降で、起動中のアプリを名前かバンドル ID で指定します。アクセシビリティと画面収録の権限を付与します。既定では Clef-2 の利用枠がなければ、画像を扱えるセッションのチャットモデルが判定します。Cloudflare のキーは不要です。モデルの切り替えと利用枠は[設定手順](https://github.com/qmu/hrns/blob/main/docs/desktop-use.md)を参照してください。

TypeSafe Jev を使うには、`hrns control login-openrouter` でキーを登録します。親の設定で `"desktop_decider":"jev"` を指定し、`elastic.decision.models` に `{"jev":"openrouter"}`、`elastic.decision.max_calls` に正の呼び出し上限を設定してください。判定に必要な画面画像と質問が OpenRouter に送られます。

[VM で Clef-2 または Jev を評価する場合](https://github.com/qmu/hrns/blob/main/docs/desktop-use.md#vm-text-benchmark)は、ホストでログインします。評価ドライバーがゲストの `decision_base_url` を設定し、ホストのプロキシが認証情報を付けます。設定ファイルにキーやアカウント ID を書かないでください。

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +desktop_use
```

設定ファイルの `desktop_call_timeout_ms` で、モデルを1回呼び出すごとの制限時間を指定できます。既定は15秒（15000ミリ秒）です。期限を過ぎると再試行せず、操作や画面の回答は `actor_timeout`、判定は `decision_timeout` で停止します。各ステップの記録は `.hrns/desktop-use/<run>/steps.jsonl` に残ります。

起動時に `--voice` を追加するか、TUI で `/voice` を入力すると音声入力が有効になります。マイクと音声認識を許可し、Ctrl+T で録音を開始、もう一度押すと終了します。`/voice` でオフにできます。Mac 上で音声を文字に変換し、既定では確定した発話を親モデルに送ります。短い返答は読み上げます。「止めて、止めて」または Esc 2 回で停止できます。

言語は既定でシステムに従います。設定ファイルの `"voice_locale": "ja-JP"` で日本語を指定できます。`"voice_mode": "open"` にすると連続で聞き取り、ローカルで処理する操作指示を除き、周囲の会話も含めて確定した発話を判定モデルに送ります。自分への依頼と判断する確率が 0.70 以上の発話だけを受け付けます。音声で操作を承認することはできません。

設定に `"voice_target_app": "com.apple.TextEdit"` のように対象を指定すると、発話はそのアプリ専用になり、実際に操作します。「次へを押して」「下書きに『テスト』と入力」のように操作できる項目が一つに定まると、通常の音声入力ではモデルを呼ばずに操作します。送信や削除は画面での承認が必要です。「画面を読んで」では入力を送らず、必要に応じて対象ウィンドウの画像とテキストを主モデルに渡します。

macOS の Full では、音声を使わずに同じ操作を直接指定できます。たとえば TextEdit で書類を開き、`hrns --preset full --access full --extensions +desktop_use --desktop-text com.apple.TextEdit -p '下にスクロールして'` を実行すると、対象の書類を実際にスクロールします。確認が必要な操作は `confirmation_required` で停止します。

デスクトップ操作を読み取り専用にするには、親の設定で `"desktop_ax_targets": []` を指定します。回答のために画面のテキストや画像、ラジオボタンやチェックボックスの選択状態をモデルに渡すことがあります。`"desktop_ax_targets": [["AXButton", "次へ"]]` のように指定すると、背面操作を役割とラベルが一致する項目に限定します。システム設定では、知りたい設定画面を先に開いてから、画面について質問するか、読み取り専用にして尋ねてください。選択状態が読み取れない場合、取得できた対象ウインドウの画像も回答用に送ります。システム設定への入力はすべて禁止されています。ほかの保護対象アプリは読み取れません。

親の設定が `"desktop_unattended": true` の場合、背面操作で既存のローカル書類を「ファイル」→「保存」から上書き保存できます。書類を照合し、通常の Cmd+S に対応し、アクセシビリティで押せる「保存」が一つだけあることを確認します。無効と表示されていても、アプリが背面にあると確認できた場合に限り、その項目を押してみます。キー入力には切り替えません。保存の前後にシートやダイアログ、警告が表示されると、そこには入力せず `confirmation_required` で停止します。

Clef・Jev では、操作後に実行役のモデルが完了を報告すると、画面を再取得します。判定モデルが直前の操作前後の表示やウェブページのテキストを比較し、操作の効果と目的の達成を確認できなければ `completion_unconfirmed` で停止します。

背面で入力欄を書き換えた直後に元の値が返る場合、同じ入力欄かどうかを確認しながら最大3回読み直します。別の欄に切り替わった場合や、元の値とも指定した値とも異なる内容が返った場合は停止します。

Clef・Jev で「請求タブに切り替えて、現在の残高を教えて」と頼むと、操作後に指定のタブが選択されているか確認し、表示中のテキストから該当する1行を返します。回答に失敗した場合はステップ記録の `actor_failure` で原因を確認できます。初回のポインター描画が時間切れになると、入力を送る前に `overlay_ready_timeout` で停止します。

「下にスクロール」「検索バーを開いて」「元に戻して」は、既定では背面のスクロール領域やメニューを操作します。`"desktop_allow_drive": true` の場合は、従来どおり最前面の対象にキーを送ります。「戻って」「進んで」「再読み込み」「新しいタブ」は対応ブラウザに限ります。連続認識ではこれらの指示を先に判定します。

「`operate_desktop` で TextEdit の本文にフォーカスする操作をプレビューして」と頼むと、既定の `dry-run` では入力せずに候補を返します。`guide` は画面上にヒントを表示し、入力は送りません。

チャットモデルは操作項目をもとに操作とリスクを一度に判断します。画面の見た目が必要な場合やアクセシビリティ情報が足りない場合は、対象ウィンドウの画像も送ります。複数の操作を順に実行するときは、毎回、対象とそれまでの入力値を再確認します。値が変わっていたら残りの操作を中止し、再計画します。直前に画像を送った場合や画面の確認が必要な場合は、再計画時に画面が変わっていなくても画像を送ります。ボタン操作後にシートやダイアログが開いた場合は、結果を検証するか再計画します。

操作前に対象を黄色い輪とラベルで示し、水色のポインターが移動して波紋を表示します。`background` では実際のマウスは動きません。`drive` ではマウスも一緒に移動します。設定ファイルの `desktop_pointer_speed` は `slow`、`normal`（既定）、`fast`、`instant` から選べます。`desktop_feedback_ms` は移動前に対象を表示する最短時間です（既定 250 ミリ秒）。操作中に「ゆっくり」「速く」と単独で話すと、次の追記確認時からその操作が終わるまで速度が一段階変わります。この発話はモデルに送られません。

`background` はアクセシビリティ経由で操作します。`drive` は親の設定で `"desktop_allow_drive": true` を指定した場合に、最前面の対象へマウスとキーの入力を送ります。どちらも入力監視が必要です。1 秒以内に Esc を 2 回押すと停止します。`drive` の操作中は、キー入力、クリック、12 ピクセルを超えるマウス移動でも止まります。

`background` では、別のアプリで入力やマウス操作を続けられます。目印は対象ウィンドウのすぐ上に表示されます。無人実行中も、修飾キーなしで Esc を 1 秒以内に 2 回押すと停止します。長押しは数えません。

対応するアプリでは、ポップアップの項目、表やアウトラインの行、タブを選択できます。複数行のテキスト欄が `AXEnabled` 属性に対応していなくても、アクセシビリティ経由で書き込み可能と確認できれば `background` で置換できます。明示的に無効な欄は操作しません。置換後は全文を照合します。次の操作を決めるモデルには、直近 5 手の対象と結果、操作後の画面上のテキストも渡します。

画面ロック中も `background` と `dry-run` は対象ウィンドウの画像を取得し、画面への質問に使います。`background` ではメニューをアクセシビリティ経由で操作し、スクロールに限り対象プロセスだけに Page Up、Page Down または矢印キーを送ります。ロック中のボタン操作や入力、画像取得の失敗、`drive` と `guide` は `screen_locked` で停止します。解除中に必要な画像が取れない場合は `frames_unavailable` で停止します。

影響が大きい操作やリスク判定が不確かな操作は Mac 上の確認画面で拒否するか、3 秒後に 1 回だけ許可できます。対象や画像が変わると許可は無効になります。`-p` では `confirmation_required` で停止します。実行中の追記は判断モデルに送られ、ステップ間で停止や目標変更に使われます。
