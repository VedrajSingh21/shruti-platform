# Speech Atlas — Task 13

**Actual acceptance update:** a private versioned dataset now references actual public-model recordings and an authorized reference. Missing transcripts were reported rather than fabricated; no private dataset or recording has been published. See [direct acceptance](DIRECT_PROVIDER_ACCEPTANCE.md).

Speech Atlas at `/hub/datasets` is a private resource index and a versioned
dataset workspace. It is separate from the earlier PCM research dataset surface
(`/hub/datasets/legacy`); no existing dataset rows are rewritten.

## Data flow

1. Create a dataset in an owned shared workspace (default Audio Library).
2. Upload authorized recordings through the common FFmpeg ingestion path or use
   microphone recording; alternatively attach existing owned assets in the
   same workspace. Dataset recording rows reference exact Audio Library IDs
   and checksums; the audio bytes are not copied.
3. Supply rights and license notes, language, speech type and tags at dataset or
   file level. Select a previously saved transcript and its exact version, or
   provide clearly identified manual transcript text. Metadata can be updated
   without altering original recording bytes.
4. Validate retained bytes, analysis PCM metadata, duplicate checksums,
   missing transcripts, source-bound transcript version integrity, timestamp
   ranges and supplied declared metadata. A failed validation is a real issue,
   not a provider prediction. Rights notes are user attestations and are not
   independently verified.
5. Save an immutable snapshot (including validation outcomes), compare versions,
   preview pinned recordings and export a JSON manifest. Export has authenticated
   relative download links for the original retained audio; it is not a public
   share or an archive that duplicates media. Audio pinned by an active dataset
   or any saved snapshot is protected from deletion.
6. Open an asset in Voice Anatomy, Comparison Lab (select the second recording
   separately) or Stress Lab (select additional recordings for a series) through
   the common library selection flow.

## Metadata imports

POST multipart to `/api/v1/hub/datasets/{dataset_id}/metadata` with one UTF-8 CSV
or JSON file. CSV uses a header row; JSON accepts an array or an object with
an `items` array. Each item must have an existing owned `asset_id` in the
dataset's workspace. Unknown fields and arbitrary media URLs are rejected.
CSV tags use semicolons; JSON tags are arrays.

Example CSV headers (populate with actual IDs and user-provided metadata):

```csv
asset_id,transcript_id,transcript_version,language,speech_type,license,consent,tags,start_ms,end_ms,declared_duration_ms,declared_sample_rate,declared_channels
```

Instead of transcript ID and version, use a `transcript_text` column for a
manually supplied transcript. Both modes cannot be selected simultaneously.
Omitted or malformed annotations are not fabricated. Re-importing a matching
asset ID updates its draft metadata; immutable snapshots retain old values.
A batch with a missing/unauthorized asset or invalid schema is rolled back.

Limits: 100 datasets per account, 100 files per dataset, 100 versions per
dataset, 2 MiB metadata import, 8 MiB snapshot/export manifest. Audio files
remain subject to the shared library limits. Use separate datasets for larger
collections.

## API

All paths below have prefix `/api/v1/hub` and require a local authenticated session.

| Method | Path | Purpose |
|---|---|---|
| GET | /resources or /search | Paginated real resource listing |
| POST | /datasets | Create private dataset |
| GET/PATCH | /datasets/{id} | Retrieve/update dataset |
| POST | /datasets/{id}/files | Attach or update owned asset metadata |
| DELETE | /datasets/{id}/files/{asset_id} | Unlink draft item; do not delete recording |
| POST | /datasets/{id}/metadata | Import CSV/JSON metadata |
| GET | /datasets/{id}/files/{asset_id}/transcripts | List source-bound transcript choices |
| POST | /datasets/{id}/validate | Recheck persisted data |
| POST | /datasets/{id}/versions | Create immutable manifest snapshot |
| GET | /datasets/{id}/versions/{version} | Inspect exact saved snapshot |
| GET | /datasets/{id}/compare?from_version=1&to_version=2 | Compare changed metadata/recordings |
| GET | /datasets/{id}/export?version=1 | Download a bounded private manifest |

Search accepts `q`, `resource_type`, `language`, `speech_type`, `license`,
`tag`, `project_id`, `workspace_id`, `start_date`, `end_date`, `limit`
and `offset`. Metadata used in search comes from actual owned records,
including approved source revisions, approved newsroom narration, saved Studio
scripts and their versioned glossaries, saved language editions, actual library
recordings, datasets and profiles, experiments and verification records.
Model and benchmark definitions are separately labeled configuration entries;
they are not recordings, generated speech evidence or completed benchmarks.
No public dataset publishing is implemented.

## Verification

The dedicated integration tests use temporary accounts/databases and real
FFmpeg-decoded isolated synthetic test fixture bytes only. They test private
ownership, cross-account isolation, rollback of invalid batches, version-pinned
transcripts, duplicate hashes, metadata/timestamp checks, saved snapshot
diff/export, retained media downloads after restart and linked-asset protection.
No live provider call or credit is required. No fixture data appears in a
regular workspace.
