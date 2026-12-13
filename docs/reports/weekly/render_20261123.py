"""Japanese weekly review for 2026-11-23 from the retained W47 run records (documentation only)."""

import argparse, json, sys
from math import sin, cos, tau
from pathlib import Path
from reportlab import rl_config

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "scripts"))
rl_config.invariant = True
from render_progress_review_20261117 import Review, FONT, pdfmetrics, TTFont, load, INK, MUTED, TEAL, W, lines

p = root / "docs/reports/weekly"
runs = p / "2026-W47-runs-20261122b"
d = load(p / "2026-W47-update-20261117-ja.json")
rubric = load(p / "rubric-v1.json")
for a, n in zip(rubric["axes"], ["安全性", "実行力", "並列性", "効率性", "伸縮性", "拡張性", "互換性", "軽量性"]):
    a.update(short=n, label=n)
pdfmetrics.registerFont(TTFont(FONT, "/Library/Fonts/Arial Unicode.ttf"))
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
r = Review(str(parser.parse_args().output), d, rubric, d, "")
r.c.setTitle("hrns 開発進捗レビュー｜2026年11月23日")
PAGES = 3
BROWN, PURPLE, GREY = "#924522", "#B03A6E", "#8A99A4"


def rows(path):
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


code = {}
for name in ["pair", "ttl", "extra", "codex", "claude", "codex-frame", "claude-frame", "frame"]:
    for v in rows(runs / f"{name}-results.jsonl"):
        if v.get("status") != "unexercised":
            code[v["harness"], v["task"]] = v
for v in rows(p / "2026-W47-runs-20261123/frame-core-results.jsonl"):
    code[v["harness"], v["task"]] = v
SIX = ["ledger", "intervals", "ttl-cache", "graph-build", "csv-record", "frame-repair"]
FOUR = ["graph-build", "ledger", "ttl-cache", "frame-repair"]


def tok(v):
    return v["input_tokens"] + v["output_tokens"]


def fresh(v):
    return v["input_tokens"] - (v.get("cached_tokens") or 0) + v["output_tokens"]


summary = {}
for h in ["hrns:core", "codex", "claude"]:
    vs = [code[h, t] for t in SIX]
    summary[h] = dict(
        passed=sum(bool(v["passed"]) for v in vs), exit=sum(v["exit"] == 0 for v in vs),
        tokens=sum(map(tok, vs)), fresh=sum(map(fresh, vs)), wall=sum(v["wall_s"] for v in vs))
core4 = sum(tok(code["hrns:core", t]) for t in FOUR)
assert core4 == 69959, core4
three = ["graph-build", "ledger", "ttl-cache"]
classic3 = sum(tok(code["hrns:classic", t]) for t in three)
core3 = sum(tok(code["hrns:core", t]) for t in three)


def heading(title, sub):
    r.text(42, 53, title, 23, INK, True)
    r.text(43, 81, sub, 11, MUTED)
    r.line(42, 99, W - 42, 99)


def footer(n):
    r.line(42, 793, W - 42, 793)
    r.text(42, 815, "hrns  /  2026年11月23日  /  開発・比較レビュー  /  本レポート作成のための追加モデル要求 0", 9, MUTED)
    r.text(W - 42, 815, f"{n} / {PAGES}", 9, MUTED, align="right")
    r.c.showPage()


# ---------------------------------------------------------------- page 1
heading(
    "core が同じ4課題を 510/510、トークン19%減。既定を core に切り替え",
    "前回の11月18日版から更新。予定した実モデル比較35試行をすべて実施し、失敗・未実施も含めて記録した。",
)
r.text(44, 137, "同じ6課題での実測（hrns core・Codex・Claude Code）", 15, INK, True)
cx, cy, radius = 235, 390, 145


def xy(i, value):
    angle = tau * i / 4
    return (cx + sin(angle) * value * radius, cy - cos(angle) * value * radius)


def polygon(vals, color, width, dash=()):
    pts = [xy(i, v) for i, v in enumerate(vals)]
    for start, end in zip(pts, pts[1:] + pts[:1]):
        r.line(*start, *end, color, width, list(dash))


for step in (0.25, 0.5, 0.75, 1):
    polygon([step] * 4, "#D3DCDF", 1)
for i in range(4):
    r.line(cx, cy, *xy(i, 1), "#D3DCDF", 1)
for i, title in enumerate(["成果物合格", "総トークンの少なさ", "合計時間の短さ", "正常終了"]):
    if i in (1, 3):
        x, y = xy(i, 1.06)
        r.text(x, y + 4, title, 11, INK, True, align="left" if i == 1 else "right")
    else:
        x, y = xy(i, 1.17)
        r.text(x, y, title, 12, INK, True, align="center")
series = [("hrns:core", "hrns core", TEAL, []), ("codex", "Codex", BROWN, [6, 3]), ("claude", "Claude Code", PURPLE, [2, 2])]
for h, _, color, dash in series:
    s = summary[h]
    polygon([s["passed"] / 6, min(x["tokens"] for x in summary.values()) / s["tokens"],
             min(x["wall"] for x in summary.values()) / s["wall"], s["exit"] / 6], color, 2.2, dash)
