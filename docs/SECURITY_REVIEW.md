# Targeted security and authentication review

**Scope:** the private/local Shruti build and its hosted-authentication protocol, not a penetration test or production certification. The baseline was the merged Task 17 implementation (`main` 3194eb88047218cacdfd7da1cf70f56d712c571e); this follow-up adds password recovery and browser challenge cleanup. No real external authentication, provider dispatch, live mail, paid work, or public deployment was attempted. All identities, media, OAuth tokens and mail delivery used by automated checks were isolated fixtures.

## Fixed in this pass

- **Verified email password recovery:** the sign-in form exposes **Forgot password?** only when email OTP delivery is configured. Google/GitHub users recover at the respective providers; unverified local development accounts must not be recovered using a claimed email address.
- Recovery starts with `POST /api/v1/auth/password-reset/start` and completes with `POST /api/v1/auth/password-reset/complete`, requiring the original browser's HTTP-only challenge cookie, valid six-digit OTP, and new password of at least six characters. The reset cookie uses the same 10-minute expiry and five-attempt limit as sign-in OTP. The existing bounded request-size limit applies; password hashing is not truncated.
- Unknown/unverified accounts and failed delivery produce the same conditional start response and a dummy browser challenge that cannot reset any account. An affirmative mail-delivery indication is **not** shown. Rate limits reuse the 15-minute account/peer authentication limits; no claim of timing-side-channel elimination is made.
- Reset OTPs cannot be exchanged for an ordinary sign-in session. Recovery completion atomically revokes all sessions and pending OTP challenges for that account; it never signs the person in automatically. Sign-in requires the new password and a separate OTP. Sign-in OTP consumption and issuance of the authenticated session are now a single write transaction so a consumed older challenge cannot create a new session after a concurrent reset commits.
- **Challenge cancellation:** `POST /api/v1/auth/otp/cancel` cancels only this browser's current challenge and retains an existing authenticated session. Logout also clears the two OAuth callback cookies so pending browser callbacks cannot sign the user back in after logout. Unused provider authorization states expire after 10 minutes.

## Verified controls and remaining boundaries

| Area | Implementation and observed test coverage | Qualification |
| --- | --- | --- |
| Email/session authenticity | scrypt with random salt, constant-time hash comparison; bounded hash workers; legacy hash upgrade; verified-mail sign-in OTP; digest-only session records, expiry, revocation; separate reset OTP purpose and cookie. | Live mail deliverability and real-user recovery still need authorized SMTP validation. Six-character lower bound is a product requirement, not a recommended password strength. |
| Provider identity | Google and GitHub authorization-code exchange with bound single-use state and PKCE S256, fixed HTTPS callbacks, verified provider subject or GitHub ID; separate OTP when hosted; no automatic linking by email or stored provider tokens. Logout clears callback cookies. | Only mocked provider contracts/state replay were tested. No real OAuth app/token exchange. |
| Host and mutation boundary | Trusted host validation; configured exact Origin plus `X-Shruti-Request: 1` for mutations including authentication; no wildcard CORS; HTTP-only, SameSite=Lax cookies, Secure when configured origin is HTTPS; no-store, nosniff, no-referrer response headers. | Origin/header checks do not replace authorization; secure TLS and reverse proxy settings must be verified in deployment. Local HTTP is loopback only. |
| Resource isolation | Queries bind shared workspace/assets/jobs to authenticated owner; newsroom checks explicit owner/editor/reviewer membership and archive state. Stale/corrupt artifact checks and reviewer-role/revocation regressions ran. | Sampled endpoints/roles are not exhaustive multi-tenant abuse or penetration testing. |
| Files and media | Auth before private upload buffering, bounded JSON and upload sizes, spool cleanup and concurrent upload slots, actual decoder validation and private checksum-bound assets. DOCX parser checks member count, duplicate filenames, decoded size, active content and traversal, never extracts archives to arbitrary paths; PDF limits and isolated parser. | Local process limits are not distributed quotas. Malicious codec/document handling is not a substitute for sandboxing and dependency patch review. |
| Article import | Explicit permission; canonical HTTP(S) URLs only, no credentials/query/custom ports or internal addresses; all DNS results checked, direct pinned-IP socket and peer validation, HTTPS certificate/hostname check, bounded redirects/body/time, no proxies, cookies or paywall bypass. | Tested with fixture DNS/text; deployment-level egress allow/deny policy and DNS infrastructure still needed. |
| Provider/agent authorization | Explicit account/workspace gates, pinned inputs/approval checksums, local budgets and duplicate request protections (including two browser keys and uncertain dispatch), no blind replay of unknown requests; untrusted model-output/agent scope and source pinning tests. | A local request reservation is not a real credit balance; live rate/entitlement and reviewer independence require real operator evidence. |
| Data lifecycle | Owner-scoped deletion with explicit confirmation and evidence-reference guards; source archive preserves editorial history; original files and checksums retained; private SQLite data, no automatic external publication. | Retained/referenced evidence cannot be casually deleted. Account-wide erasure/retention policy, encrypted backups, object-storage ACLs, audit log operations, and disaster recovery remain public-deployment work. |
| Secrets and logs | Settings redacts provider/SMTP/OAuth secrets from representation, ignored local environment configuration, launcher excludes secret prefixes from Next.js environment, disables local API access logs. The request log records method/status/request ID rather than bodies. | No secrets were disclosed. Deployment proxies, logs, environment and artifact distribution must be reviewed separately; do not put secrets in frontend variables or public source. |

