"""Immutable exported bytes and editorial publication evidence."""

PRODUCTION_EXPORTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS production_export_files(
 id INTEGER PRIMARY KEY, size INTEGER NOT NULL CHECK(size>0), checksum TEXT NOT NULL, bytes BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS production_exports(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL,
 resource TEXT NOT NULL, format TEXT NOT NULL, filename TEXT NOT NULL, mime TEXT NOT NULL,
 file_id INTEGER NOT NULL UNIQUE REFERENCES production_export_files(id),
 manifest TEXT NOT NULL, manifest_sha TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS production_export_owner ON production_exports(owner,created,id);
CREATE TABLE IF NOT EXISTS production_releases(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), story TEXT NOT NULL REFERENCES news_stories(id),
 source_version INTEGER NOT NULL, ordinal INTEGER NOT NULL, languages TEXT NOT NULL,
 manifest TEXT NOT NULL, checksum TEXT NOT NULL, export_id TEXT NOT NULL UNIQUE REFERENCES production_exports(id),
 supersedes TEXT REFERENCES production_releases(id), created TEXT NOT NULL,
 UNIQUE(story,ordinal), UNIQUE(story,checksum),
 FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
CREATE INDEX IF NOT EXISTS production_release_story ON production_releases(story,ordinal);
"""
