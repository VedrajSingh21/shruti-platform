#!/bin/sh
set -eu
: "${SHRUTI_POSTGRES_DSN:?Private server database connection required}"
: "${SHRUTI_APP_ORIGIN:?Exact public HTTPS origin required}"
case "$SHRUTI_APP_ORIGIN" in https://*) ;; *) exit 1;; esac
export SHRUTI_ENABLE_LIVE=0 SHRUTI_FOUNDATION_ENABLE=0 SHRUTI_LOCAL_AUTH=0 SHRUTI_SKIP_DOTENV=1
export SHRUTI_HOSTED_PUBLIC_PREVIEW="${SHRUTI_HOSTED_PUBLIC_PREVIEW:-1}"
unset SARVAM_API_KEY SARVAM_TTS_MODEL SARVAM_TTS_VOICE SARVAM_TTS_VOICE_TWO
python -m uvicorn shruti_backend.main:app --host 127.0.0.1 --port 8000 --no-access-log &
backend_pid=$!
trap 'kill "$backend_pid" 2>/dev/null || true' EXIT INT TERM
ready=0
for i in $(seq 1 30); do
 if curl -fsS --max-time 2 http://127.0.0.1:8000/api/v1/ready >/dev/null 2>&1; then ready=1; break; fi
 kill -0 "$backend_pid" 2>/dev/null || exit 1
 sleep 1
done
[ "$ready" = 1 ] || exit 1
unset SHRUTI_POSTGRES_DSN SHRUTI_HOSTED_GUEST_CODE
cd /app/frontend
HOSTNAME=0.0.0.0 node server.js &
web_pid=$!
trap 'kill "$backend_pid" "$web_pid" 2>/dev/null || true' EXIT INT TERM
wait "$web_pid"
