# Shruti public demo deployment

[Live public demonstration](https://shruti-platform.vercel.app/). This static, read-only submission demonstration links to the separately hosted [live temporary newsroom preview](https://shruti-workspace.vercel.app/signin) with real FastAPI, Supabase PostgreSQL and FFmpeg. The full local workspace and verified evidence remain available; verified identity and public paid provider access are not part of the preview. The static demo itself contains no credentials or private account data.

Build an isolated directory from the repository root:

```sh
python public-preview/build.py /path/to/new/output
cd /path/to/new/output
vercel deploy --prod
```

The builder copies only explicitly allowlisted screenshots, brand illustration, the public first-time setup helper, and the narrated demo whose SHA-256 is pinned. For offline assembly supply `--video /path/to/Shruti-Narrated-Submission-Demo.mp4`. Never deploy the full repository or private folder. Use a Hobby project; do not enable paid features. For the full private workspace follow [Quickstart](../docs/QUICKSTART.md).
