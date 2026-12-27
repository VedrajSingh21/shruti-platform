"""Immutable original source documents and extraction runs, attached to existing newsroom versions."""

INGESTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS news_ingestion_documents(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
 kind TEXT NOT NULL CHECK(kind IN ('txt','markdown','docx','pdf','url','audio','video')),
 filename TEXT NOT NULL, mime TEXT NOT NULL, source_attribution TEXT NOT NULL,
 sha256 TEXT NOT NULL, size INTEGER NOT NULL CHECK(size>0), original_bytes BLOB,
 audio_asset TEXT REFERENCES library_audio(id), created TEXT NOT NULL,
 CHECK((original_bytes IS NULL) != (audio_asset IS NULL)),
 UNIQUE(id,owner)
);
CREATE INDEX IF NOT EXISTS news_ingestion_doc_owner ON news_ingestion_documents(owner,created);
CREATE TABLE IF NOT EXISTS news_ingestion_extractions(
 id TEXT PRIMARY KEY, document TEXT NOT NULL REFERENCES news_ingestion_documents(id),
 method TEXT NOT NULL CHECK(method IN ('local','sarvam_document','transcript')),
 status TEXT NOT NULL CHECK(status IN ('extracted','partial','unreadable','needs_ocr')),
 text TEXT NOT NULL, sections TEXT NOT NULL, warnings TEXT NOT NULL,
 sha256 TEXT NOT NULL, job TEXT REFERENCES shared_jobs(id), transcript_version TEXT REFERENCES transcript_versions(id),
 actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
 UNIQUE(id,document), UNIQUE(document,job), UNIQUE(document,transcript_version)
);
CREATE TABLE IF NOT EXISTS news_ingestion_ocr(
 document TEXT PRIMARY KEY REFERENCES news_ingestion_documents(id),
 job TEXT NOT NULL REFERENCES shared_jobs(id), asset TEXT NOT NULL REFERENCES shared_assets(id),
 actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news_ingestion_attachments(
 story TEXT NOT NULL REFERENCES news_stories(id), document TEXT NOT NULL REFERENCES news_ingestion_documents(id),
 actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
 PRIMARY KEY(story,document)
);
CREATE TABLE IF NOT EXISTS news_ingestion_source_links(
 story TEXT NOT NULL, source_version INTEGER NOT NULL, document TEXT NOT NULL REFERENCES news_ingestion_documents(id),
 extraction TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
 PRIMARY KEY(story,source_version,document),
 FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version),
 FOREIGN KEY(extraction,document) REFERENCES news_ingestion_extractions(id,document)
);
CREATE TABLE IF NOT EXISTS news_ingestion_review_requests(
 story TEXT NOT NULL, source_version INTEGER NOT NULL, actor TEXT NOT NULL REFERENCES users(id),
 created TEXT NOT NULL, PRIMARY KEY(story,source_version),
 FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
CREATE TABLE IF NOT EXISTS news_ingestion_archive(
 story TEXT PRIMARY KEY REFERENCES news_stories(id), actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news_ingestion_notes(
 id TEXT PRIMARY KEY, story TEXT NOT NULL, source_version INTEGER NOT NULL, actor TEXT NOT NULL REFERENCES users(id),
 text TEXT NOT NULL, created TEXT NOT NULL, FOREIGN KEY(story,source_version) REFERENCES news_sources(story,version)
);
"""
