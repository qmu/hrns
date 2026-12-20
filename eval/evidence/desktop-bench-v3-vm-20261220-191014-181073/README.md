# hrns desktop text v3 · background + drive · live · vm · 2026-12-20T10:12:57.238135+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 65f37dd9ccc17e3a34e0a69dfab094aeef23e662
Binary SHA-256 `53428101fbcbde76625b14a43485e7519f5447591689625c4c6e041ef63185d2`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | — | — | — | — | 5622.381 | 2 | 2 | 0 | fail (invalid_actor_command) |
| L7-1 (background) | ja-JP | — | — | — | — | — | 1929.361 | 1 | 1 | 0 | fail (app_not_bound) |
| L7-2 (background) | en-US | — | 1369.898 | 3168.991 | 3304.575 | — | 4253.266 | 2 | 1 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 1301.131 | 3216.498 | 3355.734 | — | 4363.229 | 2 | 2 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 535.95 | 1191.829 | 1429.378 | — | 12720.701 | 8 | 5 | 0 | fail (early_on) |
| L7-3 (background) | ja-JP | — | 613.149 | 1272.093 | 1495.226 | — | 10525.129 | 6 | 4 | 0 | fail (early_on) |
| L7-4 (drive) | en-US | — | 2006.928 | 3257.837 | 3478.696 | — | 4376.324 | 1 | 2 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 3619.331 | 5051.834 | 5262.472 | — | 6189.092 | 1 | 2 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | — | — | — | — | 2237.646 | 1 | 1 | 1 | fail (invalid_actor_command) |
| L7-5 (drive) | ja-JP | — | — | — | — | — | 2006.103 | 1 | 1 | 1 | fail (invalid_actor_command) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 1717.302 | 3489.109 | 5622.381 | — | — | — |
| L7-1 | ja-JP | — | — | 1475.143 | 1475.143 | 1929.361 | — | — | — |
| L7-2 | en-US | — | — | 3567.074 | 3567.074 | 4253.266 | — | — | — |
| L7-2 | ja-JP | — | — | 4076.895 | 4076.895 | 4363.229 | — | — | — |
| L7-3 | en-US | 1429.378 | — | 1879.33 | 2576.623 | 12720.701 | — | -7690.244 | — |
| L7-3 | ja-JP | 1495.226 | — | 2239.936 | 3109.499 | 10525.129 | — | -4613.701 | — |
| L7-4 | en-US | 3478.696 | — | 4099.064 | 4099.064 | 4376.324 | — | — | — |
| L7-4 | ja-JP | 5262.472 | — | 5911.589 | 5911.589 | 6189.092 | — | — | — |
| L7-5 | en-US | — | — | 1868.712 | 1868.712 | 2237.646 | — | — | — |
| L7-5 | ja-JP | — | — | 1659.921 | 1659.921 | 2006.103 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- app_not_bound

- early_on

- invalid_actor_command

- outside_or_unobserved_canvas_input

- unsupported_streaming_text
