# DS1 Router Lock — Telemetry Ingest Cloudflare Worker

Privacy-safe HTTPS ingest endpoint (`POST /report`) that validates strict allowlist telemetry JSON payloads and deduplicates them into GitHub Issues labeled `auto-triage`.

## Security Guarantees
- Accepts only `POST /report` with `Content-Type: application/json` and max body size **16 KB**.
- Rejects any unknown field, missing required field, oversized string, or invalid `fingerprint` with `400`.
- Per-IP sliding-window rate limiting (`429` with `Retry-After`).
- Deduplicates open `auto-triage` issues by `[fp:<fingerprint>]` (comments on an existing open issue instead of creating duplicates).
- Wraps every issue/comment body with an explicit untrusted-data banner and fenced JSON block.
- Zero secrets committed to the repository (`GITHUB_TOKEN` is stored exclusively as a Wrangler secret).

## Setup & Deployment

1. Create a fine-grained GitHub Personal Access Token scoped **only** to `ds1s1s1/ds1-router-lock` with **Issues: Read and write** permission.
2. Ensure the `auto-triage` and `triage-pr-ready` labels exist in the repository.
3. Upload the secret and deploy from `workers/telemetry-ingest/`:

```powershell
cd workers/telemetry-ingest
wrangler secret put GITHUB_TOKEN
wrangler deploy
```

4. Point the desktop client at your deployed worker URL (`https://<worker>.workers.dev/report`) by setting either:
   - Environment variable `DS1_TELEMETRY_URL=https://<worker>.workers.dev/report`, or
   - `TELEMETRY_ENDPOINT_URL` in `ds1_router_lock/constants.py` before packaging a release.

## Manual Smoke Test (After Deployment)
- Invalid key / oversized payload -> `400` / `413`
- Non-POST or wrong path -> `405` / `404`
- Valid allowlist payload -> `201` (creates issue) then `200` on repeat (comments on existing issue)
