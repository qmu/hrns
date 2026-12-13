# Source footprint refresh — 2026-11-17

At `0e9740d21`, hrns has **48,392–56,947** token-bearing nonblank source lines under
the existing Rust/Lua boundary, +95 / +97 from Nov16. This is source growth, not a reduction.
The old baseline was reproduced exactly before accepting the new count.

| Pinned source | Primary interval |
| --- | ---: |
| hrns Nov17 | 48,392–56,947 |
| Pi 1.3.0 | 107,828–108,359 |
| OpenCode 2.2.6 | 289,707 |
| Codex 0.167.1 | 975,782–976,417 |
| Claude Code | authored source unavailable |

136 of 161 selected hrns files parsed. The remaining 25 Lua files add at most 8,555
raw nonblank lines, not zero. Optional recipes add at most 2,890 lines separately,
so the primary-plus-recipes upper bound is 59,837.

Peers retain their existing pinned versions and boundary rules. Dependencies, macro expansion,
other asset extensions and feature differences are outside this interval; these physical
source counts do not establish an overall lightweightness rank or radar-score increase.

[Reproducible evidence and limitations](../../../eval/evidence/source-footprint-refresh-20261117/README.md).
The Nov15 and Nov16 reports remain unchanged.
