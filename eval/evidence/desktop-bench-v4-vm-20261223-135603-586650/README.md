# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T04:56:35.393336+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1596.722 | 1597.221 | 1772.658 | — | 9697.186 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1429.994 | 1431.999 | 1610.599 | — | 9872.776 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 551.904 | 591.851 | 752.164 | 10333.518 | 10346.841 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 555.557 | 592.112 | 738.43 | 10321.058 | 10340.728 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9303.801 | 9304.227 | 9575.992 | — | 10029.721 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6356.818 | 6372.089 | 6636.783 | — | 7370.922 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 533.957 | 611.468 | 809.571 | — | 3897.202 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 516.866 | 594.232 | 805.223 | — | 3904.406 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 581.037 | 614.649 | 782.36 | — | 5107.875 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 524.92 | 555.837 | 765.0 | — | 6044.72 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1772.658 | 2306.751 | 861.257 | 947.269 | 9697.186 | — | — | — |
| L7-1 | ja-JP | 1610.599 | 2198.121 | 830.675 | 1014.093 | 9872.776 | — | — | — |
| L7-2 | en-US | -9252.655 | -6851.485 | 2857.61 | 3971.019 | 10346.841 | 342.022 | — | — |
| L7-2 | ja-JP | -9270.157 | -6867.003 | 2876.67 | 4032.628 | 10340.728 | 332.141 | — | — |
| L7-3 | en-US | 9575.992 | 10016.543 | 782.012 | 8962.67 | 10029.721 | — | 458.237 | — |
| L7-3 | ja-JP | 6636.783 | 7357.567 | 1072.864 | 5970.264 | 7370.922 | — | 528.301 | — |
| L7-4 | en-US | 809.571 | 1540.998 | 1274.046 | 1278.858 | 3897.202 | — | — | — |
| L7-4 | ja-JP | 805.223 | 1696.445 | 1284.914 | 1421.853 | 3904.406 | — | — | — |
| L7-5 | en-US | 782.36 | 1448.257 | 762.36 | 1085.193 | 5107.875 | — | — | 69.914 |
| L7-5 | ja-JP | 765.0 | 1444.961 | 988.806 | 1167.034 | 6044.72 | — | — | 85.043 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
