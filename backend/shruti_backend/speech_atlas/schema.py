"""Private dataset versions pin exact shared-library and transcript revisions."""

SPEECH_ATLAS_SCHEMA = """
CREATE TABLE IF NOT EXISTS atlas_datasets(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), workspace TEXT NOT NULL,
 project_id TEXT REFERENCES projects(id), metadata TEXT NOT NULL, created TEXT NOT NULL,
 updated TEXT NOT NULL, UNIQUE(id,workspace,owner),
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner),
 FOREIGN KEY(project_id,owner) REFERENCES projects(id,owner)
);
CREATE INDEX IF NOT EXISTS atlas_dataset_owner ON atlas_datasets(owner,updated,id);
CREATE TABLE IF NOT EXISTS atlas_dataset_files(
 id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL, owner TEXT NOT NULL, workspace TEXT NOT NULL,
 asset_id TEXT NOT NULL, transcript_version_id TEXT REFERENCES transcript_versions(id),
 payload TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
 FOREIGN KEY(dataset_id,workspace,owner) REFERENCES atlas_datasets(id,workspace,owner),
 FOREIGN KEY(asset_id,workspace,owner) REFERENCES library_audio(id,workspace,owner),
 UNIQUE(dataset_id,asset_id)
);
CREATE TABLE IF NOT EXISTS atlas_dataset_versions(
 id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES atlas_datasets(id),
 version INTEGER NOT NULL, manifest TEXT NOT NULL, checksum TEXT NOT NULL,
 created TEXT NOT NULL, UNIQUE(dataset_id,version)
);
CREATE TABLE IF NOT EXISTS atlas_dataset_version_files(
 version_id TEXT NOT NULL REFERENCES atlas_dataset_versions(id),
 asset_id TEXT NOT NULL REFERENCES library_audio(id),
 transcript_version_id TEXT REFERENCES transcript_versions(id),
 PRIMARY KEY(version_id,asset_id)
);
"""
