# Weekly harness reviews

The English A3 landscape review places the comparison radar on the left and eight equally sized evidence cards on the right. Page two contains the detailed result table. Cards report current ratings, weekly movement, a concrete indicator, interpretation and the next check. Evidence links use descriptive names.

- [2026-W46 revised review](2026-W46-review-v2.pdf): first baseline, cutoff 2026-11-12.
- [Snapshot](2026-W46.json) and [historical scoring rubric](rubric-v1.json).
- [Fair comparison method](evaluation-method.md): proposed common checks and coverage requirements; no new paid evaluation is authorized or launched by this report.

## Current comparison: 2026-W47

### 2026-11-23 Japanese progress update

- [11月23日の開発・比較レポート（PDF、3ページ）](2026-W47-update-20261123-ja.pdf)。同じ6課題での hrns core・Codex・Claude Code の実測レーダー、11月19日と同じ4課題での core と classic、8観点の前回／現在／次、利用者ができること・未達。
- 本文版 [2026-W47-progress-20261123-ja.md](2026-W47-progress-20261123-ja.md)、課題別記録は `2026-W47-runs-20261122b/` と `2026-W47-runs-20261123/`。
- [生成スクリプト](render_20261123.py)（ReportLab・Arial Unicode）。`python3 docs/reports/weekly/render_20261123.py /tmp/hrns-20261123.pdf` で再生成できる。Google Drive の `マイドライブ/hrns reports/hrns-progress-20261123-ja.pdf` と同じバイト列。

### 2026-11-18 Japanese progress update

- [11月18日の開発・比較レポート（PDF、7ページ）](2026-W47-update-20261118-ja.pdf)。同じ GPT モデルでの24試行、前回の４製品比較、実測値のレーダー、長い会話の復旧、Raspberry Pi Zero 2 での実装前後の比較を収録。
- [導入版・比較版とテスト結果](2026-W47-final-verification-20261118.json)、[作業・検証記録](../../replan-ledger.md)。
- [生成スクリプト](render_20261118.py) は ReportLab と macOS の Arial Unicode フォントを使用する。リポジトリのルートで `python3 docs/reports/weekly/render_20261118.py /tmp/hrns-20261118.pdf` を実行すると再生成できる。

### 2026-11-17 Japanese progress update

- [November 17 Japanese A3 review, two pages](2026-W47-update-20261117-ja.pdf): compares the previous Nov16 publication with evidence through Nov17. Eight equal progress cards, unchanged historical radar, four-client task outcomes, the unsuccessful concise A/B, and reconciled usage for eight named registrations.
- [Snapshot](2026-W47-update-20261117-ja.json), [verification](2026-W47-update-20261117-ja-verification.json), renderer `scripts/render_progress_review_20261117.py`. All source hashes and eight wallet hashes checked; original reports preserved.
- Saved to the existing Google Drive sync folder `My Drive/hrns reports/hrns-progress-20261117-ja.pdf`; file bytes match the verified report. No new inference for report generation. Historical uniform USD equivalents are not invoices; unresolved reservations remain separate from known use.


- [Previous Japanese progress comparison](2026-W47-progress-review-ja.pdf): A3 landscape, two pages; compares the12November report with evidence through16November. Leads with implemented changes, newly observed ability and unmet outcomes. Includes eight before/now cards and15evidence rows.
- [Japanese snapshot](2026-W47-ja.json) and [PDF verification](2026-W47-ja-verification.json); embedded Japanese font and both rendered pages reviewed.
- [English comparison](2026-W47-progress-review.pdf), [snapshot](2026-W47.json) and [verification](2026-W47-verification.json) remain as the first language version.

All40historical profile cells are carried as reference only. New tasks, configurations and measurement scopes are not converted into unsupported week-on-week score gains. The source evidence remains pinned; no model evaluation is launched for report generation. The original W46 PDF is unchanged.

```sh
python scripts/render_weekly_progress_report_ja.py --snapshot docs/reports/weekly/2026-W47-ja.json --previous docs/reports/weekly/2026-W46.json --output docs/reports/weekly/2026-W47-progress-review-ja.pdf --font '/Library/Fonts/Arial Unicode.ttf'
```

Use an installed Japanese TrueType font containing all required glyphs; the renderer embeds its subset. Python/reportlab are documentation tooling, not product runtime. The English counterpart uses `scripts/render_weekly_progress_report.py` with the English snapshot and output path.

## Reproduce and update

Python with `reportlab` is required for this documentation renderer; it is not product runtime.

```sh
python scripts/render_weekly_harness_report.py --snapshot docs/reports/weekly/2026-W46.json --check-only
python scripts/render_weekly_harness_report.py --snapshot docs/reports/weekly/2026-W46.json --output docs/reports/weekly/2026-W46-review-v2.pdf
```

Create a new ISO-week JSON snapshot for each new report. Include dated evidence, build revisions, all product ratings and eight `dimension_reviews`. Each missing rating needs a readable `unrated_reasons` entry. Update interpretations and proposed next checks from evidence, not from changes in wording. Repository evidence is pinned to a commit and verified by SHA-256 before rendering. Inspect rendered PDF pages as well as checking extracted text.

The immediately preceding ISO week's sibling JSON is loaded automatically, or can be selected with `--previous`. Without it, the report is a baseline. Deltas require matching rubric, comparison key and evidence type; a changed task, budget, model, host or track requires a new comparison key. Design judgments are marked D and measurement-backed ratings M. Neither is an overall performance ranking. Null values remain unscored. Preserve failed, invalid and unexercised results.

Historical published PDFs must not be overwritten. The first PDF is retained; `review-v2` records the editorial/layout revision requested by the reader. Future content corrections should receive another explicit revision. Commit the snapshot, rubric, review PDF and renderer together. No model runs or CI jobs are needed for documentation generation. Weekly scheduling is not configured; cadence is still to be chosen. The original baseline recorded a paused goal; the current development goal has since resumed.

[2026-11-13 coverage review](coverage-20261113.md) records current measurements and missing comparisons without changing historical scores or claiming weekly movement.

[2026-11-14 coverage update](coverage-20261114.md) adds real native Full integration and selected Claude Code context-hook evidence, with failures and outstanding nine-axis requirements retained. No score/rubric change.

[2026-11-15 coverage update](coverage-20261115.md) records all five journal clients,
the two closed memory observations and concrete remaining gates across all nine
axes. Known tokens and unresolved reservations remain separate; no score change.

[2026-11-15 source-footprint update](source-footprint-20261115.md) adds fixed-release
Rust/TS source intervals for all four open implementations and explicit Claude
Code source unavailability. The failed cloc normalization is retained; no overall
lightweightness rank or radar change.
