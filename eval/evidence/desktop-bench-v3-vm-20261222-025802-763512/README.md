# hrns desktop text v3 · background · live · vm · 2026-12-21T18:02:54.166312+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1cef356a7e21843972098e2d5e43395446c947eb
Binary SHA-256 `eedac034527c041bc43f2cecd7ebff93bd71500db98f1d394501e8ae67c98911`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2647.44 | 3649.439 | 4068.767 | — | 14050.559 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 1516.379 | 2167.079 | 2556.595 | — | 14000.063 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 2147.54 | 4382.814 | 4509.707 | — | 17227.666 | 5 | 7 | 0 | fail |
| L4-2 | ja-JP | — | 1897.687 | 4288.351 | 4429.425 | — | 18522.882 | 5 | 7 | 0 | fail |
| L4-3 | en-US | — | 716.364 | 1433.867 | 1680.88 | — | 2448.039 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 819.673 | 1539.614 | 1791.56 | — | 2573.773 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 1755.908 | — | — | — | 4915.201 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 2143.721 | — | — | — | 5593.033 | 1 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 2088.954 | 2100.22 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 2772.421 | 2808.354 | 0 | 1 | 0 | pass |

- confirmation_required
