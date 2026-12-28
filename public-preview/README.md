# Shruti public demo deployment

[Live public demonstration](https://shruti-platform.vercel.app/). Vercel serves a static, read-only submission demonstration. It is **not** a hosted authenticated newsroom. The actual FastAPI/SQLite workspace, private audio, background jobs, and provider credentials remain local. No API key, account data, upload endpoint, or fake provider output is deployed.

Build an isolated directory from the repository root:

```sh
python public-preview/build.py /path/to/new/output
cd /path/to/new/output
vercel deploy --prod
```

The builder copies only explicitly allowlisted screenshots, brand illustration, the public first-time setup helper, and the narrated demo whose SHA-256 is pinned. For offline assembly supply `--video /path/to/Shruti-Narrated-Submission-Demo.mp4`. Never deploy the full repository or private folder. Use a Hobby project; do not enable paid features. For the full private workspace follow [Quickstart](../docs/QUICKSTART.md).
