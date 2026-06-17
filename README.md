# mqtt-ping

A tiny MQTT broker liveness checker. Every N seconds (default 5) it opens a
fresh connection, attempts to authenticate, and disconnects.

It checks **liveness, not auth**: if the broker answers our CONNECT with a
CONNACK — even one that rejects our credentials ("Not authorized") — the
broker is **UP**. It's only **DOWN** when the handshake never completes
(connection refused, host unreachable, or no CONNACK before the timeout).

## Run

```bash
uv run main.py --host broker.example.com --port 1883
```

Single check (exit 0 = UP, 1 = DOWN), handy for scripts/monitoring:

```bash
uv run main.py --once --host broker.example.com
```

## Options

All flags also read from env vars:

| flag | env | default |
|------|-----|---------|
| `--host` | `MQTT_HOST` | `localhost` |
| `--port` | `MQTT_PORT` | `1883` |
| `--username` | `MQTT_USERNAME` | `healthcheck` |
| `--password` | `MQTT_PASSWORD` | `healthcheck` |
| `--client-id` | `MQTT_CLIENT_ID` | `mqtt-ping` |
| `--interval` | `MQTT_INTERVAL` | `5` (seconds) |
| `--timeout` | `MQTT_TIMEOUT` | `5` (seconds per attempt) |
| `--keepalive` | `MQTT_KEEPALIVE` | `10` |
| `--tls` | — | off (use with `--port 8883`) |
| `--insecure` | — | with `--tls`, skip cert/hostname check (liveness only) |
| `--once` | — | loop forever unless set |

### TLS behind a load balancer

If the broker sits behind an LB whose cert doesn't match the LB's own
hostname, strict verification fails. For a pure liveness check, add
`--insecure`:

```bash
uv run main.py --host <lb-host> --port 8883 --tls --insecure
```

## Example

Each line ends with how long the broker took to answer (or to fail/time out):

```
$ uv run main.py --host test.mosquitto.org --port 1884 --username bad --password bad
2026-06-16 14:03:39  Pinging MQTT broker at test.mosquitto.org:1884 every 5.0s (Ctrl-C to stop)
2026-06-16 14:03:40  [UP] test.mosquitto.org:1884 — broker responded, auth rejected (Not authorized) (112 ms)
2026-06-16 14:03:45  [UP] test.mosquitto.org:1884 — broker responded, auth rejected (Not authorized) (98 ms)
```

## `health-watch.sh` — HTTP health-endpoint watcher

A small companion script for watching a broker's **HTTP health endpoint**. It
polls on a fixed interval and prints the **full verbose response** on any
**non-200 or timeout**, plus a one-line **connect-time heartbeat** every cycle.

The connect time is the point: when a broker is failing because it can't
**accept new TCP connections fast enough** (listen backlog / `somaxconn`
saturation), the HTTP app still answers `200` — the real symptom is a rising
TCP *connect* time and eventual connect timeouts, which a plain status check
misses. This script treats a timeout as a failure and surfaces connect latency
so that mode is visible.

```bash
./health-watch.sh                              # localhost:32470 health endpoint, every 10s
./health-watch.sh <url> <interval> <timeout>   # customize
./health-watch.sh | tee -a health.log          # keep a log
SLOW=0.5 ./health-watch.sh                      # warn on connects slower than 0.5s
```

> Tip: a localhost HTTP check can stay green even while an external L4 health
> check fails — loopback bypasses the NIC/accept path. When chasing accept-queue
> issues, pair this with kernel counters (`nstat -az | grep -i ListenOverflows`,
> `ss -lnt`).
