"""Persistent comparison snapshots; inputs are retained editorial evidence."""

COMPARISON_LAB_SCHEMA = """
CREATE TABLE IF NOT EXISTS comparison_lab_reports(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
 mode TEXT NOT NULL, payload TEXT NOT NULL, payload_sha TEXT NOT NULL,
 created TEXT NOT NULL, UNIQUE(id,owner)
);
CREATE INDEX IF NOT EXISTS comparison_lab_owner ON comparison_lab_reports(owner,created,id);
CREATE TABLE IF NOT EXISTS comparison_lab_inputs(
 comparison TEXT NOT NULL, owner TEXT NOT NULL, workspace TEXT NOT NULL,
 ordinal INTEGER NOT NULL, asset TEXT NOT NULL, analysis_id TEXT NOT NULL,
 asset_sha TEXT NOT NULL, analysis_sha TEXT NOT NULL,
 transcript_version TEXT REFERENCES transcript_versions(id),
 PRIMARY KEY(comparison,ordinal), UNIQUE(comparison,asset),
 FOREIGN KEY(comparison,owner) REFERENCES comparison_lab_reports(id,owner),
 FOREIGN KEY(asset,workspace,owner) REFERENCES library_audio(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS comparison_lab_asset ON comparison_lab_inputs(asset);
CREATE TABLE IF NOT EXISTS comparison_lab_events(
 id TEXT PRIMARY KEY, comparison TEXT NOT NULL, owner TEXT NOT NULL,
 ordinal INTEGER NOT NULL CHECK(ordinal>=1), kind TEXT NOT NULL CHECK(kind IN ('annotation','review')),
 payload TEXT NOT NULL, checksum TEXT NOT NULL, reviewer TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
 UNIQUE(comparison,ordinal),
 FOREIGN KEY(comparison,owner) REFERENCES comparison_lab_reports(id,owner)
);
CREATE TABLE IF NOT EXISTS comparison_lab_previews(
 id TEXT PRIMARY KEY, comparison TEXT NOT NULL, owner TEXT NOT NULL,
 ordinal INTEGER NOT NULL, metadata TEXT NOT NULL, metadata_sha TEXT NOT NULL,
 size INTEGER NOT NULL, checksum TEXT NOT NULL, bytes BLOB NOT NULL,
 UNIQUE(comparison,ordinal),
 FOREIGN KEY(comparison,owner) REFERENCES comparison_lab_reports(id,owner)
);
CREATE TABLE IF NOT EXISTS comparison_blind_sessions(
 id TEXT PRIMARY KEY, comparison TEXT NOT NULL, owner TEXT NOT NULL,
 token_digest TEXT NOT NULL UNIQUE, reviewer TEXT REFERENCES users(id), expires INTEGER NOT NULL,
 revoked INTEGER NOT NULL DEFAULT 0, manifest TEXT NOT NULL, manifest_sha TEXT NOT NULL,
 served_a TEXT, served_b TEXT, review TEXT, review_sha TEXT, submitted TEXT, created TEXT NOT NULL,
 FOREIGN KEY(comparison,owner) REFERENCES comparison_lab_reports(id,owner)
);
CREATE INDEX IF NOT EXISTS comparison_blind_owner ON comparison_blind_sessions(owner,comparison,created,id);
"""
