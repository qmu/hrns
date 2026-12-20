# hrns desktop text v3 · background · live · vm · 2026-12-20T13:07:35.009621+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 8cb539f317110c3f9bec4f84940d08e2139265f2
Binary SHA-256 `08587f0d51ec79094a13f5ccb242cc6b0b9b6a67931cf94fc9af594a0cc6bec8`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | 4349.854 | 2 | 2 | 0 | fail |
| L5-1 | ja-JP | — | 6405.843 | 9495.032 | 9651.319 | — | 25460.241 | 9 | 9 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 2884.45 | 1 | 1 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 2798.18 | 1 | 1 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | 2093.516 | 1 | 1 | 0 | fail |
| L5-3 | ja-JP | — | — | — | — | — | 2055.526 | 1 | 1 | 0 | fail |
| L5-4 | en-US | — | 3806.611 | 6024.48 | 6148.921 | — | 36950.253 | 9 | 10 | 0 | fail |
| L5-4 | ja-JP | — | 7569.622 | 8969.238 | 9091.44 | — | 18002.142 | 6 | 6 | 0 | fail |
| L5-5 | en-US | — | 8138.256 | 9438.294 | 9566.174 | — | 15899.167 | 6 | 7 | 0 | pass |
| L5-5 | ja-JP | — | — | — | — | — | 4485.817 | 2 | 2 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- invalid_actor_command

- not_all_requests_checked

- unsupported_background
