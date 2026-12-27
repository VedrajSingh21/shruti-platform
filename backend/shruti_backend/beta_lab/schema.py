"""Immutable suite revisions, exact approved manifests, and append-only listening evidence."""

BETA_LAB_SCHEMA = """
CREATE TABLE IF NOT EXISTS beta_suites(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), workspace TEXT NOT NULL,
 title TEXT NOT NULL, payload TEXT NOT NULL, checksum TEXT NOT NULL, created TEXT NOT NULL,
 UNIQUE(id,owner,workspace), FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner)
);
CREATE INDEX IF NOT EXISTS beta_suite_owner ON beta_suites(owner,created,id);
CREATE TABLE IF NOT EXISTS beta_control_refs(
 suite_id TEXT NOT NULL REFERENCES beta_suites(id), asset_id TEXT NOT NULL REFERENCES library_audio(id),
 PRIMARY KEY(suite_id,asset_id)
);
CREATE TABLE IF NOT EXISTS beta_runs(
 id TEXT PRIMARY KEY, suite_id TEXT NOT NULL, owner TEXT NOT NULL, workspace TEXT NOT NULL,
 phase TEXT NOT NULL CHECK(phase IN ('screening','confirmation')),
 prior_run TEXT REFERENCES beta_runs(id), manifest TEXT NOT NULL, checksum TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('draft','approved','completed','partial','cancelled')),
 approved_at TEXT, created TEXT NOT NULL, config_pin TEXT NOT NULL,
 FOREIGN KEY(suite_id,owner,workspace) REFERENCES beta_suites(id,owner,workspace)
);
CREATE INDEX IF NOT EXISTS beta_run_owner ON beta_runs(owner,created,id);
CREATE TABLE IF NOT EXISTS beta_trials(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES beta_runs(id),
 ordinal INTEGER NOT NULL, trial_key TEXT NOT NULL, generation_id TEXT REFERENCES studio_generations(id),
 audio_asset TEXT REFERENCES library_audio(id), transcription_id TEXT REFERENCES transcription_requests(id),
 transcript_id TEXT REFERENCES transcripts(id), evidence TEXT, evidence_sha TEXT,
 status TEXT NOT NULL CHECK(status IN ('pending','generating','transcribing','evaluated','failed','cancelled')),
 error TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
 UNIQUE(run_id,ordinal), UNIQUE(run_id,trial_key)
);
CREATE INDEX IF NOT EXISTS beta_trial_active ON beta_trials(run_id,status,ordinal);
CREATE TABLE IF NOT EXISTS beta_reviews(
 id TEXT PRIMARY KEY, trial_id TEXT NOT NULL REFERENCES beta_trials(id),
 reviewer TEXT NOT NULL REFERENCES users(id), evidence_sha TEXT NOT NULL,
 verdict TEXT NOT NULL CHECK(verdict IN ('correct','incorrect','uncertain')), note TEXT NOT NULL,
 independently_listened INTEGER NOT NULL CHECK(independently_listened IN (0,1)),
 created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beta_acoustic_reports(
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES beta_runs(id),
 pair_key TEXT NOT NULL, repeat INTEGER NOT NULL CHECK(repeat BETWEEN 1 AND 5),
 comparison_id TEXT REFERENCES comparison_lab_reports(id), payload TEXT NOT NULL,
 payload_sha TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(run_id,pair_key,repeat)
);
"""
