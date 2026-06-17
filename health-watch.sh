#!/usr/bin/env bash
# Poll the broker health endpoint on a fixed interval. On any non-200 OR any
# curl failure (timeout / connection refused), print the full verbose response.
#
# Why it also prints connect time on healthy checks: the NLB health check on
# this port is TCP-only and is failing as a *connect timeout* under load, not as
# an HTTP error. So watch `connect=` — if it starts climbing toward the 10s NLB
# timeout, that's the accept-queue backing up, even while the body is still 200.
#
# Usage:  ./health-watch.sh [URL] [INTERVAL_SECONDS] [MAX_TIME_SECONDS]
# Default: http://localhost:32470/checks/health/_execute  every 10s, 10s timeout
#   tip:   ./health-watch.sh | tee -a health-watch.log

URL="${1:-http://localhost:32470/checks/health/_execute}"
INTERVAL="${2:-10}"
MAX_TIME="${3:-10}"     # match the NLB health-check timeout
SLOW="${SLOW:-1.0}"     # warn if connect takes longer than this (seconds)

echo "watching $URL every ${INTERVAL}s (timeout ${MAX_TIME}s); flagging non-200/timeouts. Ctrl-C to stop."

while true; do
  ts="$(date '+%Y-%m-%d %H:%M:%S')"
  body="$(mktemp)"; verbose="$(mktemp)"

  metrics="$(curl -s -v -k -o "$body" --stderr "$verbose" \
      --max-time "$MAX_TIME" \
      -w '%{http_code} %{time_namelookup} %{time_connect} %{time_starttransfer} %{time_total}' \
      "$URL")"
  rc=$?
  read -r code t_dns t_conn t_first t_total <<<"$metrics"

  if [ "$rc" -ne 0 ] || [ "$code" != "200" ]; then
    echo "=================================================================="
    echo "[$ts] NOT HEALTHY  http_code=${code:-000}  curl_exit=$rc  connect=${t_conn}s  total=${t_total}s"
    [ "$rc" -ne 0 ] && echo "  (curl_exit $rc — e.g. 28=timeout, 7=connection refused)"
    echo "----- curl -v (request/response headers, connection) -----"
    cat "$verbose"
    echo "----- response body -----"
    cat "$body"; echo
    echo "=================================================================="
  else
    # healthy heartbeat — watch connect time for early warning
    warn=""
    awk "BEGIN{exit !($t_conn > $SLOW)}" && warn="  <-- SLOW CONNECT"
    printf '[%s] ok   code=%s  connect=%ss  total=%ss%s\n' "$ts" "$code" "$t_conn" "$t_total" "$warn"
  fi

  rm -f "$body" "$verbose"
  sleep "$INTERVAL"
done
