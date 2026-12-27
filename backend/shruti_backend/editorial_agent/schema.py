"""Persistent sessions, exact proposals, and results; no private chain of thought."""

EDITORIAL_AGENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS editorial_agent_sessions(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, workspace TEXT NOT NULL, story TEXT REFERENCES news_stories(id),
 title TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner), UNIQUE(id,owner)
);
CREATE TABLE IF NOT EXISTS editorial_agent_messages(
 id TEXT PRIMARY KEY, session TEXT NOT NULL, owner TEXT NOT NULL,
 instruction TEXT NOT NULL, created TEXT NOT NULL,
 FOREIGN KEY(session,owner) REFERENCES editorial_agent_sessions(id,owner), UNIQUE(id,session)
);
CREATE TABLE IF NOT EXISTS editorial_agent_operations(
 id TEXT PRIMARY KEY, session TEXT NOT NULL, owner TEXT NOT NULL, message TEXT NOT NULL,
 tool TEXT NOT NULL, proposal TEXT NOT NULL, checksum TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('awaiting_approval','running','completed','failed','cancelled')),
 approval TEXT, output TEXT, output_checksum TEXT, error TEXT, created TEXT NOT NULL, updated TEXT NOT NULL,
 FOREIGN KEY(session,owner) REFERENCES editorial_agent_sessions(id,owner),
 FOREIGN KEY(message,session) REFERENCES editorial_agent_messages(id,session)
);
CREATE TABLE IF NOT EXISTS editorial_agent_cancellations(
 id TEXT PRIMARY KEY, operation TEXT NOT NULL REFERENCES editorial_agent_operations(id),
 job TEXT NOT NULL REFERENCES shared_jobs(id), owner TEXT NOT NULL REFERENCES users(id),
 result TEXT NOT NULL, checksum TEXT NOT NULL, created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS editorial_agent_scope ON editorial_agent_sessions(owner,updated);
CREATE INDEX IF NOT EXISTS editorial_agent_op_scope ON editorial_agent_operations(session,created,id);
"""
