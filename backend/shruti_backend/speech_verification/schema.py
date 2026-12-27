"""Additive durable evidence, not an alternate release authorization ledger."""

SPEECH_VERIFICATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS speech_verification_runs(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), workspace TEXT NOT NULL,
 generation TEXT NOT NULL REFERENCES studio_generations(id),
 asset TEXT NOT NULL REFERENCES library_audio(id),
 story TEXT REFERENCES news_stories(id), variant TEXT REFERENCES news_variants(id),
 source_version INTEGER, source_checksum TEXT, script_checksum TEXT NOT NULL,
 request TEXT NOT NULL REFERENCES transcription_requests(id),
 transcript TEXT REFERENCES transcripts(id), transcript_checksum TEXT,
 input TEXT NOT NULL, input_checksum TEXT NOT NULL, algorithm TEXT NOT NULL,
 key TEXT NOT NULL, created TEXT NOT NULL, parent TEXT REFERENCES speech_verification_runs(id),
 correction TEXT, result_checksum TEXT, UNIQUE(owner,key), UNIQUE(id,owner),
 FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version),
 FOREIGN KEY(asset,workspace,owner) REFERENCES library_audio(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS speech_verification_owner ON speech_verification_runs(owner,created,id);
CREATE TABLE IF NOT EXISTS speech_verification_findings(
 id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES speech_verification_runs(id),
 ordinal INTEGER NOT NULL, payload TEXT NOT NULL, checksum TEXT NOT NULL,
 UNIQUE(run,ordinal)
);
CREATE TABLE IF NOT EXISTS speech_verification_served(
 run TEXT NOT NULL REFERENCES speech_verification_runs(id), listener TEXT NOT NULL REFERENCES users(id),
 asset_checksum TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(run,listener)
);
CREATE TABLE IF NOT EXISTS speech_verification_invites(
 id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES speech_verification_runs(id), token_digest TEXT NOT NULL UNIQUE,
 owner TEXT NOT NULL REFERENCES users(id), expires INTEGER NOT NULL, reviewer TEXT REFERENCES users(id), revoked INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS speech_verification_reviews(
 finding TEXT NOT NULL REFERENCES speech_verification_findings(id), version INTEGER NOT NULL,
 reviewer TEXT NOT NULL REFERENCES users(id), decision TEXT NOT NULL, independent INTEGER NOT NULL,
 payload TEXT NOT NULL, checksum TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(finding,version)
);
CREATE TABLE IF NOT EXISTS speech_verification_corrections(
 id TEXT PRIMARY KEY, finding TEXT NOT NULL REFERENCES speech_verification_findings(id),
 owner TEXT NOT NULL REFERENCES users(id), payload TEXT NOT NULL, checksum TEXT NOT NULL,
 created TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id),
 approval TEXT, approval_actor TEXT REFERENCES users(id), generation TEXT REFERENCES studio_generations(id),
 retest TEXT REFERENCES speech_verification_runs(id)
);
"""
