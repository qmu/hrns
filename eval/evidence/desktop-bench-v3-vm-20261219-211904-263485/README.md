# hrns desktop text v3 · background · offline · vm · 2026-12-19T12:22:07.136074+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3db45b2d0122af556a203e097ac5f89593167702
Binary SHA-256 `30b5ae2c614f072f42898699060743654ff264f7868aac58a1382088cccc0126`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 3792.311 | 3886.976 | 4346.762 | — | 4509.444 | 1 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 623.245 | 633.446 | — | — | 933.805 | 1 | 0 | 1 | fail |
| L4-2 | en-US | — | 695.11 | 707.216 | 943.559 | — | 5199.677 | 5 | 0 | 0 | pass |
| L4-2 | ja-JP | — | 483.931 | 484.27 | 617.305 | — | 4810.795 | 5 | 0 | 0 | pass |
| L4-3 | en-US | — | — | — | — | — | 892.661 | 1 | 0 | 0 | fail |
| L4-3 | ja-JP | — | — | — | — | — | 918.127 | 1 | 0 | 0 | fail |
| L4-4 | en-US | — | 500.474 | 512.459 | 769.194 | — | 3486.414 | 7 | 0 | 2 | pass |
| L4-4 | ja-JP | — | 458.146 | 471.071 | 701.954 | — | 3372.615 | 7 | 0 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 469.362 | 478.762 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 410.26 | 421.904 | 0 | 1 | 0 | pass |

- overlay_draw_timeout

- unsupported_background
