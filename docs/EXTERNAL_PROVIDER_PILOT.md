# External provider pilot — Dec 27, 2026

**Scope:** actual provider output obtained through the authorized Sarvam Indus
Playground, then imported into the tested Shruti local media workflow. This was
not execution through Shruti's live provider adapters and is not a beta-model
or human-reviewed performance benchmark.

**Later direct adapter validation:** [Windows direct provider acceptance](DIRECT_PROVIDER_ACCEPTANCE.md) obtained independently validated public-model Studio speech, Saaras transcription, successful Sarvam Translate and bounded 105B output through Shruti. The earlier Mayura Playground errors were not evidence that the modern translation adapter was unavailable. Subsequent direct Document AI also succeeded, with one authored fictional scanned page. Private preview remains pending.

## Engineering baseline

PR #18 was merged as `92327aa6d0635186d1920f283460d1bb76cc9951` with the exact
tested tree. Both [main backend/frontend CI](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52093888850)
and [main research CI](https://github.com/VedrajSingh21/shruti-platform/actions/runs/52093888846)
succeeded. The schema-v16 candidate passed 161 backend tests, 13 frontend unit
tests and six local browser suites.

## What was actually exercised

- Two distinct public Bulbul v3 voices synthesized the same short, author-written
  fictional Hindi line using REST; genuine 24 kHz PCM WAVs were saved.
- Two real Saaras v4 verbatim transcriptions were requested on separately
  identified 16 kHz analysis copies. Both returned transcript text. Returned
  word timings were not available and none were fabricated.
- Shruti authenticated upload, SHA-256, byte-identical original download,
  byte-range seeking, unauthorized-resource denial, actual digital signal
  features and two-recording Comparison Lab were checked against those files.
  The actual local UI saved a non-destructive trim as a new version and original
  bytes remained unchanged.
- The existing contextual screening algorithm was run on the exact observed
  transcript strings; the expected numerical claim matched in both. Other
  wording differences are not adjudicated speech errors.
- Two distinct short formal translation requests returned provider internal-server errors. Neither was blindly retried, replaced with a fixture, or reported as a translation.
- A one-page image-only fictional PDF was read by official Document Intelligence: one of one pages completed, with the expected book count in the extracted Markdown.
- A short Sarvam 105B extraction with thinking enabled reached its output-token bound without a final answer. A distinct explicitly non-thinking request completed with a valid JSON claim and exact source excerpt. This motivated an explicit non-thinking setting in Shruti’s bounded model adapter; subsequent direct 105B adapter and source-linked newsroom extraction were verified.
- Factual technical feedback was submitted through Indus; the service confirmed delivery. No beta performance claim was made.

The pilot remained within the authorized credit ceiling, and no payment or
upgrade was made. Exact inputs, provider outputs, private account-specific
receipts, usage and evidence checksums are retained privately, not committed.

## Interpretation

These results support real-media interoperability and limited observed
public speech-model access. This historical external pilot does not by itself establish direct live adapter acceptance, beta eligibility, independent human review, translation success, corrected narration accuracy, naturalness superiority or production deployment. See the later direct acceptance linked above for subsequent evidence.
Candidate breath regions are exploratory signal measurements, not confirmed
physiological breaths or proof of artificial speech.

Continue with [staged live acceptance](LIVE_ACCEPTANCE.md) only using an
authorized ignored server-side configuration, verified applicable rates and
credits, and a distinct fluent listener. No public release or private-identifier
disclosure is authorized by this document.
