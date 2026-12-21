# hrns desktop text v3 · background · live · vm · 2026-12-21T17:26:25.552502+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 80db60bc091e514ba37472f7a32545f4c48b13e3
Binary SHA-256 `8054d857dd3e6461226702e80acbef5b453bec2cec28bdc82f8512510107cd38`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1459.588 | 2439.645 | 3013.952 | — | 11026.957 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 637.606 | 1286.687 | 1679.765 | — | 10162.867 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 1875.558 | 4031.503 | 4162.085 | — | 18723.665 | 5 | 7 | 0 | fail |
| L4-2 | ja-JP | — | 2366.517 | 4545.161 | 4675.171 | — | 17648.231 | 5 | 7 | 0 | fail |
| L4-3 | en-US | — | 777.545 | 1497.681 | 1768.068 | — | 2682.595 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 631.063 | 1349.583 | 1616.544 | — | 2272.162 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 1710.64 | — | — | — | 6360.13 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 2084.521 | — | — | — | 6090.874 | 1 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 2267.136 | 2289.737 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 2701.154 | 2739.627 | 0 | 1 | 0 | fail |

- confirmation_required

- native state or operation mismatch
