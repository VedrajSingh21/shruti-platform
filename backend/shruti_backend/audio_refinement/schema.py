"""Immutable refinement operations, all input/output audio pinned by provenance."""

AUDIO_REFINEMENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS audio_refinement_operations(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), workspace TEXT NOT NULL,
 operation TEXT NOT NULL, algorithm TEXT NOT NULL, params TEXT NOT NULL,
 checksum TEXT NOT NULL, created TEXT NOT NULL,
 UNIQUE(id,owner,workspace),
 FOREIGN KEY(workspace,owner) REFERENCES shared_workspaces(id,owner)
);
CREATE TABLE IF NOT EXISTS audio_refinement_inputs(
 operation_id TEXT NOT NULL REFERENCES audio_refinement_operations(id),
 ordinal INTEGER NOT NULL, asset TEXT NOT NULL REFERENCES library_audio(id),
 checksum TEXT NOT NULL, PRIMARY KEY(operation_id,ordinal)
);
CREATE INDEX IF NOT EXISTS refinement_input_asset ON audio_refinement_inputs(asset);
CREATE TABLE IF NOT EXISTS audio_refinement_outputs(
 operation_id TEXT NOT NULL REFERENCES audio_refinement_operations(id),
 ordinal INTEGER NOT NULL, asset TEXT NOT NULL UNIQUE REFERENCES library_audio(id),
 checksum TEXT NOT NULL, PRIMARY KEY(operation_id,ordinal)
);
CREATE INDEX IF NOT EXISTS refinement_output_asset ON audio_refinement_outputs(asset);
"""
