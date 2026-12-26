# Evidence-led research workflow

The debugging goal is to learn whether a controlled change in a fictional Indian-language script causes a spoken semantic error, distinguish evidence from possible pipeline/checker errors, and test a reproducible candidate correction. See [the product vision](PRODUCT_VISION.md). This is not a leaderboard of voice quality, a clinical tool or a claim that a model is accurate.

## Offline preparation

1. Sign in to the local workspace; use the Hub benchmark catalog or Studio. The included catalog has three quick examples and nine eligible synthetic pilot cases. The held case is excluded.
2. Choose one variable and keep language, voice, expression and pace fixed. Inspect both exact written scripts and critical values. The deterministic checker evaluates typed statements, not audio; two matching written amounts do not prove the synthesized speech is correct.
3. Save one draft (or use the local [agent](../backend/AGENT.md) to propose and approve it). Record the checksum, case ID and settings.

## First actual pair

Live calls are disabled by default. Only enable them if you have authorized provider access, independently reviewed exact scripts and settings, fictional permitted inputs, and have personally verified enough free credits with no billing liability.

See [private provider setup](../backend/README.md#private-provider-settings-optional) for server-only environment names. Use the organizer-authorized identifiers privately. Never publish the model's private name or preview documentation link. Public posts should refer to **Sarvam's latest TTS model**.

With an intended owner signed in, open Hub → Experiments → research controls. The readiness status is configuration/budget state, not proof of access. An independent fluent text reviewer must actually review the exact pair; record their name and only attest the review, fictional inputs and free credits when each is true. Execute one reviewed pair. The backend reserves two TTS and two ASR calls before execution, retains the actual clip and receipt for each successful step, and does not retry or refund an interrupted request automatically.

## Listening, outcome, confirmation

- Invite a distinct authenticated, consenting independent listener. They must listen to each scoped clip and lock both heard statements before the roles, scripts and expected assertion are revealed. Record judgments afterward.
- Report A (both pass), B (baseline passes / variant fails), C (baseline fails / variant passes), D (both fail), and unresolved separately. Do not treat missing evidence as a pass.
- Only eligible B qualifies for confirmation: both actual WAVs must match recorded digests, draft and review checksums must match, the written invariants must screen as passing, provider reservations and receipts must be recorded, settings must agree, and the listener judgments cannot conflict on identical audio. Create five fresh baseline/variant pairs, with alternating order and the exact settings fingerprint. Each pair requires fresh review and adequate authorized budget. The descriptive threshold is at most one baseline failure and at least three variant failures, after all five fresh pairs are eligible, comparable, byte-verified and human-resolved. The debugger preserves raw judgments separately from eligible outcome counts. Report actual counts; do not claim statistical significance.
- Separately test the written comparison method with independently attested, rights-confirmed human controls (correct and incorrect known spoken values). Each authorized control uses one ASR call, no TTS. Duplicate audio hashes do not inflate the count. ASR transcripts alone cannot establish spoken truth.

## Report checklist

Record the case and controlled variable, eligible/resolved/unresolved denominators, private evidence and audio digests, outcome counts, settings and timestamps, reviewer attestations and limitations. Export private reports through the workspace. Keep actual audio, account names, credentials and private model details out of public materials without permission. Do not present CI fixtures or synthetic Signal calibration as actual TTS results.

If no genuine clip or independent verdict exists, report **not yet evaluated**. The platform can demonstrate the complete offline workflow without spending money or fabricating results.

## Speech debugger case and refinement

Inspect an actual pair through the existing Experiment Repository's private evidence detail/export, or `GET /api/v1/debugger/cases/{id}` and `/export`. The report includes exact controlled scripts, textual delta (Unicode code-point offsets, not time alignment), saved pipeline receipts and transcript screens, byte integrity, listener attestations, candidate alternate wording, and verified comparable repeat counts. An automated mismatch without listening is only a suspicion; a listener pass and checker mismatch is a disagreement rather than proof of a synthesis bug. No output asserts that an input is globally minimal.

A passing baseline or variant after one matched pair is merely a candidate workaround; a repeated descriptive threshold can support the passing baseline under the recorded settings. The report never triggers generation. For breathing or pause hypotheses, first gather matched consenting human references and actual generated passages, annotate audible breath regions and compare duration, relative level and phrase placement. If an actual issue emerges, plan a reversible localized edit preserving original speech samples, then evaluate blind A/B preferences and semantic correctness. This release does not claim a validated breath detector or a delivered breath editing engine.
