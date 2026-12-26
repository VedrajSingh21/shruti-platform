"""Additive schema v7; existing local research and newsroom data is untouched."""

SCHEMA_VERSION = 10
FOUNDATION_SCHEMA = """
CREATE TABLE IF NOT EXISTS shared_workspaces(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
 name TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(owner,name), UNIQUE(id,owner)
);
CREATE TABLE IF NOT EXISTS shared_blobs(
 id TEXT PRIMARY KEY, bytes BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS shared_assets(
 id TEXT PRIMARY KEY, workspace TEXT NOT NULL, owner TEXT NOT NULL,
 lineage TEXT NOT NULL, version INTEGER NOT NULL CHECK(version>=1),
 previous TEXT REFERENCES shared_assets(id), kind TEXT NOT NULL,
 mime TEXT NOT NULL, origin TEXT NOT NULL CHECK(origin IN ('user_upload','provider_input','provider_output','legacy_audio_import')),
 source_ref TEXT, size INTEGER NOT NULL CHECK(size>0), checksum TEXT NOT NULL,
 blob TEXT NOT NULL UNIQUE REFERENCES shared_blobs(id), created TEXT NOT NULL,
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner),
 UNIQUE(workspace,lineage,version), UNIQUE(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS shared_assets_workspace ON shared_assets(workspace,created,id);
CREATE TABLE IF NOT EXISTS shared_jobs(
 id TEXT PRIMARY KEY, workspace TEXT NOT NULL, owner TEXT NOT NULL,
 operation TEXT NOT NULL, model_alias TEXT NOT NULL, idempotency_key TEXT NOT NULL, fingerprint TEXT NOT NULL,
 input_ref TEXT NOT NULL, output_ref TEXT, status TEXT NOT NULL CHECK(status IN
 ('queued','running','completed','failed','cancellation_requested','cancelled')),
 created TEXT NOT NULL, started TEXT, finished TEXT, updated TEXT NOT NULL,
 progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
 attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 1),
 lease_token TEXT, lease_until INTEGER, dispatched INTEGER NOT NULL DEFAULT 0,
 error_code TEXT, provider_status INTEGER, retry_after INTEGER, outcome_unknown INTEGER NOT NULL DEFAULT 0,
 provider_job TEXT, receipt TEXT,
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner),
 FOREIGN KEY(input_ref,workspace,owner) REFERENCES shared_assets(id,workspace,owner),
 FOREIGN KEY(output_ref,workspace,owner) REFERENCES shared_assets(id,workspace,owner),
 UNIQUE(workspace,idempotency_key)
);
CREATE INDEX IF NOT EXISTS shared_job_claim ON shared_jobs(status,lease_until,created,id);
CREATE INDEX IF NOT EXISTS shared_job_workspace ON shared_jobs(workspace,created,id);
CREATE UNIQUE INDEX IF NOT EXISTS shared_job_scope ON shared_jobs(id,workspace,owner);
CREATE INDEX IF NOT EXISTS shared_job_fingerprint ON shared_jobs(workspace,fingerprint,status);
CREATE TABLE IF NOT EXISTS shared_job_keys(
 workspace TEXT NOT NULL, owner TEXT NOT NULL, idempotency_key TEXT NOT NULL,
 job TEXT NOT NULL, fingerprint TEXT NOT NULL, created TEXT NOT NULL,
 PRIMARY KEY(workspace,idempotency_key),
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner),
 FOREIGN KEY(job,workspace,owner) REFERENCES shared_jobs(id,workspace,owner)
);
CREATE TABLE IF NOT EXISTS shared_job_configs(
 job TEXT PRIMARY KEY REFERENCES shared_jobs(id), configuration_digest TEXT NOT NULL,
 created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shared_usage(
 job TEXT PRIMARY KEY REFERENCES shared_jobs(id), workspace TEXT NOT NULL, owner TEXT NOT NULL,
 operation TEXT NOT NULL, units_reserved INTEGER NOT NULL DEFAULT 1,
 state TEXT NOT NULL CHECK(state IN ('reserved','started','completed','failed','cancelled','unknown')),
 provider_usage TEXT, request_id TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner)
);
CREATE INDEX IF NOT EXISTS shared_usage_owner ON shared_usage(owner,state,operation);
"""
