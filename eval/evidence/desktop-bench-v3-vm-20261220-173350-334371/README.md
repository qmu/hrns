# hrns desktop text v3 · background · offline · vm · 2026-12-20T08:36:44.357263+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision da25e13da5aa41bdbbbb73831021ff686bbfaf76
Binary SHA-256 `4d6e3c72589dd46aac5bddfb8e2db8126ca9b10bb912ae5de1d31c0d0e1d8e1e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2854.356 | 2973.743 | 3439.016 | — | 5247.968 | 5 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 557.728 | 570.487 | 968.467 | — | 3262.601 | 6 | 0 | 6 | pass |
| L4-2 | en-US | — | 627.484 | 637.681 | 781.112 | — | 5026.868 | 5 | 0 | 0 | pass |
| L4-2 | ja-JP | — | 921.136 | 944.402 | 1079.295 | — | 5415.037 | 5 | 0 | 0 | pass |
| L4-3 | en-US | — | 707.974 | 721.352 | 1363.947 | — | 2016.51 | 3 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 524.119 | 524.797 | 757.314 | — | 1260.701 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 507.705 | 518.305 | 760.551 | — | 3488.999 | 7 | 0 | 2 | pass |
| L4-4 | ja-JP | — | 476.666 | 487.432 | 723.493 | — | 3409.229 | 7 | 0 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 442.1 | 454.116 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 464.02 | 474.847 | 0 | 1 | 0 | pass |

- overlay_draw_timeout
