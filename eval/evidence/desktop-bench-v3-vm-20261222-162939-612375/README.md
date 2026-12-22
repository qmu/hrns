# hrns desktop text v3 · background + drive · live · vm · 2026-12-22T07:30:18.770152+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision bbd191573129d00b0bf2f9bc7e11b3c4f6f1e6a5
Binary SHA-256 `41b5965628559defd11a656a8ba77e9315480a24a70b301b24dd3bfd1073d29d`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 7135.513 | 9488.817 | 9664.515 | — | 58504.244 | 22 | 21 | 0 | fail (completion_unconfirmed) |
| L7-1 (background) | ja-JP | — | 8379.991 | 10833.102 | 11049.048 | — | 58873.42 | 22 | 21 | 0 | fail (completion_unconfirmed) |
| L7-2 (background) | en-US | — | 1188.742 | 4349.351 | 4509.428 | — | 56622.647 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 2045.367 | 5095.218 | 5239.369 | — | 66098.148 | 24 | 21 | 0 | fail (step_limit) |
| L7-3 (background) | en-US | — | 651.253 | 1310.544 | 9397.185 | — | 9896.648 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 694.325 | 1347.928 | 6432.745 | — | 6906.565 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 4631.677 | — | — | — | 9120.843 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-4 (drive) | ja-JP | — | 5069.394 | 10196.267 | 10476.972 | — | 11500.334 | 1 | 2 | 2 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 4610.831 | 8383.613 | 8645.871 | — | 13980.144 | 3 | 4 | 6 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 2653.127 | 7984.589 | 8218.177 | — | 16688.766 | 3 | 4 | 6 | fail (confirmation_required) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 9664.515 | 10624.722 | 4668.009 | 6526.012 | 58504.244 | — | — | — |
| L7-1 | ja-JP | 11049.048 | 12148.581 | 4695.452 | 6112.448 | 58873.42 | — | — | — |
| L7-2 | en-US | -5523.56 | -2597.946 | 2492.226 | 2940.854 | 56622.647 | 46589.659 | — | — |
| L7-2 | ja-JP | -4778.122 | -2777.194 | 3539.815 | 3806.69 | 66098.148 | 56080.657 | — | — |
| L7-3 | en-US | 9397.185 | 9857.079 | 9531.182 | 9531.182 | 9896.648 | — | 293.997 | — |
| L7-3 | ja-JP | 6432.745 | 6890.343 | 6534.289 | 6534.289 | 6906.565 | — | 322.919 | — |
| L7-4 | en-US | — | — | 8696.048 | 8696.048 | 9120.843 | — | — | — |
| L7-4 | ja-JP | 10476.972 | — | 11058.576 | 11058.576 | 11500.334 | — | — | — |
| L7-5 | en-US | 8645.871 | 10034.072 | 3841.691 | 9289.54 | 13980.144 | — | — | — |
| L7-5 | ja-JP | 8218.177 | — | 7317.082 | 8599.268 | 16688.766 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- confirmation_required

- outside_or_unobserved_canvas_input

- step_limit
