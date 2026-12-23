# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T13:04:17.316763+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1419.94 | 1427.939 | 1597.561 | — | 9579.979 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1841.516 | 1844.079 | 2013.133 | — | 9398.346 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 560.027 | 601.165 | 749.308 | 10398.251 | 10415.187 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 506.728 | 552.119 | 708.274 | 10389.701 | 10401.673 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9359.136 | 9371.97 | 9646.007 | — | 10355.219 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6328.468 | 6345.234 | 6627.534 | — | 7255.769 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 619.85 | 691.113 | 932.456 | — | 4178.242 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 554.662 | 620.845 | 817.062 | — | 3919.896 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 605.74 | 643.03 | 841.139 | — | 5494.857 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 537.145 | 588.203 | 744.19 | — | 5384.931 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1597.561 | 2179.636 | 866.553 | 989.914 | 9579.979 | — | — | — |
| L7-1 | ja-JP | 2013.133 | 2536.689 | 797.556 | 899.157 | 9398.346 | — | — | — |
| L7-2 | en-US | -9289.388 | -6889.382 | 2863.1 | 4054.876 | 10415.187 | 376.491 | — | — |
| L7-2 | ja-JP | -9302.575 | -6837.316 | 2908.369 | 3937.06 | 10401.673 | 390.824 | — | — |
| L7-3 | en-US | 9646.007 | 10336.132 | 1058.238 | 8965.465 | 10355.219 | — | 540.413 | — |
| L7-3 | ja-JP | 6627.534 | 7240.218 | 982.567 | 5983.431 | 7255.769 | — | 520.824 | — |
| L7-4 | en-US | 932.456 | 1881.867 | 1176.142 | 1585.233 | 4178.242 | — | — | — |
| L7-4 | ja-JP | 817.062 | 1590.26 | 1312.381 | 1366.164 | 3919.896 | — | — | — |
| L7-5 | en-US | 841.139 | 1357.652 | 962.629 | 990.686 | 5494.857 | — | — | 54.201 |
| L7-5 | ja-JP | 744.19 | 1273.673 | 835.875 | 1009.135 | 5384.931 | — | — | 82.949 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
