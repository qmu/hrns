# hrns desktop text v3 · background · offline · vm · 2026-12-19T19:30:20.940283+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a7ffc9c32ef0731d4040d9d98caff6bfc610430b
Binary SHA-256 `00bf245836c5d4d742c00811470c077f5f6c04574cd92887698e948fd1ba24b3`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 910.566 | 920.52 | 1074.426 | — | 11234.196 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1532.606 | 1538.844 | 1683.287 | — | 11549.811 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1175.385 | 1175.831 | 1320.618 | — | 4402.905 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1561.778 | 1562.203 | 1701.808 | — | 5128.024 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 909.069 | 915.033 | 1042.295 | — | 5329.477 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 1000.941 | 1001.398 | 1130.874 | — | 5470.739 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 682.489 | 694.201 | 846.672 | — | 7855.207 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 476.196 | 488.816 | 632.679 | — | 6232.61 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 803.737 | 811.415 | 939.475 | — | 2831.302 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 708.407 | 715.204 | 846.759 | — | 2748.836 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
