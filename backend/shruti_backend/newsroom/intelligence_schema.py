"""Source-version-pinned editorial intelligence history; no automatic approvals."""

INTELLIGENCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS news_intel_claims(
    id TEXT PRIMARY KEY, story TEXT NOT NULL,
    source_version INTEGER NOT NULL, source_checksum TEXT NOT NULL,
    segment_key TEXT NOT NULL, payload TEXT NOT NULL, checksum TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    UNIQUE(story,source_version,segment_key,checksum),
    FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
CREATE INDEX IF NOT EXISTS news_intel_claims_source
    ON news_intel_claims(story,source_version,segment_key);
CREATE TABLE IF NOT EXISTS news_intel_extraction_refs(
    claim TEXT NOT NULL REFERENCES news_intel_claims(id), method TEXT NOT NULL,
    source_ref TEXT NOT NULL, created TEXT NOT NULL,
    PRIMARY KEY(claim,method,source_ref)
);
CREATE TABLE IF NOT EXISTS news_intel_reviews(
    claim TEXT NOT NULL REFERENCES news_intel_claims(id), version INTEGER NOT NULL,
    payload TEXT NOT NULL, checksum TEXT NOT NULL,
    reviewer TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    PRIMARY KEY(claim,version)
);
CREATE TABLE IF NOT EXISTS news_intel_applications(
    story TEXT NOT NULL, source_version INTEGER NOT NULL,
    claim TEXT NOT NULL REFERENCES news_intel_claims(id), review_version INTEGER NOT NULL,
    applied_key TEXT, created TEXT NOT NULL,
    PRIMARY KEY(story,source_version,claim),
    FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version),
    FOREIGN KEY(claim,review_version) REFERENCES news_intel_reviews(claim,version)
);
CREATE TABLE IF NOT EXISTS news_intel_jobs(
    id TEXT PRIMARY KEY, story TEXT NOT NULL, source_version INTEGER NOT NULL,
    source_checksum TEXT NOT NULL, segment_key TEXT NOT NULL, purpose TEXT NOT NULL,
    owner TEXT NOT NULL REFERENCES users(id), workspace TEXT NOT NULL REFERENCES shared_workspaces(id),
    job TEXT NOT NULL REFERENCES shared_jobs(id), prompt_checksum TEXT NOT NULL,
    result_status TEXT NOT NULL DEFAULT 'pending', result_error TEXT,
    result_checksum TEXT, created TEXT NOT NULL,
    UNIQUE(story,source_version,segment_key,purpose,owner,prompt_checksum),
    FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
CREATE TABLE IF NOT EXISTS news_intel_drafts(
    id TEXT PRIMARY KEY, story TEXT NOT NULL, source_version INTEGER NOT NULL,
    source_checksum TEXT NOT NULL, segment_key TEXT NOT NULL, purpose TEXT NOT NULL,
    job TEXT REFERENCES news_intel_jobs(id), created TEXT NOT NULL,
    FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
CREATE TABLE IF NOT EXISTS news_intel_draft_versions(
    draft TEXT NOT NULL REFERENCES news_intel_drafts(id), version INTEGER NOT NULL,
    payload TEXT NOT NULL, checksum TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    PRIMARY KEY(draft,version)
);
CREATE TABLE IF NOT EXISTS news_intel_draft_approvals(
    draft TEXT NOT NULL, version INTEGER NOT NULL, checksum TEXT NOT NULL,
    reviewer TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    PRIMARY KEY(draft,version),
    FOREIGN KEY(draft,version) REFERENCES news_intel_draft_versions(draft,version)
);
"""
