# Full TUI design: moment-by-moment comparison (2026-11-04)

Evidence: source reading of Codex `codex-rs/tui` (commit f7167ac), Pi
`pi-tui`/`pi-coding-agent` 0.73.1, opencode `packages/tui` (dev, OpenTUI);
Claude Code from binary strings (verified) and docs (marked inferred).
Goal: each moment must give a comfort that the competitors do not, not merely match them.

| Moment | Codex | Claude Code | Pi | opencode | hrns today |
|---|---|---|---|---|---|
| Waiting | fixed status row: shimmer (terminal fg→bg blend, 2 s sweep), header = live reasoning heading, `(12s • esc to interrupt)` | `✻ Verb… (12s · ↓ tokens · esc to interrupt)` *(inferred glyphs)* | braille loader 80 ms in a fixed slot above the editor, removed after | braille 80 ms; thinking collapses to `+ Thought: title · 4.2s` | history line 「◇ モデルの応答を待っています…」 then 「受信 · N秒」 (noise in history) |
| Streaming text | commit only completed lines; adaptive pace with hysteresis | rendered after stream *(inferred)* | re-render markdown, line diff | incremental markdown | whole message appears at once, prefixed `◆ hrns` |
| Tools | `Exploring`→`Explored` group (`Read a, b`); `└` gutter; head 5 + tail 5, `… +N lines` | `⏺ Bash(cmd)` / `⎿` / `+N lines (ctrl+o to expand)` | box tinted by status; last 5 lines; `Took 1.3s` | one muted inline row per read/search; block panel for shell | `▶ name · display` start line and a 160-char one-line preview with `↵` |
| Diffs | `Edited path (+A -R)`, tinted line backgrounds tuned for light/dark | `Update(file)` + counts | word diff on 1:1 lines | syntax diff, split >120 cols | /diff overlay only |
| History | native scrollback (inline viewport), alt screen only for overlays | inline | native scrollback | alt screen (main), split-footer (mini) | alternate screen, in-app scroll |
| Flicker | sync update + diff + 120 fps cap | — | sync update + changed-line range | 60 fps cell renderer | fixed 2026-11-04: frame diff + sync update |
| Composer | `›`, paste >1000 chars → placeholder, queue preview | rounded box, `[Pasted text #N]` | rules above/below, paste markers | `┃` bar, paste markers | `MESSAGE` label + `>`; no paste placeholder |
| Footer | `? for shortcuts` · `N% context left` | warns only when context low | dim tokens/cost/context, colour above 70/90% | tokens · % · cost | static key hints; usage as a history line 「◇ 累計 N 回 · N tokens」 |
| Header | bordered card: model, directory | welcome box | `pi vX` + one hint line | logo | 2 rows + rule + 30-col sidebar (≥100 cols) |
| Colour | terminal default fg, dim/bold; colour only for diff/errors | orange accent | muted chrome, status by tint | semantic themes | cyan labels, white text, several accents |

## What the docs and GitHub add (2026-11-04)

Official docs: Claude Code (since 2026-05-06 for new users) and Pi default to a
fullscreen alternate-screen renderer; Codex `tui.alternate_screen=auto` uses
it except in Zellij. All three keep an inline/scrollback mode as an option.
All document: Esc interrupt, steer (Enter while running) vs queue (Tab /
Alt+Enter), Esc Esc rewind/fork, an expand toggle for tool output and
thinking, Ctrl+G external editor, `!` shell, a configurable status line, and
(Codex, Claude Code) an animation off-switch.

GitHub (most-reacted TUI issues, Oct 2025 to Nov 2026):
- Losing auditable history is the fiercest complaint. Claude Code's
  alt-screen default (2.1.89) led to #41814 (130 reactions) and #42670.
- Scroll-to-top comes from `ESC[2J ESC[3J` during repaints (CC #36582, Pi
  #6502).
- Copy fidelity: padded lines and hard wraps (CC #18170, 303 reactions).
  Mouse capture breaks selection (Codex #48125/#48664).
- Calm: whimsical verbs, star effects and GPU-heavy spinners get pushback
  (Codex #44561, #16857; CC #23430).
- Long-session lag: CC #17711, Pi #6665, opencode #20695.
- CJK: char-boundary panics (CC #14405), IME candidate position (CC #16322),
  IME-commit Enter submitting (Codex #11026), IME commit treated as paste (Pi
  #11177).
- Collapsing must be reversible: paste placeholders (opencode #8501, 329
  reactions), diff hiding.

Decision for hrns: keep the fullscreen view (it is where flicker-free diffing
works), and remove its known costs. Mouse capture is off by default, so native
selection and copy work. Leaving the TUI writes the session transcript to the
normal scrollback, so history stays auditable. Search runs inside the
transcript. hrns never emits `ESC[3J`. The renderer emits no padding spaces
inside lines that copy would pick up.

## hrns principles (the distinct comfort)

1. **Truth over motion.** hrns runs with explicit budgets. The live row shows what is being waited on *and what remains*: 「考えています 12秒 · 残り 38 回」. That makes the budget visible before it bites. Interrupt (`esc`) has a fixed place. Status is calm: shimmer derived from the terminal's own colours, no brand colour.
2. **History is evidence, not chatter.** Nothing transient (waiting, usage, progress) enters history. History keeps actions and results only. Every truncation states the exact hidden count and how to see it.
3. **One gutter, grouped exploration.** Reads and searches become one 「調べた: a.rs, b.rs」 block. Shell and edits get `└` results, with durations and exit codes only when they carry information.
4. **Auditable history without giving up the calm fullscreen.** No mouse capture by default, the transcript is written to scrollback on exit, and search runs inside it. Inline mode is optional.
5. **Japanese-first.** Correct wide-character widths and breaking (the frame grid already handles this). The hardware cursor sits at the composer position so the IME candidate window appears there. The Enter that commits an IME composition never submits. Japanese labels replace English chrome (`MESSAGE`, `WORKSPACE`).
6. **Lightness.** No per-frame work when nothing changes. Animation only in the live row, at ≤10 fps.

## Plan (each step verified in the real terminal before release)

1. Live row (principle 1): fixed slot above the composer, terminal-colour shimmer, reasoning heading when present, elapsed time, remaining requests, esc hint. Remove waiting/usage history lines.
2. Tool cells (2, 3): grouping, `└` gutter, head/tail with exact counts, durations.
3. Composer and footer cleanup (5): drop `MESSAGE`/sidebar chrome by default, paste placeholders, a context/budget footer that colours only near limits.
4. History (4): mouse capture off, transcript to scrollback on exit, in-transcript search, "最新へ · 新着 N 件" when scrolled up.
5. Streaming by completed lines; diff cells with `(+A -R)` and tinted backgrounds.
