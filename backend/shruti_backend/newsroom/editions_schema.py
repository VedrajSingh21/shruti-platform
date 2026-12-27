"""Task 07: immutable multilingual edition manifests and review history."""

EDITIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS news_editions(
 id TEXT PRIMARY KEY, story TEXT NOT NULL REFERENCES news_stories(id),
 owner TEXT NOT NULL REFERENCES users(id), workspace TEXT NOT NULL,
 source_version INTEGER NOT NULL, source_checksum TEXT NOT NULL,
 language TEXT NOT NULL, model TEXT NOT NULL, manifest TEXT NOT NULL,
 fingerprint TEXT NOT NULL, request_key TEXT NOT NULL, created TEXT NOT NULL,
 FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version),
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner),
 UNIQUE(story,request_key), UNIQUE(id,workspace,owner)
);
CREATE INDEX IF NOT EXISTS edition_story ON news_editions(story,language,created,id);
CREATE TABLE IF NOT EXISTS news_edition_chunks(
 edition TEXT NOT NULL, workspace TEXT NOT NULL, owner TEXT NOT NULL,
 ordinal INTEGER NOT NULL, segment_key TEXT NOT NULL, source_start INTEGER NOT NULL,
 source_end INTEGER NOT NULL, source_text TEXT NOT NULL, job TEXT REFERENCES shared_jobs(id),
 PRIMARY KEY(edition,ordinal),
 FOREIGN KEY(edition,workspace,owner) REFERENCES news_editions(id,workspace,owner),
 FOREIGN KEY(job,workspace,owner) REFERENCES shared_jobs(id,workspace,owner)
);
CREATE TABLE IF NOT EXISTS news_edition_revisions(
 edition TEXT NOT NULL REFERENCES news_editions(id), version INTEGER NOT NULL CHECK(version>=1),
 payload TEXT NOT NULL, checksum TEXT NOT NULL, origin TEXT NOT NULL,
 actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
 PRIMARY KEY(edition,version)
);
CREATE TABLE IF NOT EXISTS news_edition_approvals(
 edition TEXT NOT NULL, version INTEGER NOT NULL, checksum TEXT NOT NULL,
 reviewer TEXT NOT NULL REFERENCES users(id), variants TEXT NOT NULL, created TEXT NOT NULL,
 PRIMARY KEY(edition,version),
 FOREIGN KEY(edition,version) REFERENCES news_edition_revisions(edition,version)
);
CREATE TABLE IF NOT EXISTS news_edition_generations(
 edition TEXT NOT NULL, version INTEGER NOT NULL, generation TEXT PRIMARY KEY REFERENCES studio_generations(id),
 request_key TEXT NOT NULL, fingerprint TEXT NOT NULL, created TEXT NOT NULL,
 UNIQUE(edition,request_key),
 FOREIGN KEY(edition,version) REFERENCES news_edition_revisions(edition,version)
);
CREATE TABLE IF NOT EXISTS news_edition_verifications(
 generation TEXT NOT NULL REFERENCES news_edition_generations(generation), request TEXT PRIMARY KEY REFERENCES transcription_requests(id),
 request_key TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(generation,request_key)
);
CREATE TABLE IF NOT EXISTS news_edition_listen_reviews(
 id TEXT PRIMARY KEY, generation TEXT NOT NULL REFERENCES news_edition_generations(generation),
 request TEXT NOT NULL REFERENCES news_edition_verifications(request),
 transcript_checksum TEXT NOT NULL, audio_checksum TEXT NOT NULL,
 reviewer TEXT NOT NULL REFERENCES users(id), decision TEXT NOT NULL,
 note TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news_edition_served(
 generation TEXT NOT NULL REFERENCES news_edition_generations(generation),
 listener TEXT NOT NULL REFERENCES users(id), audio_checksum TEXT NOT NULL,
 served TEXT NOT NULL, PRIMARY KEY(generation,listener)
);
CREATE TABLE IF NOT EXISTS news_edition_risk_jobs(
 edition TEXT NOT NULL, version INTEGER NOT NULL, job TEXT PRIMARY KEY REFERENCES shared_jobs(id),
 request_key TEXT NOT NULL, segment_key TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(edition,request_key),
 FOREIGN KEY(edition,version) REFERENCES news_edition_revisions(edition,version)
);
"""
