"""Private immutable voice reference versions and measurement records."""

VOICE_PROFILES_SCHEMA = """
CREATE TABLE IF NOT EXISTS voice_reference_profiles(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), name TEXT NOT NULL,
 language TEXT NOT NULL, speaker_description TEXT NOT NULL, purpose TEXT NOT NULL,
 version INTEGER NOT NULL, archived INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(id,owner)
);
CREATE TABLE IF NOT EXISTS voice_profile_references(
 id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, owner TEXT NOT NULL,
 workspace_id TEXT NOT NULL, asset_id TEXT NOT NULL, checksum TEXT NOT NULL,
 metadata TEXT NOT NULL, revoked_at TEXT, revoke_reason TEXT, created_at TEXT NOT NULL,
 FOREIGN KEY(profile_id,owner) REFERENCES voice_reference_profiles(id,owner),
 FOREIGN KEY(asset_id,workspace_id,owner) REFERENCES library_audio(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS voice_profile_reference_scope ON voice_profile_references(profile_id,owner);
CREATE TABLE IF NOT EXISTS voice_profile_versions(
 profile_id TEXT NOT NULL REFERENCES voice_reference_profiles(id), version INTEGER NOT NULL,
 payload TEXT NOT NULL, checksum TEXT NOT NULL, created_at TEXT NOT NULL,
 PRIMARY KEY(profile_id,version)
);
CREATE TABLE IF NOT EXISTS voice_profile_analyses(
 id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, version INTEGER NOT NULL, payload TEXT NOT NULL,
 checksum TEXT NOT NULL, created_at TEXT NOT NULL,
 FOREIGN KEY(profile_id,version) REFERENCES voice_profile_versions(profile_id,version)
);
CREATE TABLE IF NOT EXISTS voice_profile_presets(
 id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, version INTEGER NOT NULL,
 payload TEXT NOT NULL, checksum TEXT NOT NULL, created_at TEXT NOT NULL,
 FOREIGN KEY(profile_id,version) REFERENCES voice_profile_versions(profile_id,version)
);
CREATE TABLE IF NOT EXISTS voice_profile_comparisons(
 id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, version INTEGER NOT NULL,
 report_id TEXT NOT NULL REFERENCES comparison_lab_reports(id), created_at TEXT NOT NULL,
 FOREIGN KEY(profile_id,version) REFERENCES voice_profile_versions(profile_id,version)
);
"""
