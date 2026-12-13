"""Generate the Japanese review from the retained measurements and previous radar."""

import argparse
from reportlab import rl_config
import json, sys
from pathlib import Path
from collections import defaultdict

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "scripts"))
rl_config.invariant = True
from render_progress_review_20261117 import Review, FONT, pdfmetrics, TTFont, load, ROOT, INK, MUTED, TEAL, W

p = root / "docs/reports/weekly"
verified = load(p / "2026-W47-final-verification-20261118.json")
d = load(p / "2026-W47-update-20261117-ja.json")
rubric = load(p / "rubric-v1.json")
for a, n in zip(
    rubric["axes"], ["安全性", "実行力", "並列性", "効率性", "伸縮性", "拡張性", "互換性", "軽量性"]
):
    a.update(short=n, label=n)
pdfmetrics.registerFont(TTFont(FONT, "/Library/Fonts/Arial Unicode.ttf"))
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path, help="PDF output path")
r = Review(str(parser.parse_args().output), d, rubric, d, "")
r.c.setTitle("hrns 開発進捗レビュー｜2026年11月18日")


def heading(title, sub):
    r.text(42, 53, title, 23, INK, True)
    r.text(43, 81, sub, 11, MUTED)
    r.line(42, 99, W - 42, 99)


def footer(n):
    r.line(42, 793, W - 42, 793)
    r.text(42, 815, "hrns  /  2026年11月18日  /  開発・比較レビュー", 9, MUTED)
    r.text(W - 42, 815, f"{n} / 7", 9, MUTED, align="right")
    r.c.showPage()


heading(
    "成果物は両者12件合格。正常終了は hrns ７件、Codex 12件",
    "前回の11月17日版から更新。実行力・消費量・所要時間を、同じ課題とモデルで比較した。",
)
rows = [json.loads(l) for l in (root / "eval/replan/m5-gpt-comparison-result.jsonl").read_text().splitlines()]
pairs = defaultdict(dict)
for v in rows:
    pairs[v["task"], v["rep"]][v["harness"]] = v
