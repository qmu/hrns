# hrns desktop text v4 · background + drive · offline · vm · 2026-12-22T19:22:51.158425+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1256.81 | 1264.268 | 1449.666 | — | 9267.807 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 2232.286 | 2234.606 | 2411.469 | — | 11117.132 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 536.164 | 575.273 | 736.441 | 10347.818 | 10359.879 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 493.374 | 525.61 | 681.419 | 10355.754 | 10368.966 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9321.498 | 9321.998 | 9588.444 | — | 10019.862 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6199.589 | 6200.241 | 6489.733 | — | 6940.554 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 592.154 | 657.516 | 851.678 | — | 4582.907 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 710.266 | 799.06 | 1078.625 | — | 4545.585 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 605.609 | 644.754 | 824.973 | — | 5902.923 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 644.925 | 689.887 | 882.401 | — | 6197.763 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1449.666 | 2017.412 | 897.941 | 940.647 | 9267.807 | — | — | — |
| L7-1 | ja-JP | 2411.469 | 2979.388 | 870.636 | 1101.765 | 11117.132 | — | — | — |
| L7-2 | en-US | -9274.51 | -6860.646 | 2876.565 | 3984.501 | 10359.879 | 348.928 | — | — |
| L7-2 | ja-JP | -9341.458 | -6881.682 | 2883.388 | 3949.463 | 10368.966 | 346.089 | — | — |
| L7-3 | en-US | 9588.444 | 10002.221 | 775.637 | 8579.333 | 10019.862 | — | 479.055 | — |
| L7-3 | ja-JP | 6489.733 | 6905.03 | 810.379 | 5758.463 | 6940.554 | — | 383.102 | — |
| L7-4 | en-US | 851.678 | 1856.765 | 1354.125 | 1589.209 | 4582.907 | — | — | — |
| L7-4 | ja-JP | 1078.625 | 1867.583 | 1464.748 | 1467.536 | 4545.585 | — | — | — |
| L7-5 | en-US | 824.973 | 1354.869 | 980.646 | 1046.038 | 5902.923 | — | — | 85.963 |
| L7-5 | ja-JP | 882.401 | 1596.99 | 1014.713 | 1212.77 | 6197.763 | — | — | 112.619 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
