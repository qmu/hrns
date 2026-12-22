# hrns desktop text v3 · background · live · vm · 2026-12-22T07:20:08.820534+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision bbd191573129d00b0bf2f9bc7e11b3c4f6f1e6a5
Binary SHA-256 `41b5965628559defd11a656a8ba77e9315480a24a70b301b24dd3bfd1073d29d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1156.122 | 2458.273 | 3116.052 | — | 7949.309 | 3 | 1 | 0 | fail |
| L4-1 | ja-JP | — | 1971.411 | 2720.634 | 3135.451 | — | 7788.579 | 3 | 1 | 3 | fail |
| L4-2 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L4-2 | ja-JP | — | 9587.174 | 13633.283 | 13785.209 | — | 30760.38 | 9 | 9 | 0 | fail |
| L4-3 | en-US | — | 906.528 | 1620.828 | 1896.216 | — | 2601.124 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 817.016 | 1531.616 | 1803.602 | — | 2530.121 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 1885.304 | 5512.528 | 5742.678 | — | 12500.721 | 5 | 4 | 0 | pass |
| L4-4 | ja-JP | — | 1702.864 | 4891.642 | 5122.482 | — | 11976.116 | 5 | 4 | 0 | pass |
| L4-5 | en-US | — | — | — | — | 1868.091 | 1881.723 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 1904.513 | 1927.39 | 0 | 1 | 0 | fail |

- completion_unconfirmed

- native state or operation mismatch

- overlay_draw_timeout

- unsupported_background
