# hrns desktop text v3 · background · live · vm · 2026-12-22T05:57:28.281201+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 35d12bc7f20d105a3bdcb0174d1b9c7d1e3a03c9
Binary SHA-256 `c60e48016710c8089307aa6ea625d2e080f8a60a0b168cea96feb49333de1bc2`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1203.87 | 1854.051 | 2253.279 | — | 10108.987 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 788.592 | 1435.941 | 1822.052 | — | 9502.121 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 2096.681 | 5074.815 | 5209.22 | — | 18800.004 | 6 | 7 | 0 | pass |
| L4-2 | ja-JP | — | 1727.556 | 4489.067 | 4619.302 | — | 19241.666 | 6 | 7 | 0 | pass |
| L4-3 | en-US | — | 929.144 | 1645.337 | 1909.729 | — | 2625.709 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 932.775 | 1648.334 | 1914.351 | — | 2736.28 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 2149.197 | 4541.38 | 4770.773 | — | 12210.054 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 1554.992 | 4553.601 | 4837.149 | — | 11976.184 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 1879.931 | 1893.227 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 3103.583 | 3124.672 | 0 | 1 | 0 | fail |

- native state or operation mismatch