for i, (_, name, color, dash) in enumerate(series):
    x = 70 + 140 * i
    r.line(x, 600, x + 30, 600, color, 2.2, dash)
    r.text(x + 38, 604, name, 11, color, True)
r.limited(46, 628,
          "各軸は3者の最良値を1とした相対値。課題は ledger・intervals・ttl-cache・graph-build・csv-record・frame-repair の6つ、"
          "各1回。hrns と Codex は GPT-6.1-sol、Claude Code は Sonnet 5.5、いずれも medium。hrns の3行は360秒枠の比較から流用"
          "（他は240秒枠）。", 400, 9.5, 14, 6, MUTED)

r.text(503, 137, "6課題の合計", 15, INK, True)
names = {"hrns:core": "hrns core", "codex": "Codex", "claude": "Claude Code"}
r.table(503, 155, [130, 85, 85, 125, 125, 110],
        ["構成", "成果物合格", "正常終了", "総トークン", "非キャッシュ＋出力", "合計時間"],
        [[names[h], f"{s['passed']}/6", f"{s['exit']}/6", f"{s['tokens']:,}", f"{s['fresh']:,}", f"{s['wall']:.1f} 秒"]
         for h, s in summary.items()], 11, 27)
r.limited(503, 290,
          f"hrns core の総トークンは Codex の{summary['hrns:core']['tokens'] / summary['codex']['tokens']:.1%}、"
          f"Claude Code の{summary['hrns:core']['tokens'] / summary['claude']['tokens']:.1%}。"
          "ただし Codex と Claude Code は入力の大半がキャッシュ済みで、キャッシュを除くと差は縮む"
          f"（hrns {summary['hrns:core']['fresh']:,}、Codex {summary['codex']['fresh']:,}、Claude Code {summary['claude']['fresh']:,}）。"
          "請求額は未取得。Claude Code はフレーム修復で保護ファイルを変更し不合格（前回と同じ）。",
          640, 11, 16, 5)

r.text(503, 395, "hrns core と classic：11月19日と同じ4課題", 15, INK, True)
four_rows = []
for t in FOUR:
    c = code.get(("hrns:classic", t))
    k = code["hrns:core", t]
    four_rows.append([t, f"{c['matching']}/{c['cases']}" + ("（終了1）" if c["exit"] else ""),
                      "不明（使用量欠測）" if c.get("input_tokens") is None else f"{tok(c):,}",
                      f"{k['matching']}/{k['cases']}", f"{tok(k):,}"])
four_rows.append(["合計（11月19日）", "510/510（510/510）", f"未確定（323,576）", "510/510（510/510）", f"{core4:,}（86,381）"])
r.table(503, 413, [150, 140, 150, 130, 90], ["課題", "classic 一致", "classic トークン", "core 一致", "core トークン"],
        four_rows, 10.5, 24)
r.limited(503, 600,
          f"core は正答数が同じまま、報告トークンが11月19日より{1 - core4 / 86381:.1%}少ない。両構成が正常終了した3課題では "
          f"classic {classic3:,}、core {core3:,}トークン（core は classic の{core3 / classic3:.1%}）。"
          "classic はフレーム修復が途中終了し使用量が欠けたため、4課題の合計は出せない。",
          640, 11, 16, 4)
r.limited(503, 690,
          "操作課題（Sonnet 5.5）：共通6件で classic・core とも6/6。合計 classic 219,703、core 22,466トークン。"
          "core 専用のリポジトリ課題も合格し7/7。",
          640, 11, 16, 3)
footer(1)

# ---------------------------------------------------------------- page 2
heading("8つの観点：前回から何が変わったか",
        "前回＝11月18日版。現在＝11月23日までの記録。同じ条件で測れたものだけを改善として扱う。")
