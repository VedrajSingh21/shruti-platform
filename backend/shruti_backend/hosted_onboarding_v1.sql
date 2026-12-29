CREATE TABLE hosted_preview_onboarding(
 owner TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
 workspace TEXT NOT NULL UNIQUE,
 email TEXT NOT NULL CHECK(length(email) BETWEEN 3 AND 254),
 newsroom_name TEXT NOT NULL CHECK(length(newsroom_name) BETWEEN 2 AND 80),
 role TEXT NOT NULL CHECK(role IN ('editor','reporter','producer','reviewer','researcher','other')),
 email_verified BOOLEAN NOT NULL DEFAULT FALSE CHECK(email_verified IS FALSE),
 consented_at TEXT NOT NULL,
 expires_at BIGINT NOT NULL,
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner) ON DELETE CASCADE
);

CREATE INDEX hosted_preview_onboarding_expiry ON hosted_preview_onboarding(expires_at);

ALTER TABLE hosted_preview_onboarding ENABLE ROW LEVEL SECURITY;
