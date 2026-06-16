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