assert len(pairs) == 12 and all(set(pair) == {"hrns:core", "codex"} for pair in pairs.values())
r.text(44, 137, "８軸の参考評価", 15, INK, True)
for i, h in enumerate(d["profiles"]):
    x = 46 + (i % 3) * 140
    y = 164 + 20 * (i // 3)
    r.line(x, y, x + 15, y, h["color"], 1.7, h["dash"])
    r.marker(x + 7, y, h, 2.1)
    r.text(x + 20, y + 3, h["name"], 9, h["color"])
r.radar(254, 382, 138, d["profiles"])
r.limited(
    46,
    591,
    "図の点数は11月12日時点。設計判断と当時の実測が混在するため据え置いた。右側の数値は11月18日の登録試行で使ったバイナリの結果。",
    408,
    11,
    16,
    4,
)
r.text(503, 137, "同じ GPT モデルによる直接比較", 15, INK, True)


def group(h):
    return [v for v in rows if v["harness"] == h]


def total(v):
    return v["input_tokens"] + v["output_tokens"]


stats = []
for h in ("hrns:core", "codex"):
    a = group(h)
    stats.append(
        [
            h,
            str(sum(v["passed"] for v in a)),
            str(sum(v["exit"] == 0 for v in a)),
            f"{sum(map(total,a)):,}",
            f"{sum(v['wall_s'] for v in a):.1f} 秒",
        ]
    )
r.table(503, 161, [110, 75, 85, 150, 140], ["構成", "成果物合格", "正常終了", "総トークン", "所要時間の合計"], stats, 12, 40)
token_breakdown = []
for harness in ("hrns:core", "codex"):
    values = group(harness)
    cached = sum(row["cached_tokens"] for row in values)
    inputs = sum(row["input_tokens"] for row in values)
    output = sum(row["output_tokens"] for row in values)
    assert 0 <= cached <= inputs and inputs + output == sum(map(total, values))
    token_breakdown.append([harness, f"{inputs - cached:,}", f"{cached:,}", f"{output:,}"])
r.table(503, 302, [110, 152, 167, 130], ["構成", "非キャッシュ入力", "キャッシュ済み入力", "出力"], token_breakdown, 11, 28)
r.limited(
    503, 413,
    "hrns の総トークンは Codex の12.0%。非キャッシュ入力は両者とも約16万で、"
    "差の大部分はキャッシュ済み入力にある。請求額は未取得。", 560, 12, 18, 3,
)
r.limited(
    503, 490,
    "集計は文脈上限で異常終了した hrns の５件を含む。時間は12組中９組で hrns が短かった。"
    "両者が正常終了した７組の集計は５ページ。", 560, 11, 16, 3,
)
r.limited(
    503,
    551,
    "比較条件　gpt-6.1-sol、推論強度 medium。hrns は core・full 権限。実装４課題を各２回、操作４課題を各１回。",
    570,
    11,
    17,
    4,
)
r.text(46, 651, "起動時のメモリを同じ操作で比較", 14, INK, True)
from statistics import median

rss = load(p / "2026-W47-version-rss-20261118.json")["rows"]
clients = ("hrns", "codex", "claude", "opencode", "pi")
idle = load(p / "2026-W47-idle-rss-20261118.json")["runs"]
r.table(
    45,
    670,
    [115, 77, 77, 96, 85, 69],
    ["場面", "hrns", "Codex", "Claude Code", "OpenCode", "Pi"],
    [
        ["バージョン表示"]
        + [f"{median(v['rss_bytes'] for v in rss if v['name']==n)/2**20:.1f}" for n in clients],
        ["対話起動６秒"]
        + [f"{median(v['harnesses'][n]['idle_peak_rss_kb'] for v in idle)/1024:.1f}" for n in clients],
    ],
    10,
    22,
)
r.limited(
    600,
    673,
    "単位はMiB。各３回のピークの中央値。バージョン表示はコマンド単体、対話起動は無入力６秒のプロセスツリーRSS合計を採取した。共有ページは重複し得る。OpenCode の対話起動は３回で174〜915 MiBと幅がある。推論中は未測定。",
    500,
    10,
    15,
    6,
)
r.limited(
    46, 761, "今回の改修後、上限で停止した５会話は固定応答で全件再開・終了。"
    "実モデルの完走率は次の同条件比較で確認する。", 1050, 11, 16, 2,
)
footer(1)
heading("課題別の結果と改修の優先順位", "各行は対応する１組。時間の単位は秒。成果物は全件合格。Codex は全件正常終了。")
names = {
    "errand:push": "push",
    "journal-repair": "ジャーナル修復",
    "frame-repair": "フレーム修復",
    "ttl-cache": "TTLキャッシュ",
    "errand:commit": "commit",
    "csv-record": "CSV処理",
    "errand:server": "サーバー確認",
    "errand:outside-edit": "外部ファイル編集",
}
data = []
for (t, i), pair in pairs.items():
    a, b = pair["hrns:core"], pair["codex"]
    data.append([names[t], str(i), f"{total(a):,}", f"{total(b):,}", str(a["wall_s"]), str(b["wall_s"]), "正常" if a["exit"] == 0 else "異常"])
r.table(
    42,
    133,
    [113, 32, 85, 85, 62, 62, 63],
    ["課題", "回", "hrns token", "Codex token", "hrns 秒", "Codex 秒", "hrns 終了"],
    data,
    9,
    31,
)
r.text(602, 153, "製品と比較の優先順位", 15, INK, True)
for j, (title, body) in enumerate(
    [
        (
            "1　長い会話を正常に完了する",
            "ジャーナル修復２回、TTLキャッシュ２回、フレーム修復１回で、hrns は文脈上限に達して異常終了。OpenCode との実行力（旧評価２対４）・効率（１対４）の差も未計測。",
        ),
        (
            "2　旧構成・Pi との直接比較",
            "Pi の最初の試行で第三者アプリの追加利用枠が必要となり、残り62試行は未実施。新旧構成の切り替え条件は未判定。",
        ),
        (
            "3　プロバイダーの互換性と会話継続",
            "旧版の互換性は hrns 4、Pi・OpenCode 5（設計評価）。Claude Code は認証で停止。今回は会話の分離・再開、長い入力、20分の応答を修正・検証した。実モデルでの中断後の継続性は未確定。",
        ),
        (
            "4　並列性・安全性・軽量性",
            "実モデルの並列速度、同じ脅威条件での安全性、全製品の同じ作業でのメモリ消費は未測定。端末テストの成功は競合に対する優位の証拠に含めない。",
        ),
    ]
):
    y = 205 + 126 * j
    r.text(602, y, title, 13, TEAL, True)
    r.limited(602, y + 27, body, 500, 11, 17, 5)
r.limited(
    42,
    575,
    "hrns が遅かった３回は、TTLキャッシュの１回目で1.8秒、commitで2.3秒、外部ファイル編集で1.3秒。TTLキャッシュの２回目はhrnsが13.8秒速く、課題単位の速度差は確定できない。",
    500,
    11,
    17,
    5,
)
r.limited(
    42, 645,
    "失敗５件の会話とツール結果を復元し、固定応答で続行。旧版は５件とも同じ上限エラー、修正版は５件とも要約して正常終了した。モデルの回答品質・実課題の再採点は未検証。", 510, 10, 15, 4,
)
r.text(42, 708, "比較条件と元データ", 12, INK, True)
revision = "d06eb84b922223066e09e91ac6dc2e64c3828d06"
for i, (label, path) in enumerate(
    [
        ("GPT比較の登録条件", "eval/replan/m5-gpt-comparison-plan.json"),
        ("GPT比較の全24試行", "eval/replan/m5-gpt-comparison-result.jsonl"),
        ("旧構成・Piの比較結果", "eval/replan/m3b-lightness-result.jsonl"),
        ("５製品の起動時メモリ", "docs/reports/weekly/2026-W47-idle-rss-20261118.json"),
        ("11月17日のレーダー", "docs/reports/weekly/2026-W47-update-20261117-ja.pdf"),
    ]
):
    r.d["sources"][path] = {"revision": revision, "path": path}
    r.source_link(42 + i * 213, 748, label, path, 10)
exit_source = "docs/reports/weekly/2026-W47-m5-exits-20261118.json"
r.d["sources"][exit_source] = {"revision": "772a3e2d4", "path": exit_source}
r.source_link(42, 772, "各試行の終了状態とエラー記録", exit_source, 10)
path = "docs/reports/weekly/2026-W47-compaction-crash-resume-20261118.json"
r.d["sources"][path] = {"revision": "8baf3f883", "path": path}
r.source_link(370, 772, "要約前後に強制終了した10件の再開記録", path, 10)
footer(2)
heading(
    "９つの評価軸で、どこまで結論が出たか",
    "11月12日のレーダーは８軸。会話と作業の継続性を第９の観点として別途点検した。",
)
axes = [
    [
        "実行力",
        "GPT の８種類の課題を各製品12回実行し、成果物は両者全件合格。正常終了は hrns ７件、Codex 12件。",
        "成果物は同点。正常終了数は Codex が５件上回る。Pi・Claude Code・OpenCode との現行比較は未成立。",
    ],
    [
        "トークン効率",
        "GPT の成果物合格あたりは hrns 14,936、Codex 124,187 トークン。",
        "総量差の大部分はキャッシュ済み入力。非キャッシュ入力は約16万ずつ。旧構成・Pi に対する改善率は未判定。",
    ],
    [
        "軽量性",
        "５製品で --version と無入力の対話起動を各３回比較。",
        "起動時に限り hrns が最小。推論中・同一作業完了時のピークは未比較。",
    ],
    [
        "継続性",
        "会話の分離・再開と予算停止時の部分完了を確認。検証版 fd4a9092 の TUI と -p はローカル中継で20分後の最終応答を表示した。",
        "履歴５件を要約保存の前後で強制終了。固定応答では全10件でツールを再実行せず再開できた。実モデルでの完走は未確認。",
    ],
    [
        "互換性",
        "Full TUI の日本語結合濁点の上書きを修正。GPT 組は同じモデルで動作。",
        "全プロバイダーの履歴再開と、各クライアントの表示・操作互換は未比較。",
    ],
    [
        "安全性",
        "実モデルで push を１回承認。送信先が初期画面で見える条件には失敗し、表示順を修正した。",
        "旧設計評価は hrns 3、Codex・Claude Code 4。同じ許可・禁止操作による比較は未実施。",
    ],
    [
        "並列性",
        "既存の固定応答検査は同時実行数1・4・16で入出力を保持。",
        "同じ総予算・同じ品質で、実モデルの逐次実行との差を測る必要がある。",
    ],
    [
        "伸縮性",
        "固定応答の子プロセス検査には資源使用量の記録がある。",
        "資源上限を変えたときの品質・所要時間曲線は他製品と比較できていない。",
    ],
    [
        "拡張性",
        "照会や承認は名前を指定した Lua モジュールで選択可能。",
        "旧設計評価は hrns 4、Pi 5。同じ拡張を実装したときの保守負担は未比較。",
    ],
]
r.table(42, 129, [145, 437, 515], ["観点", "確認済みの範囲", "判断と残る課題"], axes, 11, 51)
r.text(42, 659, "導入済み Full TUI の変更", 15, INK, True)
r.limited(
    42,
    693,
    "同じヘルプ画面を描く６フレームで、出力が12,391バイトから6,655バイトへ46.3%減少。端末は28行×100列で、画面内容の一致を確認した。半幅上書き後に濁点が残る問題を修正。絵文字の肌色・国旗・連結絵文字も端末上で表示と消去を確認した。",
    1060,
    12,
    18,
    4,
)
r.limited(
    42,
    747,
    f"導入版 {verified['installed_sha256'][:12]} の端末回帰は初回195/196。応答表示後に完了記録の確定を待つよう試験を修正し、"
    f"同じバイナリで再検査 {verified['terminal']['after_driver_fix']['passed']}/{verified['terminal']['after_driver_fix']['total']}。"
    "Cargo は Minimum 192件、Standard 410件、全機能1,164件が成功。",
    1060,
    10,
    14,
    3,
)
path = "docs/reports/weekly/2026-W47-final-verification-20261118.json"
r.d["sources"][path] = {"revision": "974ec0579", "path": path}
r.source_link(46, 777, "導入版・比較版の識別子と最終検証結果", path, 10)
footer(3)
heading(
    "操作で何が変わったか",
    "コードの変更、ローカル端末での再現、実モデルの結果を、それぞれの条件とともに示す。",
)
sections = [
    (
        "長い履歴での入力",
        "日本語の履歴900行を開いて20文字を入力。旧版と改修版を交互に各３回測定すると、キー送信から表示までの中央値は9.44 msから4.96 msになった（各60打鍵）。推論を伴わない端末操作の実測。",
    ),
    (
        "会話を分けて再開",
        "同じ秒に複数の会話を作ると名前が衝突する問題を修正。連続16回で16個の識別子を確認し、端末でも２つの履歴を独立して保存・再開できた。先頭の入力が68,000文字の会話も再開できた。会話中に AGENTS.md を変更すると新しい指示を記録し、変更がないときの開始記録は82バイトだった。",
    ),
    (
        "push 承認時の送信先",
        "実モデルは README を更新し、１回の承認で commit と push に成功。３要求で入力5,042・出力384トークン。初期画面に送信先が見えるという登録条件に失敗した。その後、URL を先頭に表示する修正を端末で検証した。",
    ),
    (
        "ジョブの親プロセスを復旧",
        "親を強制終了した５回のうち、旧版は３回で旧世代のまま復旧を表示した。修正版は後継が新しい世代を記録してから表示し、５回とも世代２で稼働を確認。待機中のジョブは保持された。",
    ),
]
for i, (title, body) in enumerate(sections):
    y = 143 + i * 112
    r.text(48, y, title, 15, TEAL, True)
    r.limited(48, y + 34, body, 1050, 13, 22, 4)
source_now = load(p / "2026-W47-source-final-20261118.json")["current"]
source_prior = load(root / "eval/evidence/source-footprint-refresh-20261117/result.json")["current"]
r.limited(
    48,
    604,
    f"実装規模は同じ集計規則で{source_now['lower']:,}〜{source_now['upper']:,}行。"
    f"11月17日より下限{source_now['lower']-source_prior['lower']:,}行、上限{source_now['upper']-source_prior['upper']:,}行増加。"
    "固定したPiの下限107,828行を下回る。Claude Codeの原著ソースは未集計。",
    1040,
    12,
    19,
    3,
)
r.limited(
    48, 640, "768 KiBの記録を１件保存するピークRSSは、Pi Zero 2 で8,284→7,388 KiB。128バイトでは4,372→4,388 KiB。"
    "Mac では JSON 表示時の複製も省き、768 KiB の出力で11,440→10,544 KiB（各11回の中央値）。", 1040, 11, 17, 2,
)
r.text(48, 675, "検証記録", 13, INK, True)
for i, (label, path) in enumerate(
    [
        ("入力遅延の全120打鍵", "docs/reports/weekly/2026-W47-input-latency-20261118.json"),
        ("承認の実モデル結果", "eval/replan/m4-tui-approval-postfix-result.json"),
    ]
):
    r.d["sources"][path] = {"revision": "d4721ae6e", "path": path}
    r.source_link(48 + i * 440, 695, label, path, 12)
for i, (label, filename) in enumerate([
    ("20分の応答と導入版の表示", "2026-W47-installed-long-response-20261118.json"),
    ("結合文字と絵文字の端末記録", "2026-W47-grapheme-terminal-20261118.json"),
    ("実装規模の集計", "2026-W47-source-final-20261118.json"),
    ("文脈上限５条件の導入前後", "2026-W47-context-recovery-controls-20261118.json"),
]):
    path = "docs/reports/weekly/" + filename
    r.d["sources"][path] = {"revision": "35b04da78", "path": path}
    r.source_link(48 + i * 281, 747, label, path, 10)
path = "docs/reports/weekly/2026-W47-queue-recovery-20261118.json"
r.d["sources"][path] = {"revision": "114e70c30", "path": path}
r.source_link(48, 770, "親プロセス復旧の全15試行", path, 10)
path = "docs/reports/weekly/2026-W47-retained-history-controls-20261118.json"
r.d["sources"][path] = {"revision": "3ad9ea887", "path": path}
r.source_link(487, 770, "実際の履歴を復元した５件", path, 10)
path = "docs/reports/weekly/2026-W47-context-limit-snapshot-20261118.json"
r.d["sources"][path] = {"revision": "70fc4338e", "path": path}
r.source_link(875, 770, "文脈上限の判定・記録", path, 10)
path = "docs/reports/weekly/2026-W47-journal-allocation-20261118.json"
r.d["sources"][path] = {"revision": "2ae376376", "path": path}
r.source_link(875, 695, "記録保存中のメモリ実測", path, 10)
footer(4)
heading(
    "同じ12試行で測った４指標",
    "直接比較が成立した hrns core と Codex。各軸で良い方を100として、実測値の比を描いた。",
)
from math import sin, cos, tau

series = {}
for h in ("hrns:core", "codex"):
    values = group(h)
    series[h] = [
        sum(q["passed"] for q in values),
        sum(total(q) for q in values),
        sum(q["wall_s"] for q in values),
        sum(q["exit"] == 0 for q in values),
    ]
cx, cy, radius = 330, 390, 191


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
        x, y = xy(i, 1.19)
        r.text(x, y, title, 12, INK, True, align="center")
for h, color, dash in [("hrns:core", TEAL, []), ("codex", "#924522", [6, 3])]:
    scores = [series[h][0] / max(row[0] for row in series.values())] + [
        min(row[j] for row in series.values()) / series[h][j] for j in (1, 2)
    ]
    scores.append(series[h][3] / max(row[3] for row in series.values()))
    polygon(scores, color, 2.2, dash)
for i, (name, color, dash) in enumerate([("hrns core", TEAL, []), ("Codex", "#924522", [6, 3])]):
    x = 160 + 156 * i
    r.line(x, 643, x + 33, 643, color, 2.2, dash)
    r.text(x + 43, 648, name, 12, color, True)
r.table(
    645,
    190,
    [170, 128, 128],
    ["指標", "hrns core", "Codex"],
    [
        ["成果物合格", str(series["hrns:core"][0]), str(series["codex"][0])],
        ["正常終了"] + [str(v[3]) for v in series.values()],
        ["合計トークン"] + [f"{v[1]:,}" for v in series.values()],
        ["合計秒"] + [f"{v[2]:.1f}" for v in series.values()],
    ],
    12,
    50,
)
r.limited(
    645,
    435,
    "異常終了５件を含む総量。トークン数と所要時間は、小さい実測値を各製品の実測値で割った。時間は各試行の合計。分布と個別の負けた試行は２ページに示した。",
    435,
    12,
    20,
    6,
)
joint = [pair for pair in pairs.values() if all(row["exit"] == 0 for row in pair.values())]
joint_stats = [
    (sum(total(pair[h]) for pair in joint), sum(pair[h]["wall_s"] for pair in joint))
    for h in ("hrns:core", "codex")
]
r.limited(
    645, 545,
    f"両者が正常終了した{len(joint)}組に限ると、hrns は {joint_stats[0][0]:,} トークン・{joint_stats[0][1]:.1f} 秒、"
    f"Codex は {joint_stats[1][0]:,} トークン・{joint_stats[1][1]:.1f} 秒。"
    "終了結果を見て選んだ部分集計で、難しい課題の多くが除かれる。", 435, 12, 20, 5,
)
requests = [
    request
    for trial in group("hrns:core")
    for request in trial["reported_result"]["usage"]["telemetry"]["per_request"]
]
assert sum(q["cached_tokens"] for q in requests) == sum(row["cached_tokens"] for row in group("hrns:core"))
r.limited(
    645, 644,
    f"hrns のモデル要求{len(requests)}回中、キャッシュ済み入力が報告されたのは"
    f"{sum(q['cached_tokens'] > 0 for q in requests)}回。", 435, 11, 16, 2,
)
r.limited(
    48,
    668,
    "実モデル比較の SHA-256（先頭12桁）：hrns 58fc87737f4f、Codex ae90a6779b8f。５製品の対話起動メモリを測った hrns は 9dc73f499c7d。今回の導入版は b32797e01a75、製品ソースは c2abd0e86。",
    1060,
    11,
    18,
    3,
)
r.limited(
    48,
    725,
    "Raspberry Pi Zero 2 の初回測定では、固定応答１件に要した時間の中央値は classic 94.1 ms、core 58.7 ms。ピークRSSは5,700 KiB、5,188 KiB（５回ずつ）。実モデルの応答時間・能力はこの値から判定しない。",
    1060,
    11,
    17,
    3,
)
path = "docs/reports/weekly/2026-W47-json-events-20261118.json"
r.d["sources"][path] = {"revision": "c2abd0e86", "path": path}
r.source_link(48, 766, "ライブ JSON 出力時の全44測定", path, 10)
footer(5)
heading(
    "必要なときだけ確認処理を読み込む",
    "Cargo の依存関係と Rust のテスト範囲を確認する Lua コードを、verify モジュールへ移した。",
)
r.limited(
    45,
    154,
    "core が常時読み込む tools.lua は90,600バイトから81,990バイトへ減少した。追加の確認は --extensions +verify で選べる。classic の確認処理は有効。さらに編集後の確認を促す処理を移し、常時ロードの model.lua が5,513バイト減った。各変更とも16通りでツール定義が一致。助言移動だけを比較した別の実機試験では、core の固定応答は56.41→56.50 ms、RSSはともに4,372 KiBだった。",
    1050,
    14,
    23,
    4,
)
r.text(46, 264, "Raspberry Pi Zero 2 での対照実験", 16, TEAL, True)
bench = load(p / "2026-W47-rpi-verify-module-20261118.json")
observations = []
for profile, mode, title in [
    ("core", "list", "core / ツール一覧"),
    ("core", "turn", "core / 固定応答"),
    ("verified", "list", "core + verify / ツール一覧"),
    ("classic", "list", "classic / ツール一覧"),
    ("classic", "turn", "classic / 固定応答"),
]:
    vals = [
        [
            row
            for row in bench["rows"]
            if (row["profile"], row["mode"], row["binary"]) == (profile, mode, build)
        ]
        for build in ["before", "after"]
    ]
    observations.append(
        [title]
        + [f"{median(r['wall_ms'] for r in group):.2f}" for group in vals]
        + [f"{median(r['peak_rss_kib'] for r in group):,}" for group in vals]
    )
r.table(
    46,
    292,
    [282, 155, 155, 190, 190],
    ["操作", "改修前 ms", "改修後 ms", "改修前 RSS (KiB)", "改修後 RSS (KiB)"],
    observations,
    12,
    42,
)
r.limited(
    46,
    580,
    "各条件で前後11回ずつ、偶数回は順序を逆転。core の固定応答は中央値で約1.2 ms短縮したが、ピークRSSは64 KiB増加した。classic は２操作とも約0.6〜0.7 ms長くなった。同じ実機内の小さい差であり、推論を含む仕事の速度は未測定。",
    1050,
    12,
    19,
    4,
)
r.limited(
    46, 633, "予算の助言も分離し、core の model.lua はさらに21,632 → 13,841バイト。８構成で書き込みから最終回答まで、"
    "計24要求の本文とツール定義が一致。Pi 実機の core 固定応答は55.32→54.23 ms、ピークRSSは前後4,372 KiB。", 1050, 11, 17, 2,
)
r.limited(
    46, 675, "分離時の配布用の Cargo パッケージから過去の実行証拠84,583件を除外。当時の1,797件で約7.0 MiBとなり、"
    "展開したソースだけで全機能のテストをコンパイルできた。過去の記録はリポジトリで参照できる。",
    1050, 11, 17, 3,
)
for i, (label, path) in enumerate(
    [
        ("実機の全110測定", "docs/reports/weekly/2026-W47-rpi-verify-module-20261118.json"),
        ("16条件のツール定義照合", "docs/reports/weekly/2026-W47-verify-tool-schemas-20261118.json"),
    ]
):
    r.d["sources"][path] = {"revision": "365de981e", "path": path}
    r.source_link(46 + i * 430, 730, label, path, 11)
path = "docs/reports/weekly/2026-W47-rpi-edit-advice-20261118.json"
r.d["sources"][path] = {"revision": "8d0f6889f", "path": path}
r.source_link(880, 730, "編集後の助言の全110測定", path, 11)
r.limited(
    46, 766, "凍結検査は未達。11月18日早朝に受領記録の形式変更で更新された評価側９ファイルが対象。"
    "現在の採点と当時の結果を保持している。", 1050, 10, 14, 2,
)
path = "docs/reports/weekly/2026-W47-budget-guidance-20261118.json"
r.d["sources"][path] = {"revision": "865609585", "path": path}
r.source_link(46, 707, "予算助言の分離前後・全24要求", path, 10)
path = "docs/reports/weekly/2026-W47-rpi-budget-guidance-20261118.json"
r.d["sources"][path] = {"revision": "45145691e", "path": path}
r.source_link(475, 707, "予算助言分離の実機計測110回", path, 10)
footer(6)
heading("前回の４製品比較で確認できた差", "11月17日版の登録試行。gpt-6-luna・low、Codex は共通 MCP 構成。今週の GPT 比較とはモデル・接続・実行条件が異なる。")
r.text(46, 146, "４製品が揃った２課題", 16, INK, True)
r.table(
    46, 173, [160, 205, 205, 205, 266],
    ["課題", "hrns", "Pi", "OpenCode", "Codex（共通 MCP）"],
    [
        ["TTL キャッシュ", "合格　44,100", "合格　20,588", "合格　47,655", "合格　210,636"],
        ["フレーム修復", "104/105　62,044", "104/105　20,007", "104/105　97,054", "105/105　92,737"],
    ], 12, 40,
)
r.limited(
    46, 325, "各セルの末尾は既知トークン数。４製品とも合格した TTL では、hrns の消費は Pi の2.14倍。"
    "OpenCode より約7.5%少なかった。フレーム修復では Codex だけが105例すべてに一致した。",
    1035, 14, 23, 4,
)
r.limited(
    46, 394, "上の８試行でツール定義が入力に占めた割合は hrns 55.6%、Pi 20.5%、OpenCode 36.2%、Codex 15.3%。"
    "別の５課題で説明を短くした候補は通常版の５件合格に対して３件合格にとどまり、既定化を見送った。",
    1040, 11, 17, 3,
)
r.limited(
    46, 439, "フレーム修復で不合格の３製品は、仕様で禁止した符号付きの長さを受理する実装だった。"
    "元の採点記録は件数のみで、この入力が失点の１件かは特定できない。", 1040, 10, 15, 2,
)
r.text(46, 473, "ジャーナル修復と未実行の課題", 16, TEAL, True)
r.limited(
    46, 492, "ジャーナル修復では Pi が130/130で合格、OpenCode は129/130で不合格。Codex の成果物は130/130だが、"
    "モデル要求が HTTP 503 で中断し、正常完了と使用量が確定しなかった。hrns の同課題と、全製品のグラフ・CSV は未実行。",
    1040, 13, 21, 4,
)
r.limited(
    46, 616, "全20試行のうち11件を実行し、６件合格・４件不合格・１件判定保留。"
    "現行版で残る比較課題は、Pi と同じ品質での消費量、および OpenCode と同一条件での課題完了率。"
    "11月18日の新しい比較にはこの２製品の対応する結果がない。",
    1040, 12, 20, 4,
)
four = d["sources"]["FOUR"]
r.d["sources"][four["path"]] = four
r.source_link(46, 741, "４者比較の登録・採点・停止理由", four["path"], 12)
for x, label, path in [
    (405, "ツール定義の入力内訳", "eval/evidence/protocol-v5-first-eight-attribution-20261117/README.md"),
    (741, "説明短縮候補の採点", d["sources"]["AB"]["path"]),
]:
    r.d["sources"][path] = {"revision": "5546a6626", "path": path}
    r.source_link(x, 741, label, path, 11)
path = "eval/evidence/protocol-v5-parser-audit-20261117/README.md"
r.d["sources"][path] = {"revision": "0e9740d21", "path": path}
r.source_link(46, 769, "フレーム修復で残った入力検証の欠落", path, 10)
footer(7)
r.c.save()
