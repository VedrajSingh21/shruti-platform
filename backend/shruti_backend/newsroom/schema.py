"""Additive newsroom tables. Original research data is unchanged."""

NEWSROOM_SCHEMA = """
CREATE TABLE IF NOT EXISTS news_stories(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
    source_language TEXT NOT NULL, target_languages TEXT NOT NULL,
    current_version INTEGER NOT NULL CHECK(current_version>=1), created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS news_owner ON news_stories(owner,updated,id);
CREATE TABLE IF NOT EXISTS news_members(
    story TEXT NOT NULL REFERENCES news_stories(id), user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK(role IN ('editor','reviewer')), created TEXT NOT NULL,
    PRIMARY KEY(story,user_id)
);
CREATE INDEX IF NOT EXISTS news_member_user ON news_members(user_id,story);
CREATE TABLE IF NOT EXISTS news_invites(
    id TEXT PRIMARY KEY, story TEXT NOT NULL REFERENCES news_stories(id),
    token_digest TEXT NOT NULL UNIQUE, role TEXT NOT NULL CHECK(role IN ('editor','reviewer')),
    expires INTEGER NOT NULL, claimed_by TEXT REFERENCES users(id), revoked INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news_sources(
    story TEXT NOT NULL REFERENCES news_stories(id), version INTEGER NOT NULL CHECK(version>=1),
    payload TEXT NOT NULL, checksum TEXT NOT NULL, reason TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    PRIMARY KEY(story,version)
);
CREATE TABLE IF NOT EXISTS news_source_reviews(
    story TEXT NOT NULL, version INTEGER NOT NULL, checksum TEXT NOT NULL,
    reviewer TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    PRIMARY KEY(story,version), FOREIGN KEY(story,version) REFERENCES news_sources(story,version)
);
CREATE TABLE IF NOT EXISTS news_variants(
    id TEXT PRIMARY KEY, story TEXT NOT NULL REFERENCES news_stories(id),
    segment_key TEXT NOT NULL, language TEXT NOT NULL, version INTEGER NOT NULL,
    source_version INTEGER NOT NULL, source_segment_digest TEXT NOT NULL,
    payload TEXT NOT NULL, checksum TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    UNIQUE(story,segment_key,language,version), UNIQUE(story,id),
    FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
CREATE INDEX IF NOT EXISTS news_variant_heads ON news_variants(story,segment_key,language,version DESC);
CREATE TABLE IF NOT EXISTS news_script_reviews(
    variant TEXT PRIMARY KEY REFERENCES news_variants(id), checksum TEXT NOT NULL,
    reviewer TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news_generation_drafts(
    id TEXT PRIMARY KEY, story TEXT NOT NULL, variant TEXT NOT NULL,
    payload TEXT NOT NULL, checksum TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    UNIQUE(variant,checksum), UNIQUE(variant,id),
    FOREIGN KEY(story,variant) REFERENCES news_variants(story,id)
);
CREATE TABLE IF NOT EXISTS news_assets(
    id TEXT PRIMARY KEY, story TEXT NOT NULL, variant TEXT NOT NULL,
    sample TEXT NOT NULL REFERENCES audio(id), audio_digest TEXT NOT NULL,
    sequence INTEGER NOT NULL, source_kind TEXT NOT NULL CHECK(source_kind IN ('synthetic_narration','human_narration')),
    producer TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL, generation_draft TEXT,
    UNIQUE(variant,sequence), FOREIGN KEY(story,variant) REFERENCES news_variants(story,id),
    FOREIGN KEY(variant,generation_draft) REFERENCES news_generation_drafts(variant,id)
);
CREATE INDEX IF NOT EXISTS news_asset_variant ON news_assets(variant,sequence DESC);
CREATE INDEX IF NOT EXISTS news_asset_sample ON news_assets(sample);
CREATE TABLE IF NOT EXISTS news_screens(
    id TEXT PRIMARY KEY, asset TEXT NOT NULL REFERENCES news_assets(id), sequence INTEGER NOT NULL,
    transcript TEXT NOT NULL, provenance TEXT NOT NULL CHECK(provenance IN ('manual','imported_asr')),
    result TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    UNIQUE(asset,sequence), UNIQUE(asset,id)
);
CREATE TABLE IF NOT EXISTS news_served(
    asset TEXT NOT NULL REFERENCES news_assets(id), listener TEXT NOT NULL REFERENCES users(id),
    digest TEXT NOT NULL, served TEXT NOT NULL, PRIMARY KEY(asset,listener)
);
CREATE TABLE IF NOT EXISTS news_audio_reviews(
    id TEXT PRIMARY KEY, asset TEXT NOT NULL REFERENCES news_assets(id), screen TEXT NOT NULL,
    sequence INTEGER NOT NULL, reviewer TEXT NOT NULL REFERENCES users(id),
    decision TEXT NOT NULL CHECK(decision IN ('approved','needs_correction','unresolved')),
    script_checksum TEXT NOT NULL, audio_digest TEXT NOT NULL, claims TEXT NOT NULL,
    note TEXT NOT NULL, disclosure INTEGER NOT NULL, created TEXT NOT NULL,
    UNIQUE(asset,sequence), FOREIGN KEY(asset,screen) REFERENCES news_screens(asset,id)
);
CREATE TABLE IF NOT EXISTS news_corrections(
    id TEXT PRIMARY KEY, story TEXT NOT NULL REFERENCES news_stories(id),
    from_version INTEGER NOT NULL, to_version INTEGER NOT NULL, segment_key TEXT NOT NULL,
    change_kind TEXT NOT NULL CHECK(change_kind IN ('added','changed','removed')),
    payload TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(story,to_version,segment_key),
    FOREIGN KEY(story,from_version) REFERENCES news_sources(story,version),
    FOREIGN KEY(story,to_version) REFERENCES news_sources(story,version)
);
CREATE INDEX IF NOT EXISTS news_correction_story ON news_corrections(story,to_version);
CREATE TABLE IF NOT EXISTS news_releases(
    id TEXT PRIMARY KEY, story TEXT NOT NULL REFERENCES news_stories(id),
    source_version INTEGER NOT NULL, manifest TEXT NOT NULL, checksum TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
    UNIQUE(story,checksum), FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
CREATE TABLE IF NOT EXISTS news_events(
    id INTEGER PRIMARY KEY AUTOINCREMENT, story TEXT NOT NULL REFERENCES news_stories(id),
    actor TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL, object_id TEXT NOT NULL,
    detail TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS news_events_story ON news_events(story,id DESC);
"""
