# Responsive browser audit (27 Dec 2026)

This is a real Windows Chrome navigation/layout audit of the production Next.js build, based on merged main `c7990f3` and the targeted layout changes accompanying this report. A separate loopback FastAPI server used a disposable database; no provider credentials, private recording, or reviewer invitation was exposed or needed for the responsive test. Audio used an artificial local calibration fixture only for layout testing. An isolated SQLite backup of the fictional newsroom QA source was used separately for the public-safe stored-evidence screenshots; both recordings are actual generated fictional narration, never the human reference. All new provider dispatches remained disabled.

## Matrix

Fourteen routes were visited at each of six viewport sizes. Library and Studio opened persisted long-label recording and draft details. On the final pass, Anatomy and Comparison selected the saved long-name recording, exercising their populated UI. A page-level horizontal overflow check compared the document scroll width to the viewport width. Mount-time network settled and same-origin HTTP status, JavaScript errors, and API request errors were recorded. These are navigation, local state selection and layout checks; not a claim that every possible interaction or hosted/provider workflow was independently tested.

| Viewport (CSS px) | Routes visited | HTTP 200 | Horizontal-overflow failures | Uncaught page errors | API errors |
| --- | ---: | ---: | ---: | ---: | ---: |
| 320 × 900 | 14 | 14 | 0 | 0 | 0 |
| 390 × 844 | 14 | 14 | 0 | 0 | 0 |
| 768 × 1024 | 14 | 14 | 0 | 0 | 0 |
| 1024 × 900 | 14 | 14 | 0 | 0 | 0 |
| 1440 × 960 | 14 | 14 | 0 | 0 | 0 |
| 1920 × 1080 | 14 | 14 | 0 | 0 | 0 |
| **Total** | **84** | **84** | **0** | **0** | **0** |

Routes: homepage, dashboard, Audio Library, Voice Studio, Speech Verification, Voice Anatomy, Comparison Lab, Beta Testing Lab, Reports Center, production exports, transcription, refinement, Editorial Agent and API Playground. All 84 final navigations rendered the expected route; no new provider jobs appeared in the disposable database. The copied fictional newsroom database also retained its original provider-job count after the local Anatomy measurement and generated-only comparison.

## Defects found and corrected

The baseline had three genuine page-width failures despite 84 successful HTTP responses and no uncaught/API errors. They were observed at 320 and 390 pixels after loading persisted long labels. The earlier Library and Studio fixes were retained, and both routes stayed within viewport width.

| Baseline route / viewport | Before (excess CSS px) | Final (excess CSS px) | Correction |
| --- | ---: | ---: | --- |
| Voice Anatomy / 320 px | 57 | 0 | Constrain native file upload control and wrap selected long label. |
| Comparison Lab / 320 px | 417 | 0 | Explicit minimum-zero one-column grid track; constrain card width and wrap long recording labels. |
| Comparison Lab / 390 px | 347 | 0 | Same grid and populated-control fix. |

The fix does not hide overflow globally, truncate recordings, remove controls, alter review gates, change model output, or redesign the interface. `scripts/smoke_routes.py` now also selects the actual saved long-name calibration fixture in Anatomy and Comparison at 320 and 390 px and asserts the selected recording and document width. Existing offline browser flows and the public source boundary remain required CI gates.

## Screenshot scope

The [README gallery](../README.md#actual-workspace-screenshots) contains real viewport images of the built website. Empty entry screens are labeled as such; they do not establish successful provider or export operations. The three stored-evidence screenshots depict the actual fictional 150-to-175 source correction, measured acoustic characteristics from the revised generated narration, and a generated-only A/B measurement comparison of the two different source wordings. No independent review, human speech comparison outcome, perceptual improvement or private preview result is asserted. All images were visually inspected and contain only visible public-safe fictional or empty UI content; PNGs contain only image data/header chunks. No raw audio, databases, account identities, invite tokens, provider credentials, or confidential labels are published in the gallery.
