# hrns desktop text v3 · background · live · vm · 2026-12-20T15:16:23.403192+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 49fd7d4f2b524e0af62d367750043dc5f69f3962
Binary SHA-256 `c0c4665447988f83a49f114e7a565d3012fe86fb288c97294e83698cfa4ca898`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1313.501 | 2216.408 | 2622.695 | — | 11068.348 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 904.54 | 1553.576 | 1944.022 | — | 11155.355 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 1808.346 | 2919.104 | 3051.108 | — | 53703.15 | 12 | 22 | 0 | fail |
| L4-2 | ja-JP | — | 3924.978 | 5129.55 | 5256.94 | — | 50485.146 | 10 | 22 | 0 | fail |
| L4-3 | en-US | — | 654.872 | 1370.772 | 2544.974 | — | 3280.189 | 4 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 742.052 | 1458.763 | — | — | 2775.313 | 3 | 0 | 0 | fail |
| L4-4 | en-US | — | 1672.49 | 7107.863 | 7340.025 | — | 27482.033 | 7 | 7 | 2 | pass |
| L4-4 | ja-JP | — | 2561.978 | 8297.848 | 8531.877 | — | 30455.739 | 9 | 10 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 1529.69 | 1552.173 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | — | 1591.67 | 0 | 1 | 0 | fail |

- invalid_actor_command

- step_limit

- unsupported_background
