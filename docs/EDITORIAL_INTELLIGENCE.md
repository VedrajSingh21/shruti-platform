# Editorial intelligence (Task 06)

Editorial intelligence works against an exact immutable newsroom source version and its segment keys. Both draft and approved sources can be analyzed. A changed source never inherits an earlier suggestion's approval. The editor decides which candidates are relevant; extraction is not independent fact-checking.

## Offline first

In the Newsroom's **Editorial intelligence** panel, click **Find local claim candidates**. The bounded deterministic extractor finds literal numbers, common INR amounts/scales, explicit dates and times, percentages, measurements, count/statistic phrases, quotations and acronyms using actual source spans. Each item records the verbatim evidence, character offsets, source version and checksum, extraction method, normalized value, units where supported, and linked imported-document IDs when known. Document links indicate *revision* provenance, not asserted page/word-level positions. Ambiguous formats are flagged rather than interpreted as certainty. It will not recognize every person, organization, location, terminology or spoken number; use the guarded model and manual suggestions for those.

No Sarvam calls occur for deterministic extraction, manual claim review, draft editing, or approval. Duplicate exact anchors of the same type are coalesced; repeat extraction records provenance without creating another claim. Different semantic claim types can intentionally refer to the same location. Repeated source phrases need an exact character offset; promoting a critical claim requires a unique excerpt (expand the excerpt if necessary).

- Add a missing claim manually using the exact source wording, normalized value and applicable unit.
- Accept, reject with a note, correct with exact evidence plus a note, mark critical/optional and save preferred pronunciation. All review versions remain in the ledger, with actor/time/checksum.
- Apply selected reviewed suggestions: accepted/corrected critical items are copied into the existing source segment claims. Optional items stay in the linked review ledger. Existing unrelated claims remain intact. Overlapping or ambiguous critical bindings are blocked until resolved in the source editor.
- If critical claims change the source metadata, a new immutable source revision and correction impact ledger are created. Re-approve the new source and review language editions; previous approvals are not silently carried forward. Earlier source versions, mappings to reviewed claim versions and provider results remain available through their explicit source version.

## Guarded reasoning and generated drafts

Select one source segment and a purpose: **claims**, **summary**, **narration**, **headlines**, **bulletin**, **pronunciation**, or **ambiguity**. Preview the exact one-request plan and maximum output token count (1024). The prompt is pinned to the selected source/checksum and sends only that segment to the existing Sarvam 105B reasoning adapter; document content is serialized as untrusted data and cannot execute instructions or tools. The bounded 105B request explicitly disables thinking (reasoning_effort=none), keeping the output-token budget available for the structured answer; length-truncated responses remain failures and never become approved facts. The same exact job is reused, including failures, and no automatic retries occur. The operator must verify free-credit eligibility, remaining balance/price and no billing liability independently, supply the existing server-side configuration, then confirm permission to send the text. The local shared request cap is not a monetary/credit balance.

The persistent worker performs the real HTTP request **only when its live gates are enabled**. A completed provider job is not yet an editorial result: **Validate and save provider output** checks the immutable input pin, output provenance, JSON schema, source offsets/verbatim excerpts, numeric canonical values and units. Invalid outputs are rejected or partially validated with rejected-candidate counts; nothing is fabricated. Source evidence is required even for prose drafts, but only human review can establish semantic fidelity. Number-literal mismatches in drafts block approval; this screen cannot test every wording or implied fact.

Generated content remains a versioned draft. Edit it with exact source evidence, retain earlier versions and approve only the current draft checksum against the approved current source. Draft approval is separate from script/voice/release approval: to use a narration draft, review and copy it into the existing newsroom language-script workflow. No publication or provider request follows draft approval automatically.

## API

All routes are relative to `/api/v1/newsroom/stories/{sid}/intelligence`. Owner/editor mutation checks, story access, same-origin writes, source version checksums and workspace ownership apply.

| Route | Operation |
| --- | --- |
| GET `?version=N` | Saved claims, their review/provenance, jobs, drafts/history and applied-claim mappings |
| POST `/extract` | Local deterministic suggestions, optionally selected segment |
| POST `/claims` | Add source-linked manual suggestion |
| POST `/claims/{id}/review` | Optimistically versioned review/correction and pronunciation |
| POST `/apply` | Explicit reviewed-claim application to current source |
| POST `/plan` | Pin one reasoning task to a source and segment |
| POST `/jobs` | Queue exactly reviewed plan with explicit permission/credits |
| POST `/jobs/{id}/materialize` | Validate actual completed provider result and save |
| POST `/jobs/{id}/cancel` | Cancel through shared durable worker |
| POST `/drafts/{id}/revise` | New human-edited draft with evidence |
| POST `/drafts/{id}/approve` | Confirm exact version and checksum |

Schema v12 is additive and uses the existing private SQLite file; back it up before updating. Test coverage exercises real local persistence/HTTP routes and fixture-only Sarvam HTTP transport, including malformed evidence, wrong financial values, injection-like source text, deduplication, rejected/truncated provider output, optimistic reviews, separate version approvals and source invalidation. No credits were spent by implementation tests. Subsequently **actual direct Sarvam 105B acceptance was verified**: source-linked claims were validated against a fictional source, retaining a supported numeric claim while two unsupported candidates were rejected. QA operator review is not independent editorial fact-checking. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md).
