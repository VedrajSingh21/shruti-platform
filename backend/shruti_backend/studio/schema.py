"""Immutable studio revisions and generation manifests (schema v10)."""

STUDIO_SCHEMA = """
CREATE TABLE IF NOT EXISTS studio_scripts(
 id TEXT PRIMARY KEY, workspace TEXT NOT NULL, owner TEXT NOT NULL,
 current_version INTEGER NOT NULL CHECK(current_version>=1), created TEXT NOT NULL, updated TEXT NOT NULL,
 UNIQUE(id,workspace,owner),
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner)
);
CREATE TABLE IF NOT EXISTS studio_versions(
 id TEXT PRIMARY KEY, script TEXT NOT NULL REFERENCES studio_scripts(id),
 version INTEGER NOT NULL CHECK(version>=1), title TEXT NOT NULL, model_alias TEXT NOT NULL,
 sample_rate INTEGER NOT NULL, glossary TEXT NOT NULL, checksum TEXT NOT NULL, created TEXT NOT NULL,
 UNIQUE(script,version), UNIQUE(id,script)
);
CREATE TABLE IF NOT EXISTS studio_segments(
 revision TEXT NOT NULL REFERENCES studio_versions(id),
 position INTEGER NOT NULL CHECK(position>=0), text TEXT NOT NULL, settings TEXT NOT NULL,
 PRIMARY KEY(revision,position)
);
CREATE TABLE IF NOT EXISTS studio_generations(
 id TEXT PRIMARY KEY, workspace TEXT NOT NULL, owner TEXT NOT NULL, script TEXT NOT NULL,
 revision TEXT NOT NULL, idempotency_key TEXT NOT NULL, fingerprint TEXT NOT NULL,
 parent TEXT REFERENCES studio_generations(id), manifest TEXT NOT NULL,
 assembled_asset TEXT, assembly_error TEXT, created TEXT NOT NULL,
 FOREIGN KEY(script,workspace,owner) REFERENCES studio_scripts(id,workspace,owner),
 FOREIGN KEY(revision,script) REFERENCES studio_versions(id,script),
 FOREIGN KEY(assembled_asset,workspace,owner) REFERENCES library_audio(id,workspace,owner),
 UNIQUE(workspace,idempotency_key), UNIQUE(id,workspace,owner)
);
CREATE TABLE IF NOT EXISTS studio_generation_segments(
 generation TEXT NOT NULL, workspace TEXT NOT NULL, owner TEXT NOT NULL, ordinal INTEGER NOT NULL,
 position INTEGER NOT NULL, part INTEGER NOT NULL, job TEXT NOT NULL, input TEXT NOT NULL,
 audio_asset TEXT, storage_error TEXT,
 PRIMARY KEY(generation,ordinal),
 FOREIGN KEY(generation,workspace,owner) REFERENCES studio_generations(id,workspace,owner),
 FOREIGN KEY(job,workspace,owner) REFERENCES shared_jobs(id,workspace,owner),
 FOREIGN KEY(audio_asset,workspace,owner) REFERENCES library_audio(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS studio_generation_owner ON studio_generations(owner,created,id);
CREATE INDEX IF NOT EXISTS studio_generation_job ON studio_generation_segments(job);
"""
