#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"

check_get() {
  local path="$1"
  local started
  started="$(python - <<'PY'
import time
print(time.time())
PY
)"
  local status
  status="$(curl --noproxy '*' -s -o /tmp/smoke.out -w '%{http_code}' "$BASE_URL$path")"
  local ended
  ended="$(python - <<'PY'
import time
print(time.time())
PY
)"
  python - <<PY
start = float("$started")
end = float("$ended")
print("GET", "$path", "$status", f"{end-start:.3f}s")
PY
}

check_post_risk() {
  local started
  started="$(python - <<'PY'
import time
print(time.time())
PY
)"
  local status
  status="$(curl --noproxy '*' -s -o /tmp/smoke.out -w '%{http_code}' -X POST "$BASE_URL/risk/calculate" -H 'Content-Type: application/json' -d '{"use_live_features": true, "policy_shock": 0}')"
  local ended
  ended="$(python - <<'PY'
import time
print(time.time())
PY
)"
  python - <<PY
start = float("$started")
end = float("$ended")
print("POST", "/risk/calculate", "$status", f"{end-start:.3f}s")
PY
}

check_get "/"
check_get "/inventory/overview"
check_get "/arbitrage/spread"
check_get "/sentiment/overview"
check_post_risk
