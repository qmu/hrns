# hrns desktop text v4 · background + drive · offline · vm · 2026-12-26T08:32:04.250055+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0a0727729ffb2f38089095ebcaf2ea4c8c28f2b4
Binary SHA-256 `22b69abc5b9018131c632b3c13930bc08d53d8d804ec84b92bb0083be8bb968c`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1264.721 | 1271.772 | 1444.153 | — | 10689.25 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 2513.934 | 2518.073 | 2770.825 | — | 14736.918 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 1282.55 | 1440.796 | 1682.584 | 10527.265 | 10563.501 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 1396.012 | 1531.104 | 1679.97 | 10639.571 | 10674.731 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 10006.964 | 10025.959 | 10470.189 | — | 11009.746 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 7106.452 | 7123.063 | 7349.892 | — | 7992.828 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 1327.106 | 1605.905 | 1914.38 | — | 7654.373 | 8 | 0 | 8 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 1152.681 | 1355.343 | 1603.37 | — | 5979.265 | 8 | 0 | 8 | pass | True | False |
| L7-5 (drive) | en-US | — | 1178.812 | 1225.806 | 1385.856 | — | 8373.23 | 6 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 1141.03 | 1194.045 | 1378.986 | — | 7182.921 | 6 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1444.153 | 2020.018 | 868.415 | 1297.9 | 10689.25 | — | — | — |
| L7-1 | ja-JP | 2770.825 | 3476.562 | 1009.723 | 1514.949 | 14736.918 | — | — | — |
| L7-2 | en-US | -8337.952 | -6889.625 | 2335.484 | 3817.247 | 10563.501 | 542.965 | — | — |
| L7-2 | ja-JP | -8353.721 | -6758.209 | 2582.553 | 3885.03 | 10674.731 | 641.04 | — | — |
| L7-3 | en-US | 10470.189 | 10971.119 | 1549.327 | 8555.608 | 11009.746 | — | 1267.025 | — |
| L7-3 | ja-JP | 7349.892 | 7958.952 | 1147.581 | 1420.67 | 7992.828 | — | 1233.435 | — |
| L7-4 | en-US | 1914.38 | 3381.863 | 2628.355 | 2905.039 | 7654.373 | — | — | — |
| L7-4 | ja-JP | 1603.37 | 2499.891 | 1758.304 | 1825.04 | 5979.265 | — | — | — |
| L7-5 | en-US | 1385.856 | 2006.779 | 1320.567 | 1484.861 | 8373.23 | — | — | 134.739 |
| L7-5 | ja-JP | 1378.986 | 2058.915 | 1068.988 | 1417.265 | 7182.921 | — | — | 85.817 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
