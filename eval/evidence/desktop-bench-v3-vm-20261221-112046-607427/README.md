# hrns desktop text v3 · background · live · vm · 2026-12-21T02:25:01.745415+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5925f82d4db685d9f192714a9972fef456ed7a28
Binary SHA-256 `c42c9d4d71d00223eead521eb5052528f5f3d6863086c40c448ed9f23aa910f3`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1203.008 | 2397.577 | 2832.887 | — | 10760.286 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 709.168 | 1361.548 | 1754.85 | — | 9983.866 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 1782.375 | 4195.122 | 4338.917 | — | 20356.453 | 6 | 7 | 0 | pass |
| L4-2 | ja-JP | — | 1706.142 | 3784.349 | 3911.729 | — | 18186.389 | 5 | 7 | 0 | fail |
| L4-3 | en-US | — | 670.771 | 1384.807 | 1648.405 | — | 2446.124 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 586.619 | 1310.474 | 1555.493 | — | 2350.275 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 2076.013 | — | — | — | 6121.728 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 1845.687 | 6329.101 | 6574.217 | — | 13284.149 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | — | 3092.16 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 3167.58 | 3185.214 | 0 | 1 | 0 | fail |

- confirmation_required

- invalid_actor_command

- native state or operation mismatch
