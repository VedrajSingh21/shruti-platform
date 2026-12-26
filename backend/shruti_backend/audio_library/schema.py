"""Additive v8 audio library: media bytes and metadata share SQLite backups."""

AUDIO_LIBRARY_SCHEMA = """
CREATE TABLE IF NOT EXISTS library_media(
 id INTEGER PRIMARY KEY, size INTEGER NOT NULL CHECK(size>0), checksum TEXT NOT NULL,
 bytes BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS library_collections(
 id TEXT PRIMARY KEY, workspace TEXT NOT NULL, owner TEXT NOT NULL, name TEXT NOT NULL,
 created TEXT NOT NULL, UNIQUE(workspace,name), UNIQUE(id,workspace,owner),
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner)
);
CREATE TABLE IF NOT EXISTS library_audio(
 id TEXT PRIMARY KEY, workspace TEXT NOT NULL, owner TEXT NOT NULL,
 original INTEGER NOT NULL REFERENCES library_media(id), analysis INTEGER NOT NULL REFERENCES library_media(id),
 filename TEXT NOT NULL, display_name TEXT NOT NULL, description TEXT NOT NULL,
 source_type TEXT NOT NULL CHECK(source_type IN ('upload','microphone','provider_generated','processed','legacy_import')),
 declared_source TEXT NOT NULL CHECK(declared_source IN ('uploaded','human_reference','ai_generated')),
 mime TEXT NOT NULL, codec TEXT NOT NULL, duration_ms INTEGER NOT NULL CHECK(duration_ms>0),
 sample_rate INTEGER NOT NULL, channels INTEGER NOT NULL, bitrate INTEGER,
 size INTEGER NOT NULL, checksum TEXT NOT NULL, analysis_checksum TEXT NOT NULL, analysis_size INTEGER NOT NULL,
 rights_confirmed INTEGER NOT NULL CHECK(rights_confirmed=1), consent TEXT NOT NULL, tags TEXT NOT NULL,
 collection TEXT, lineage TEXT NOT NULL, parent TEXT REFERENCES library_audio(id),
 version INTEGER NOT NULL CHECK(version>=1), source_ref TEXT, waveform TEXT NOT NULL,
 created TEXT NOT NULL, updated TEXT NOT NULL,
 UNIQUE(id,workspace,owner), UNIQUE(workspace,lineage,version),
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner),
 FOREIGN KEY(collection,workspace,owner) REFERENCES library_collections(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS library_audio_scope ON library_audio(workspace,created,id);
CREATE INDEX IF NOT EXISTS library_audio_owner ON library_audio(owner,updated,id);
CREATE TABLE IF NOT EXISTS library_links(
 asset TEXT NOT NULL REFERENCES library_audio(id) ON DELETE CASCADE,
 kind TEXT NOT NULL CHECK(kind IN ('story','experiment')), target TEXT NOT NULL,
 owner TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
 PRIMARY KEY(asset,kind,target)
);
CREATE TABLE IF NOT EXISTS library_legacy_bridge(
 asset TEXT PRIMARY KEY REFERENCES library_audio(id) ON DELETE CASCADE,
 owner TEXT NOT NULL REFERENCES users(id), sample TEXT NOT NULL REFERENCES audio(id),
 created TEXT NOT NULL, copied INTEGER NOT NULL CHECK(copied IN (0,1))
);
CREATE INDEX IF NOT EXISTS library_sample_ref ON library_legacy_bridge(sample);
CREATE TABLE IF NOT EXISTS library_shared_bridge(
 asset TEXT PRIMARY KEY REFERENCES library_audio(id) ON DELETE CASCADE,
 owner TEXT NOT NULL REFERENCES users(id), shared_asset TEXT NOT NULL REFERENCES shared_assets(id),
 created TEXT NOT NULL
);
"""