## Test evidence

Targeted tests run against the real FastAPI entry point and temporary, disposable SQLite stores, with actual local service execution and isolated fixtures. Commands run from `backend/`:

```sh
SHRUTI_SKIP_DOTENV=1 SHRUTI_ENABLE_LIVE=0 SHRUTI_FOUNDATION_ENABLE=0 python -m unittest discover -s tests -p test_auth_otp.py -v
PYTHONPATH=.:tests SHRUTI_SKIP_DOTENV=1 SHRUTI_ENABLE_LIVE=0 SHRUTI_FOUNDATION_ENABLE=0 python -m unittest -v test_platform test_newsroom_ingestion test_foundation test_editorial_agent test_newsroom
```

- Authentication: **13/13 passed**, including new reset token separation, browser binding, old-session and pending-OTP invalidation, new-password sign-in, expiry and attempt limits, unknown-address and failed-delivery handling, resend cap, local-mode block, request-origin-protected cancel, and pending OAuth browser-state invalidation on logout.
- Cross-surface regressions: **46/46 passed** (platform, newsroom import/SSRF and archive, shared provider foundation, editorial agent, newsroom roles, corruption/review gates).
- Sign-in page ESLint passed; combined frontend build and browser route regressions are the integrated release gate. Live reset-mail receipt was **not** tested.
- No high-severity issue demonstrated in the tested paths. This statement is limited to the listed checks; it is not a comprehensive vulnerability assessment.

## Before public use

The launcher binds the frontend and API to loopback and explicitly rejects a nonlocal origin. Keep the local rehearsal private and do not publish it using an insecure tunnel. A true hosted release requires:

1. An authorized HTTPS host and matching configured `SHRUTI_APP_ORIGIN`, private network/backend and asset access, and a vetted reverse proxy with strict trusted host/origin and sanitized logs. Disable `SHRUTI_LOCAL_AUTH`; never use local development sign-in on a public listener.
2. Real, authorized SMTP settings and `SHRUTI_EMAIL_AUTH=1` for email registration/sign-in/reset. Configure sender/provider verification and TLS; test sign-up, separate sign-in OTP, expiry/resend, password reset and session revocation, plus actual delivery and failed-delivery behavior. Never put a mailbox credential, OTP or OAuth secret into chat, source, or frontend assets.
3. Authorized Google/GitHub OAuth applications with their exact HTTPS callback paths (`/api/v1/auth/google/callback`, `/api/v1/auth/github/callback`) and server-only credentials; verify successful callback, missing email, denied consent, replay, expiry, separate email OTP and safe separate identity behavior using real accounts. The application does not collect provider passwords or automatically merge accounts.
4. Private managed database/object storage with encryption and ACLs, safe migration and actual tested encrypted backup/restore. Local SQLite is not encrypted by Shruti. Review deletion/retention obligations and audit access. Require actual data permission before importing or publishing.
5. Durable production workers, global rate/concurrency limits, monitoring, resource quotas, egress controls, dependency patching, load tests, threat-model-driven penetration testing and operational verification. None of these hosted requirements are claimed complete by a passing local CI suite.

See [local startup and recovery](QUICKSTART.md), [engineering evidence](FINAL_ENGINEERING_REPORT.md), and [workflow validation](WORKFLOW_VALIDATION.md). Development mode remains available for a controlled private hackathon demonstration; live email/OAuth, encrypted hosted storage and public multi-user deployment remain external-prerequisite gates.
