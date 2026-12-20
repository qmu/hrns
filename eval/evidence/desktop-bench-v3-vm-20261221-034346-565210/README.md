# hrns desktop text v3 · background · live · vm · 2026-12-20T18:48:21.527533+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 58f1ef0691a07f35fcab8aab43622e2031cbf17a
Binary SHA-256 `240776441678ffdf26f81f81acbef725dd33460fe222549a0c4d9216c0a2b17f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2289.475 | 3268.504 | 3667.324 | — | 11787.306 | 5 | 2 | 0 | fail |
| L4-1 | ja-JP | — | 1122.549 | 1781.497 | 2205.437 | — | 10535.629 | 5 | 2 | 3 | fail |
| L4-2 | en-US | — | 2429.281 | 4384.822 | 4548.643 | — | 4714.791 | 1 | 2 | 0 | fail |
| L4-2 | ja-JP | — | 2995.526 | 5437.846 | 5582.993 | — | 5735.261 | 1 | 2 | 0 | fail |
| L4-3 | en-US | — | 1103.081 | 1819.056 | 2135.155 | — | 3407.519 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 1092.433 | 1810.415 | 2082.632 | — | 3142.218 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 2168.993 | 7436.286 | 7677.005 | — | 15201.071 | 5 | 4 | 2 | pass |
| L4-4 | ja-JP | — | 2677.42 | 6952.723 | 7181.879 | — | 15266.649 | 5 | 4 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 4649.105 | 4679.707 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | — | 3594.692 | 0 | 1 | 0 | fail |

- confirmation_required

- effect_not_observed

- invalid_actor_command
