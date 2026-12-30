# Hosted judging workspace (limited)
The full Next.js/FastAPI UI can be built as one container. An isolated private PostgreSQL schema stores the same data and transactional media bytes as the local SQLite installation. The database must be migrated using a privileged operator connection before deploy; the service uses a separate least-privilege runtime role. Never expose either connection string to the browser, commit it, or give the browser a service role key.

Set server environment variables SHRUTI_POSTGRES_DSN, SHRUTI_APP_ORIGIN (exact HTTPS origin), and SHRUTI_HOSTED_GUEST_CODE (random code at least 24 characters). Run `python backend/migrate_postgres.py --runtime-role shruti_runtime` using the separate migration DSN environment variable on fresh databases. The guest code creates a new isolated workspace, not access to an existing account. HTTPS session cookies are required. Up to 20 combined guests, 25s/3MiB uploads, 16MiB media per account and 256MiB overall schema budget. Standard paid provider routes and arbitrary URL imports are disabled. A dedicated, bounded voice trial may be explicitly configured. Use fictional or authorized materials only, and download outputs before the judging environment is retired. Full Sarvam live operations remain available with authorized private local configuration. Actual provider failures and unavailable operations are never simulated.

Local setup is unchanged. PostgreSQL hosted CI uses disposable synthetic test data, never the live database.

Supabase TLS uses the public root certificate distributed from its Database SSL settings (Supabase Root 2021 CA, valid through April 2031; SHA-256 807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa). The backend keeps `sslmode=verify-full` for the configured hostname; refresh the CA from the provider when it rotates. Other PostgreSQL providers use the system trust store.

## Invite-free early preview
The public hosted launcher enables `SHRUTI_HOSTED_PUBLIC_PREVIEW=1` (set to 0 to disable). Visitors supply a required email address, newsroom/organization name and role, and explicitly consent to private storage for preview operation and non-sensitive authorized data use. Known temporary/reserved email domains and malformed addresses are rejected, but email ownership is **not verified**. No messages are sent; repeating an email never reopens another session. A freshly generated random 24-hour browser session owns a new generic workspace, and a separate private onboarding record links the supplied details only to that owner/workspace with explicit consent. The public session response never contains the unverified email or onboarding fields. No shared code is shown. See `backend/shruti_backend/hosted_onboarding_v1.sql`.

Onboarding metadata expires after 30 days and is deleted by the active service at startup and hourly while it runs (or on the next run after downtime). A visitor can remove their own onboarding metadata during their session by visiting the Explore/Shruti sign-in page and clicking Remove my submitted onboarding details. That action does not delete their workspace. Download results before the 24-hour session expires; email cannot recover the workspace. Workspace content is separately retained for limited preview operation until the operator clears it. Verified identity, account recovery and the standard public paid provider routes are not enabled.

For an already deployed v16 PostgreSQL database, apply the additive onboarding SQL under the private schema with migration-owner credentials before upgrading the app; grant runtime only SELECT/INSERT/DELETE on the new table and keep browser roles excluded. New database installations include it automatically. Combined hosted account ceiling defaults to 20; no more than the first 14 total accounts can be created through public preview, with remaining capacity reserved for separately authorized private judges. Existing peer and media storage limits continue.

## Optional limited hosted voice trial

Use the private **production environment** variable `SHRUTI_HOSTED_DEMO_SARVAM_KEY` only after confirming the organization's prepaid free credits and the public model rate. Never add it to source, browser-exposed variables, or a shared `.env` file. The legacy, full Studio and all other paid provider routes remain disabled. The separate Voice Studio panel permits one real Bulbul v3 generation (up to 120 characters in Hindi or English) and one real Saaras transcription of that exact generated audio (up to 20 seconds) for each isolated hosted account. Consent is required before sending non-sensitive text/audio to Sarvam. Recordings are genuine private Audio Library assets; the transcript is actual provider output, not a human listening verdict.

The trial expires 8 January 2027 UTC. A lifetime **20-credit upper-bound reservation** is enforced before dispatch using the existing PostgreSQL writer transaction advisory lock: 2 credits reserved per TTS request and 1 per ASR, with no more than two recent in-flight requests. These conservative reservations account for the public billing rate (3 credits / 1,000 characters and 0.49 credits / minute respectively), not actual usage estimates. No request is retried automatically; a timeout, failure, or lost response retains its reservation. Same-account identical replay only reads the ledger, different attempts are rejected. The ledger excludes all browser database roles; it cannot be deleted by the runtime or update reserved charge/owner/operation columns.

Before deploying to an already installed PostgreSQL schema, apply `backend/shruti_backend/hosted_voice_trial_v1.sql` in the private schema as migration owner, revoke all access for public/browser roles, then grant runtime only SELECT/INSERT and UPDATE of result/status columns. Enable RLS with a runtime-specific policy. The new schema generator includes the same ledger automatically. Do not set the key until this migration and the quota/duplicate tests pass. To halt all new trials, remove the secret and redeploy; completed owned recordings remain private.


## Separate invited-email pilot (not enabled in judging)

Do not convert the live judging/guest deployment or its database into an account
pilot. Provision a separate HTTPS origin and disposable/private migrated PostgreSQL
schema with a least-privilege runtime role. Enable verified-email accounts only
after confirming the SMTP provider and approved participants.

Server-side settings (use private environment variables, never the browser):
- `SHRUTI_HOSTED_VERIFIED_ACCOUNTS=1`
- `SHRUTI_HOSTED_VERIFIED_EMAILS`: comma-separated, exact invited email addresses
- `SHRUTI_EMAIL_AUTH=1`
- `SHRUTI_SMTP_HOST`, `SHRUTI_SMTP_PORT`, `SHRUTI_SMTP_USER`, `SHRUTI_SMTP_PASSWORD`, `SHRUTI_SMTP_FROM`, `SHRUTI_SMTP_SSL` (implicit TLS if 1, otherwise STARTTLS)
- `SHRUTI_HOSTED_PUBLIC_PREVIEW=0`, leave `SHRUTI_HOSTED_GUEST_CODE` empty

Missing SMTP, allowlist, HTTPS/PostgreSQL, or conflicting guest settings fail
closed. No OAuth sign-in or standard paid provider operations are enabled by
this hosted mode; leave the dedicated hosted trial key unset. An invitee's
registration and login require a browser-bound, time-limited email code;
password reset requires an existing verified email account and revokes earlier
sessions. While an address is removed from the allowlist, its previous session and
pending verification cannot authorize requests. Re-invitation does not automatically revoke still-live historical session tokens; use password recovery to revoke them. Guest onboarding emails never grant account
ownership or access to corresponding records.

In a disposable PostgreSQL 17 database, run
`python -m unittest discover -s tests -p test_hosted_email_auth.py -v` from
`backend/`, with `SHRUTI_TEST_POSTGRES_DSN` pointing to a loopback-only test
database and OpenSSL installed. The test creates and drops a unique schema,
uses a self-signed local trusted certificate and an authenticated TLS SMTP
capture server, and sends only synthetic messages to memory. It checks
uninvited registration, OTP binding/replay, verified identity, story access,
password recovery/session revocation, restart/expiry, guest identity isolation,
and startup configuration conflicts. The existing hosted PostgreSQL test
covers the bounded provider reservation refusal and duplicate prevention with
a test-double provider, not real credits.

This proves the isolated application paths, not delivery to actual mailboxes,
production TLS/database role configuration, marketing consent, long-term
storage lifecycle or provider safety for a public launch. Validate these
separately before inviting a real newsroom or storing confidential journalism.
