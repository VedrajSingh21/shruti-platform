-- Private, append-only charge reservations. Account deletion or an unknown
-- provider outcome must never restore reserved budget.
CREATE TABLE hosted_voice_trials(
 owner TEXT NOT NULL,
 operation TEXT NOT NULL CHECK(operation IN ('tts','asr')),
 id TEXT NOT NULL UNIQUE,
 workspace TEXT NOT NULL,
 fingerprint TEXT NOT NULL,
 language TEXT NOT NULL CHECK(language IN ('hi-IN','en-IN')),
 reserved_credits INTEGER NOT NULL CHECK((operation='tts' AND reserved_credits=2) OR (operation='asr' AND reserved_credits=1)),
 state TEXT NOT NULL CHECK(state IN ('reserved','completed','failed','unknown')),
 created BIGINT NOT NULL,
 finished BIGINT,
 asset_id TEXT,
 transcript TEXT,
 receipt_digest TEXT,
 failure_code TEXT,
 PRIMARY KEY(owner,operation)
);
ALTER TABLE hosted_voice_trials ENABLE ROW LEVEL SECURITY;
