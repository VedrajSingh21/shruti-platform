# Hackathon submission checklist — Shruti

This is a readiness checklist, not a submission receipt or official score. Last reconciled against merged code at `c7990f34422e95957ad26be0192a96a63ca9a58f` on December 27, 2026. The [official FAQ](https://www.sarvam.ai/year-end-hackathon/faq) gives the cutoff as **Dec 30, 00:00 IST** (December 29 is the final full build day). The organizers announce final submission instructions on Discord; the progress-update form on the [official site](https://www.sarvam.ai/year-end-hackathon) is for leaderboard updates only. Use the registered participant's own account and team name; verify the organizers' latest instructions before sending anything.

## Engineering and evidence

- [x] [Public repository](https://github.com/VedrajSingh21/shruti-platform), [local quickstart](QUICKSTART.md), [architecture](ARCHITECTURE.md), [security review](SECURITY_REVIEW.md), [developer API](DEVELOPER_API.md), [full engineering report](FINAL_ENGINEERING_REPORT.md) and [current 65-case register](FINAL_ACCEPTANCE_MATRIX.md).
- [x] Prior verified exact candidate CI: PR #22 [platform](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52125954071) and [research](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52125954017); PR #24 [platform](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52129102861) and [research](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52129102856); PR #25 [platform](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52130661513); PR #26 [platform](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52130265931). Code/regression evidence includes 164 backend tests, 13 frontend unit tests, 29 routes, 76 curated API operations, schema v16, six browser workflow suites and 41 desktop/mobile route checks. Linux browser regression and Windows CI passed for the populated mobile overflow fix.
- [x] [Actual public-model evidence](DIRECT_PROVIDER_ACCEPTANCE.md): two distinct synthesized voices, genuine Saaras, actual Translate, 105B and Document AI through shared services. A fictional newsroom source revision changed 150 to 175; prior edition became stale and corrected translation, narration, ASR and contextual numerical screening completed. This is not a discovered TTS fault or an independent editorial verdict.
- [x] [Acoustic evidence](NATURALNESS_STUDY.md): generated speech and a consented private reference measured; technical gain derivative retained. Its real Saaras transcript text matched the original, not an independent semantic or naturalness verdict.
- [x] Seventeen genuine local resource exports validated, including original bytes, encoded media, stored source/transcript and evidence PDFs. An approved production ZIP remains blocked.
- [ ] Run final tree-specific CI checks, confirm exact commit and no unintended file differences, recheck clean build and health. The combined-main push workflow [52132621165](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52132621165) passed both Windows and Ubuntu including Linux browser suites for the cited merge; rerun final tree-specific CI if later changes land.
- [ ] Verify screenshots and the two-minute demo are captured from real application state with equal emphasis on the editorial and acoustic workflows. Remove credentials, private media, account identifiers, restricted configuration, provider receipts and reviewer invitation codes from any public frame or asset.
- [ ] Recheck actual local setup instructions using a clean installation. Keep provider dispatch disabled by default; private SQLite and local-account development mode must not be exposed publicly.

## Remaining acceptance prerequisites

The register is **31 actual-user/live, 20 local, 14 blocked**, not a universal accuracy or completion percentage. These blockers remain open unless independently verified evidence updates them.

| Matrix row | Requirement | Prerequisite / handling |
|---:|---|---|
| 13 | Actual supported expressive voice setting | Verify real model capabilities, exact setting and affordable authorized request; no guessing. |
| 26 | Independent editorial review | A distinct authorized fluent human must listen and submit a genuine verdict against exact current evidence. Prepared invitations are not approvals. |
| 30 | Approved production ZIP | Current exact evidence and genuine independent release approval; regenerate the package only after the gate passes. |
| 38 | Independent semantic safety after edit | Matching real ASR text exists; independent fluent listening and source-fact judgment are still needed. |
| 43 | Actual controlled baseline/variant generation | Verify preview eligibility, exact supported configuration/rate, remaining budget and reviewed plan. The current public-model pair plan is unapproved/unexecuted. |
| 44 | Actual trial transcription | Requires genuine generated trial media and verified affordable ASR. |
| 45 | Independent beta listening | Recruit genuine independent listeners; no owner or automated review substitution. |
| 46 | Justified confirmation repeats | Only if a meaningful observation warrants fresh repetitions and exact cost is authorized; otherwise document why repeats are inapplicable. |
| 47 | Actual beta evidence export | Requires genuine paired outputs and their retention, scope and review state. |
| 48 | Empirical beta product feedback | Distinguish real public ASR behavior from unverified private preview; draft feedback for authorized channel, never invent a beta defect. |
| 62 | Live Google OAuth | Authorized OAuth configuration and real callback/session verification. |
| 63 | Live GitHub OAuth | Authorized OAuth configuration and real callback/session verification. |
| 64 | Live email OTP | Authorized SMTP delivery and actual mailbox round trip. |
| 65 | Secure hosted deployment | Verified authorized infrastructure, HTTPS, storage/database safeguards and public isolation/load testing. Never expose a development tunnel or private data. |

## Final package and submission

- [ ] Select the real track at final submission. Beta Testers is contingent on honest, entitled preview work; do not pass public generation off as private-preview evidence. If a limitation persists, report it openly rather than manufacture success.
- [ ] Prepare one concise product description: responsible multilingual voice production for regional newsrooms, with source-change invalidation and measured, review-gated acoustic refinement.
- [ ] Package public-safe demo video and screenshots, links to public code and setup, and supported checks/evidence. A demo may use a genuine blocked release and clearly labeled pending independent listening. Keep personal recordings, private reports and exact restricted preview configuration out of public material.
- [ ] Verify whether any secure public working link is authorized and available. If not, the official site describes a working link **or** a demo video with clear setup steps as evidence at the shipped stage. A safe local demo is preferable to an insecure deployment or false hosting claim.
- [ ] Prepare factual technical product feedback for user review, then use only the authorized feedback channel. Do not include private identifiers, raw confidential inputs or unsupported performance conclusions.
- [ ] Check the organizer's Discord final form, confirm actual participant/team registration and enter only verified products/languages/results. The leaderboard progress form is separate from final submission.
- [ ] Reserve time before midnight IST on December 29 for final review and actual submission receipt. Record confirmation only after it genuinely occurs.

**Brand:** Listen deeper. Tell better stories.  
**Product promise:** Every language. Every voice. The same facts.  
**Pitch:** Generate with Sarvam. Verify and publish with Shruti.

These lines describe the product objective, not universal verified language coverage, guarantee of accuracy, or automatic publishing.
