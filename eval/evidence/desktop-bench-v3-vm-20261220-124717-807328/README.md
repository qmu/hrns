# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T03:50:01.217478+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 491f28c177291b188fbc67555dee55a486aa0962
Binary SHA-256 `0dec2799657ded4d2fb371f526057069ce5c0c698ef0d7b22e09d87ca4be6732`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1596.689 | 1604.668 | 2312.297 | — | 10019.657 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1863.114 | 1865.137 | 2011.327 | — | 9884.491 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 483.158 | 507.114 | 649.506 | 10174.759 | 10185.55 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 475.207 | 491.458 | 631.125 | 10246.53 | 10258.462 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9374.38 | 9383.893 | 9609.001 | — | 10376.738 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 7154.607 | 7164.796 | 7393.921 | — | 7876.182 | 8 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 468.328 | 514.068 | 714.949 | — | 1601.864 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 492.651 | 541.131 | 735.015 | — | 1587.302 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 540.076 | 570.748 | 720.799 | — | 5383.792 | 12 | 0 | 11 | pass |
| L7-5 (drive) | ja-JP | — | 554.105 | 588.317 | 748.501 | — | 4866.25 | 12 | 0 | 14 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2312.297 | 2939.307 | 855.255 | 934.617 | 10019.657 | — | — | — |
| L7-1 | ja-JP | 2011.327 | 2624.752 | 839.917 | 984.497 | 9884.491 | — | — | — |
| L7-2 | en-US | -9353.72 | -8658.555 | 945.379 | 1127.904 | 10185.55 | 182.324 | — | — |
| L7-2 | ja-JP | -9409.823 | -8864.726 | 910.234 | 1133.079 | 10258.462 | 217.514 | — | — |
| L7-3 | en-US | 9609.001 | 10366.063 | 1096.043 | 1157.373 | 10376.738 | — | 505.146 | — |
| L7-3 | ja-JP | 7393.921 | 7866.614 | 1106.505 | 1152.573 | 7876.182 | — | 1289.981 | — |
| L7-4 | en-US | 714.949 | — | 1342.641 | 1342.641 | 1601.864 | — | — | — |
| L7-4 | ja-JP | 735.015 | — | 1311.983 | 1311.983 | 1587.302 | — | — | — |
| L7-5 | en-US | 720.799 | 1422.162 | 925.585 | 1091.472 | 5383.792 | — | — | 55.15 |
| L7-5 | ja-JP | 748.501 | 1440.184 | 754.255 | 1109.979 | 4866.25 | — | — | 63.687 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
