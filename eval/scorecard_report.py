"""A3 landscape PDF for scorecard v2 (raw values first; the radar is best-observed = 1)."""
import math
from pathlib import Path
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

import scorecard as sc

FONT = "ArialUnicode"
W, H = 1190.55, 841.89
INK, MUTED, GRID, BAND = HexColor("#1F2A30"), HexColor("#5D6B72"), HexColor("#D3DCDF"), HexColor("#EEF3F4")
COLORS = {"hrns": "#0F7C80", "codex": "#8A5A2B", "claude": "#6B4C9A", "pi": "#B23A48", "opencode": "#3B6FB6"}
DASH = {"hrns": [], "codex": [6, 3], "claude": [2, 2], "pi": [8, 2, 2, 2], "opencode": [4, 4]}


class Page:
    def __init__(self, c):
        self.c = c

    def text(self, x, y, s, size=10, color=INK, align="left"):
        c = self.c
        c.setFont(FONT, size); c.setFillColor(color)
        {"left": c.drawString, "right": c.drawRightString, "center": c.drawCentredString}[align](x, H - y, s)

    def wrap(self, x, y, s, width, size=9.5, leading=14, color=MUTED):
        line = ""
        for ch in s:
            if pdfmetrics.stringWidth(line + ch, FONT, size) > width:
                self.text(x, y, line, size, color); y += leading; line = ch.lstrip()
            else:
                line += ch
        if line:
            self.text(x, y, line, size, color); y += leading
        return y

    def line(self, x1, y1, x2, y2, color=GRID, width=1, dash=()):
        c = self.c
        c.setStrokeColor(color); c.setLineWidth(width); c.setDash(list(dash))
        c.line(x1, H - y1, x2, H - y2); c.setDash([])

    def table(self, x, y, widths, headers, rows, size=10, row_h=22, highlight=None):
        total = sum(widths)
        self.c.setFillColor(BAND); self.c.rect(x, H - y - row_h + 6, total, row_h, stroke=0, fill=1)
        cx = x
        for j, (w, head) in enumerate(zip(widths, headers)):
            self.text(cx + w - 6 if j else cx + 6, y + 9, head, size, INK, "right" if j else "left"); cx += w
        y += row_h
        for i, row in enumerate(rows):
            cx = x
            for j, (w, cell) in enumerate(zip(widths, row)):
                color = HexColor(highlight[i][j]) if highlight and highlight[i][j] else INK
                self.text(cx + w - 6 if j else cx + 6, y + 9, str(cell), size, color, "right" if j else "left")
                cx += w
            self.line(x, y + 14, x + total, y + 14)
            y += row_h
        return y


def fmt(indicator, value):
    if value is None:
        return "—"
    if indicator in ("C1", "C2"):
        return f"{value:,}"
    if indicator in ("C3", "P1"):
        return f"{value:,.1f}"
    if indicator in ("L2", "L4"):
        return f"{value:,}"
    return f"{value:g}" if isinstance(value, float) else str(value)


def radar(p, cx, cy, radius, card, harnesses):
    ids = [i for i, *_ in sc.INDICATORS]
    n = len(ids)
    def xy(i, r):
        a = -math.pi / 2 + 2 * math.pi * i / n
        return cx + radius * r * math.cos(a), cy + radius * r * math.sin(a)
    for step in (0.25, 0.5, 0.75, 1):
        pts = [xy(i, step) for i in range(n)]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            p.line(*a, *b)
    for i, (ind, label, _, _) in enumerate(sc.INDICATORS):
        p.line(cx, cy, *xy(i, 1))
        x, y = xy(i, 1.2)
        p.text(x, y + 4, f"{ind} {label}", 10.5, INK, "center")
    rel = {ind: sc.relative({h: card["harnesses"].get(h, {}).get(ind) for h in harnesses}, better)
           for ind, _, _, better in sc.INDICATORS}
    for h in reversed(harnesses):
        values = [rel[ind][h] for ind in ids]
        pts = [xy(i, v if v is not None else 0) for i, v in enumerate(values)]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            p.line(*a, *b, HexColor(COLORS[h]), 2.2 if h == "hrns" else 1.6, DASH[h])
    for k, h in enumerate(harnesses):
        x = cx - radius + 2 + 104 * k
        p.line(x, cy + radius + 52, x + 26, cy + radius + 52, HexColor(COLORS[h]), 2.2, DASH[h])
        p.text(x + 31, cy + radius + 56, sc.NAMES[h], 10, HexColor(COLORS[h]))


