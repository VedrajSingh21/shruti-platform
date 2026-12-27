"""Persistent analysis jobs, feature evidence, and separate human annotations."""

VOICE_ANATOMY_SCHEMA = """
CREATE TABLE IF NOT EXISTS voice_analyses(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, workspace TEXT NOT NULL, asset TEXT NOT NULL,
 asset_checksum TEXT NOT NULL, analysis_checksum TEXT NOT NULL,
 algorithm_version TEXT NOT NULL, transcript_id TEXT REFERENCES transcripts(id),
 transcript_revision TEXT REFERENCES transcript_versions(id), configuration TEXT NOT NULL,
 fingerprint TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('running','completed','failed')),
 payload TEXT, payload_checksum TEXT, error TEXT, created TEXT NOT NULL, completed TEXT,
 UNIQUE(owner,fingerprint), UNIQUE(id,owner),
 FOREIGN KEY(asset,workspace,owner) REFERENCES library_audio(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS voice_analyses_scope ON voice_analyses(owner,asset,created);
CREATE TABLE IF NOT EXISTS voice_analysis_annotations(
 id TEXT PRIMARY KEY, analysis TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id),
 start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL, event_id TEXT,
 kind TEXT NOT NULL CHECK(kind IN ('note','breath_confirmed','breath_rejected')),
 note TEXT NOT NULL, created TEXT NOT NULL,
 FOREIGN KEY(analysis) REFERENCES voice_analyses(id)
);
CREATE TABLE IF NOT EXISTS voice_analysis_experiments(
 analysis TEXT NOT NULL REFERENCES voice_analyses(id),
 experiment TEXT NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
 owner TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
 PRIMARY KEY(analysis,experiment)
);
"""
