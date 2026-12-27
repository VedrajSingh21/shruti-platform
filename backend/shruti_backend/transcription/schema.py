"""Additive v11 transcription jobs and immutable, timestamped versions."""

TRANSCRIPTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS transcription_requests(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, workspace TEXT NOT NULL, source_asset TEXT NOT NULL,
 source_sha TEXT NOT NULL, analysis_sha TEXT NOT NULL, duration_ms INTEGER NOT NULL CHECK(duration_ms>0),
 configuration TEXT NOT NULL, fingerprint TEXT NOT NULL, created TEXT NOT NULL,
 materialization_error TEXT, parent TEXT REFERENCES transcription_requests(id),
 UNIQUE(id,workspace,owner),
 FOREIGN KEY(source_asset,workspace,owner) REFERENCES library_audio(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS transcription_scope ON transcription_requests(owner,created,id);
CREATE INDEX IF NOT EXISTS transcription_fingerprint ON transcription_requests(owner,workspace,fingerprint);
CREATE TABLE IF NOT EXISTS transcription_keys(
 owner TEXT NOT NULL, workspace TEXT NOT NULL, key TEXT NOT NULL, request TEXT NOT NULL,
 fingerprint TEXT NOT NULL, PRIMARY KEY(workspace,key),
 FOREIGN KEY(request,workspace,owner) REFERENCES transcription_requests(id,workspace,owner)
);
CREATE TABLE IF NOT EXISTS transcription_chunks(
 source_asset TEXT NOT NULL, analysis_sha TEXT NOT NULL, start_frame INTEGER NOT NULL, end_frame INTEGER NOT NULL,
 owner TEXT NOT NULL, workspace TEXT NOT NULL, shared_asset TEXT NOT NULL,
 PRIMARY KEY(source_asset,analysis_sha,start_frame,end_frame),
 FOREIGN KEY(source_asset,workspace,owner) REFERENCES library_audio(id,workspace,owner),
 FOREIGN KEY(shared_asset,workspace,owner) REFERENCES shared_assets(id,workspace,owner)
);
CREATE TABLE IF NOT EXISTS transcription_parts(
 request TEXT NOT NULL, ordinal INTEGER NOT NULL, owner TEXT NOT NULL, workspace TEXT NOT NULL,
 start_frame INTEGER NOT NULL, end_frame INTEGER NOT NULL, job TEXT NOT NULL, input_asset TEXT NOT NULL,
 PRIMARY KEY(request,ordinal),
 FOREIGN KEY(request,workspace,owner) REFERENCES transcription_requests(id,workspace,owner),
 FOREIGN KEY(job,workspace,owner) REFERENCES shared_jobs(id,workspace,owner),
 FOREIGN KEY(input_asset,workspace,owner) REFERENCES shared_assets(id,workspace,owner)
);
CREATE TABLE IF NOT EXISTS transcripts(
 id TEXT PRIMARY KEY, request TEXT NOT NULL UNIQUE, owner TEXT NOT NULL, workspace TEXT NOT NULL,
 current_version INTEGER NOT NULL CHECK(current_version>=1), created TEXT NOT NULL, updated TEXT NOT NULL,
 FOREIGN KEY(request,workspace,owner) REFERENCES transcription_requests(id,workspace,owner),
 UNIQUE(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS transcripts_owner ON transcripts(owner,updated,id);
CREATE TABLE IF NOT EXISTS transcript_versions(
 id TEXT PRIMARY KEY, transcript TEXT NOT NULL REFERENCES transcripts(id), version INTEGER NOT NULL CHECK(version>=1),
 parent_version INTEGER, kind TEXT NOT NULL CHECK(kind IN ('provider_original','human_corrected','translated','subtitle_rendition')),
 language TEXT, title TEXT NOT NULL, text TEXT NOT NULL, words TEXT NOT NULL, metadata TEXT NOT NULL,
 checksum TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(transcript,version)
);
CREATE TABLE IF NOT EXISTS transcript_cues(
 version_id TEXT NOT NULL REFERENCES transcript_versions(id), ordinal INTEGER NOT NULL, text TEXT NOT NULL,
 start_ms INTEGER, end_ms INTEGER, speaker TEXT, provenance TEXT NOT NULL,
 CHECK((start_ms IS NULL AND end_ms IS NULL) OR (start_ms>=0 AND end_ms>=start_ms)),
 PRIMARY KEY(version_id,ordinal)
);
"""