def render(cards, out, title, notes):
    pdfmetrics.registerFont(TTFont(FONT, "/Library/Fonts/Arial Unicode.ttf"))
    out.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(out), pagesize=(W, H))
    c.setTitle(title)
    latest = cards[-1]
    harnesses = [h for h in sc.HARNESSES if h in latest["harnesses"]]
    p = Page(c)

    # Page 1: radar + raw indicator table
    p.text(40, 50, title, 22)
    p.text(40, 74, f"{latest['label']}　各製品{latest['harnesses'][harnesses[0]].get('reps', 1)}回（複数回は中央値）・同じ{len(latest.get('coding_tasks', sc.CODING)) + len(sc.ERRANDS) + int(any(sc.PARALLEL in latest['harnesses'][h].get('tasks', {}) for h in harnesses))}課題・再試行なし。値はすべて実測、点数化なし。", 11, MUTED)
    radar(p, 300, 370, 175, latest, harnesses)
    p.wrap(60, 650, "図は各指標で5製品中の最良値を1とした相対値（件数の指標は 1/(1+件数)）。"
           "外側ほど良い。面積で総合順位は付けない。表の生の値が正。", 440, 9.5, 14)
    headers = ["指標", "単位"] + [sc.NAMES[h] for h in harnesses]
    rows, colors = [], []
    for ind, label, unit, better in sc.INDICATORS:
        values = {h: latest["harnesses"].get(h, {}).get(ind) for h in harnesses}
        known = [v for v in values.values() if v is not None]
        best = (max if better == "high" else min)(known) if known else None
        rows.append([f"{ind} {label}", unit] + [fmt(ind, values[h]) for h in harnesses])
        colors.append([None, None] + [COLORS["hrns"] if values[h] == best and best is not None else None for h in harnesses])
    y = p.table(600, 120, [140, 60] + [78] * len(harnesses), headers, rows, 10.5, 26, colors)
    p.text(600, y + 14, "青緑の字＝その指標の最良値（同値は全員）。— は未測定。", 9, MUTED)
    model = {h: latest["harnesses"][h].get("model") for h in harnesses}
    y = p.wrap(600, y + 40, "モデル：" + "、".join(f"{sc.NAMES[h]} {model[h]}" for h in harnesses if model[h])
               + "。Claude Code は別モデルのため C1・C2 は参考値。", 520)
    gaps = [f"{sc.NAMES[h]}：未観測 {', '.join(latest['harnesses'][h]['not_observed'])}"
            for h in harnesses if latest["harnesses"][h].get("not_observed")]
    gaps += [f"{sc.NAMES[h]}：使用量欠測 {', '.join(latest['harnesses'][h]['usage_missing'])}"
             for h in harnesses if latest["harnesses"][h].get("usage_missing")]
    if gaps:
        p.wrap(600, y + 6, "欠け：" + "／".join(gaps), 520)
    p.text(40, 815, "定義：docs/evaluation-scorecard-v2.md　生成：eval/scorecard.py", 8.5, MUTED)
    c.showPage()

    # Page 2: per-task matrix and trend
    p.text(40, 50, "課題ごとの結果" + ("（1回目）" if any(latest["harnesses"][h].get("runs") for h in harnesses) else ""), 18)
    tasks = list(latest.get("coding_tasks", sc.CODING)) + list(sc.ERRANDS)
    if any(sc.PARALLEL in latest["harnesses"][h].get("tasks", {}) for h in harnesses):
        tasks.append(sc.PARALLEL)
    rows = []
    for t in tasks:
        row = [t.replace("errand:", "操作:")]
        for h in harnesses:
            r = latest["harnesses"][h].get("tasks", {}).get(t)
            if not r:
                row.append("—")
                continue
            mark = "時間切れ" if r["timed_out"] else ("合格" if r["passed"] else "不合格")
            if t == sc.PARALLEL and latest["harnesses"][h].get("P1_concurrency") is not None:
                mark += f" 同時{latest['harnesses'][h]['P1_concurrency']:g}"
            if not t.startswith("errand:") and not r["passed"] and r.get("protected_ok") is False:
                mark += "(保護ファイル変更)"
            elif not t.startswith("errand:") and not r["passed"] and r.get("cases"):
                mark += f"({r.get('matching') or 0}/{r['cases']})"
            fresh = None if r["input_tokens"] is None else r["input_tokens"] - (r["cached_tokens"] or 0) + r["output_tokens"]
            row.append(f"{mark} {r['wall_s']:.0f}s {fresh:,}" if fresh is not None else f"{mark} {r['wall_s']:.0f}s")
        rows.append(row)
    y = p.table(40, 80, [160] + [180] * len(harnesses), ["課題"] + [sc.NAMES[h] for h in harnesses], rows, 10, 24)
    p.text(40, y + 12, "各欄：判定（不合格のコーディング課題は一致ケース数）・壁時計秒・新規トークン（入力−キャッシュ＋出力）。", 9, MUTED)
    if any(latest["harnesses"][h].get("runs") for h in harnesses):
        p.text(40, y + 52, f"繰り返しの幅（{latest['harnesses'][harnesses[0]].get('reps')}回のうち全課題がそろった回の最小〜最大。1ページ目はその中央値）", 15)
        rows = []
        for ind, label, unit, _ in sc.INDICATORS:
            if ind in sc.OFFLINE:
                continue
            row = [f"{ind} {label}", unit]
            for h in harnesses:
                values = latest["harnesses"][h].get("runs", {}).get(ind) or []
                known = [v for v in values if v is not None]
                if not known:
                    row.append("—")
                elif min(known) == max(known):
                    row.append(fmt(ind, known[0]) + ("" if len(known) == len(values) else " 欠あり"))
                else:
                    row.append(f"{fmt(ind, min(known))}〜{fmt(ind, max(known))}" + ("" if len(known) == len(values) else " 欠あり"))
            rows.append(row)
        y = p.table(40, y + 70, [150, 60] + [180] * len(harnesses), ["指標", "単位"] + [sc.NAMES[h] for h in harnesses], rows, 10, 22)
    if len(cards) > 1:
        p.text(40, y + 52, "hrns の推移（同じ計画）", 15)
        rows = []
        for ind, label, unit, _ in sc.INDICATORS:
            rows.append([f"{ind} {label}", unit] + [fmt(ind, card["harnesses"].get("hrns", {}).get(ind)) for card in cards])
        p.table(40, y + 70, [170, 70] + [170] * len(cards), ["指標", "単位"] + [card["label"] for card in cards], rows, 10, 22)
    if notes:
        p.wrap(40, y + 40, notes, 1100, 10, 15, INK)
    p.text(40, 815, "定義：docs/evaluation-scorecard-v2.md　生成：eval/scorecard.py", 8.5, MUTED)
    c.showPage()
    c.save()
