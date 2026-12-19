# hrns desktop text v3 · background · offline · vm · 2026-12-19T20:57:20.896278+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6dafcd40e0a27c8d3c992c1d1d38e3b4ff956ab5
Binary SHA-256 `0af01dac1d990b5fadb35f95433d3aaced7e1885aca5948f565e985cd604c08d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1825.765 | 1929.32 | 2375.03 | — | 3902.834 | 5 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 583.803 | 589.347 | 996.211 | — | 2398.214 | 5 | 0 | 4 | fail |
| L4-2 | en-US | — | 565.902 | 576.791 | 719.205 | — | 4733.625 | 5 | 0 | 0 | pass |
| L4-2 | ja-JP | — | 552.692 | 563.178 | 702.258 | — | 4769.335 | 5 | 0 | 0 | pass |
| L4-3 | en-US | — | 1064.28 | 1075.434 | 1304.264 | — | 1777.583 | 2 | 0 | 2 | pass |
| L4-3 | ja-JP | — | 475.778 | 486.441 | 715.493 | — | 1190.316 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 510.298 | 520.883 | 748.339 | — | 3448.693 | 7 | 0 | 2 | pass |
| L4-4 | ja-JP | — | 506.062 | 506.391 | 738.064 | — | 3455.403 | 7 | 0 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 436.521 | 446.653 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 397.642 | 410.803 | 0 | 1 | 0 | pass |

- unsupported_background
