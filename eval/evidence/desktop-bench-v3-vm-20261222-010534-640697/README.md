# hrns desktop text v3 · background · live · vm · 2026-12-21T16:08:40.699785+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3f4ae4084babcf6eccae58fd96441b9c7b288613
Binary SHA-256 `202edaa8592fe742a4ac988fb05c67fa780c6646a33971dda13debfd0982bc4c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 6564.053 | 8861.566 | 9026.424 | — | 71457.358 | 22 | 23 | 0 | fail |
| L5-1 | ja-JP | — | 6123.258 | 8637.811 | 8804.156 | — | 69920.705 | 22 | 23 | 0 | fail |
| L5-2 | en-US | — | 8253.099 | 11855.34 | 12000.238 | — | 12094.747 | 4 | 5 | 0 | fail |
| L5-2 | ja-JP | — | 8659.812 | 11526.006 | 11656.346 | — | 11734.826 | 4 | 5 | 0 | fail |
| L5-3 | en-US | — | 5120.641 | 8951.029 | 9096.478 | — | 34175.608 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 5956.833 | 10040.895 | 10186.437 | — | 41736.879 | 10 | 11 | 0 | fail |
| L5-4 | en-US | — | 1902.27 | — | — | — | 5314.095 | 1 | 2 | 0 | fail |
| L5-4 | ja-JP | — | 2224.464 | — | — | — | 4536.267 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 5218.626 | 13447.848 | 13591.914 | — | 31048.491 | 6 | 7 | 0 | fail |
| L5-5 | ja-JP | — | 5623.364 | 13026.35 | 13164.707 | — | 22178.355 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- coexistence_violation

- completion_unconfirmed

- confirmation_required

- not_all_requests_checked