cards = [
    ("安全性", "変化なし：境界は維持",
     "前回：権限は下へだけ狭まる。資格情報は子へ渡さない。",
     "現在：外部ハーネス委任（試作）も読み取り専用・hrns の資格情報なしで起動。",
     "新しい攻撃試験はしていない。", "次：委任の境界を実モデルで1回確認"),
    ("実行力", "前進：予定35試行を完了",
     "前回：hrns 正常終了 7/12、Codex 12/12。",
     "現在：core は6課題すべて合格・正常終了。操作課題 7/7。",
     "各課題1回。長い会話・圧縮をまたぐ課題は未測定。", "次：普段使いで core を試し、詰まりを記録"),
    ("並列性", "前進（試作）：外部ハーネスの同時起動",
     "前回：子プロセスの同時実行のみ。",
     "現在：Claude Code と Codex を最大4件同時に読み取り専用で呼べる。",
     "試作の実モデル確認は1回のみ。", "次：委任結果の品質を課題で比較"),
    ("効率性", "前進：同じ4課題で19%減",
     "前回：hrns の総トークンは Codex の12.0%。",
     f"現在：core 4課題 {core4:,}（11/19 86,381）。6課題で Codex の{summary['hrns:core']['tokens'] / summary['codex']['tokens']:.0%}。",
     "キャッシュを除くと Codex との差は小さい。", "次：非キャッシュ入力を課題ごとに比較"),
    ("伸縮性", "変化なし",
     "前回：Raspberry Pi Zero 2 で導入前後を比較。",
     "現在：TUI 待機 RSS 中央値 6,208 KiB（11/18 6,224 KiB）。",
     "Pi での再測定はしていない。", "次：core 既定の版を Pi で測る"),
    ("拡張性", "前進：名前付き拡張に委任を追加",
     "前回：core 以外は名前付きモジュール。",
     "現在：+external_agents を追加。選ばなければ要求は0バイト増。",
     "既定の core には何も足していない。", "次：拡張ごとの要求増を表にする"),
    ("互換性", "変化なし",
     "前回：GPT 系での比較が中心。",
     "現在：比較は GPT-6.1-sol と Sonnet 5.5 の2系統。",
     "Anthropic 接続での core の課題比較は未実施。", "次：Anthropic 接続で同じ課題を1回"),
    ("軽量性", "前進：既定を core に、classic を削除へ",
     "前回：初回本文 classic 31,346 B／core 2,433 B。",
     "現在：初回 HTTP 本文 core 2,492 B。classic の削除を実施中。",
     "削除後の行数・サイズは次号で報告。", "次：削除後の Lua 行数とバイナリを測る"),
]
gx, gy, gap = 42, 120, 14
cw = (W - 84 - gap * 3) / 4
ch = 320
for i, (title, status, before, now, note, nxt) in enumerate(cards):
    x = gx + (i % 4) * (cw + gap)
    y = gy + (i // 4) * (ch + 14)
    r.rect(x, y, cw, ch)
    r.text(x + 14, y + 26, title, 15, INK, True)
    yy = y + 50
    yy += r.limited(x + 14, yy, status, cw - 28, 10.5, 14, 2, TEAL, True) + 10
    yy += r.limited(x + 14, yy, before, cw - 28, 10.5, 15, 4, INK) + 10
    yy += r.limited(x + 14, yy, now, cw - 28, 11.5, 16, 5, INK, True) + 10
    yy += r.limited(x + 14, yy, note, cw - 28, 10, 14, 3, MUTED) + 8
    r.limited(x + 14, y + ch - 34, nxt, cw - 28, 10, 14, 2, TEAL)
footer(2)

# ---------------------------------------------------------------- page 3
heading("いま利用者ができること・満たしていないこと", "導入版と測定版を分けて記載する。")
r.text(44, 137, "いま利用者ができること", 15, INK, True)
can = [
    "hrns を起動すると core で動く（既定を core に切り替え中。classic は削除）。",
    "TUI では、あなたの発言（›・背景の帯）、hrns の返答（●・白）、ツール結果（深い字下げ・状態の色）が一つの規則で表示される。",
    "選択肢の一覧は j/k で移動、Ctrl+C は Esc と同じく一覧を閉じるだけ。",
    "使っていなかった /open・/search・/find と行番号ジャンプを削除。",
    "Full で --extensions +external_agents --access full を付けると、Claude Code と Codex を読み取り専用で同時に呼べる（試作）。",
]
y = 160
for t in can:
    y += r.limited(56, y, "・" + t, 520, 11.5, 17, 3, INK) + 6
r.text(44, y + 20, "識別", 15, INK, True)
r.table(44, y + 36, [190, 350],
        ["対象", "値"],
        [["測定に使った導入版", "SHA-256 e389332e…（製品 634300ff5）"],
         ["現在の導入版", "SHA-256 eec4334b…（HEAD b5e17422f、表示変更と削除のみ）"],
         ["一つ前の版", "~/.local/bin/hrns.prev（測定版）"]], 10.5, 24)

r.text(620, 137, "満たしていないこと", 15, INK, True)
unmet = [
    "classic の4課題合計：フレーム修復で途中終了し、13要求中2要求の使用量が欠けた。",
    "各課題1回：時間とトークンの差にはモデル出力の揺れが入る。",
    "キャッシュ込みの比較：Codex・Claude Code は入力の大半がキャッシュ済み。請求額は未取得。",
    "現在の導入版での実モデル比較：表示変更・削除後の版では未実施。",
    "未測定：長い会話（圧縮をまたぐ）、Anthropic 接続での core、Pi での再測定、Pi・OpenCode との比較、高並列時の品質。",
    "Cargo：Full で既知の1件（exec のタイムアウト表示）が失敗のまま。",
]
y = 160
for t in unmet:
    y += r.limited(632, y, "・" + t, 510, 11.5, 17, 4, INK) + 6
r.text(620, y + 20, "比較のルール", 15, INK, True)
r.limited(632, y + 44,
          "同じ課題・モデル・effort・時間枠・採点器を揃えたものだけを比べる。実モデル実行は1回ずつ台帳に登録し、"
          "失敗・使用量不明・未実施を残す。再試行・再採点は0回。固定応答テストの成功は実力として数えない。",
          510, 11, 16, 6, MUTED)
footer(3)
r.c.save()
