"""MQTT broker liveness pinger.

Every N seconds: open a fresh MQTT connection, attempt to authenticate
(with credentials that are expected to fail), then disconnect.

The point is *liveness*, not authentication: if the broker answers our
CONNECT with a CONNACK — even one that rejects our credentials — the broker
is UP. We only consider it DOWN when the TCP/MQTT handshake never completes
(connection refused, unreachable host, no CONNACK before the timeout).
"""

import argparse
import os
import socket
import ssl
import sys
import threading
import time
from datetime import datetime

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion


def log(msg: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"{ts}  {msg}", flush=True)


def ping_once(cfg: argparse.Namespace) -> tuple[str, str, float]:
    """Run one connect -> authenticate -> disconnect cycle.

    Returns (status, detail, elapsed_ms) where status is "UP" or "DOWN" and
    elapsed_ms is how long the broker took to answer (or to fail/time out).
    """
    client = mqtt.Client(
        CallbackAPIVersion.VERSION2,
        client_id=cfg.client_id,
        clean_session=True,
    )
    client.username_pw_set(cfg.username, cfg.password)
    if cfg.tls:
        if cfg.insecure:
            # Liveness only: don't verify the cert/hostname. Useful behind a
            # load balancer whose cert doesn't match the LB's own hostname.
            client.tls_set(cert_reqs=ssl.CERT_NONE)
            client.tls_insecure_set(True)
        else:
            client.tls_set()

    result: dict[str, object] = {}
    got_connack = threading.Event()

    def on_connect(_client, _userdata, _flags, reason_code, _properties):
        result["reason_code"] = reason_code
        got_connack.set()

    client.on_connect = on_connect

    # Bound the TCP connect with a timeout so an unreachable host can't hang.
    socket.setdefaulttimeout(cfg.timeout)
    start = time.monotonic()
    try:
        client.connect(cfg.host, cfg.port, keepalive=cfg.keepalive)
    except (OSError, socket.timeout) as exc:
        elapsed_ms = (time.monotonic() - start) * 1000
        return "DOWN", f"TCP/connect failed: {exc}", elapsed_ms
    finally:
        socket.setdefaulttimeout(None)

    # Socket is open; pump the network loop until we get a CONNACK (or time out).
    client.loop_start()
    try:
        answered = got_connack.wait(cfg.timeout)
        elapsed_ms = (time.monotonic() - start) * 1000
    finally:
        try:
            client.disconnect()
        except OSError:
            pass
        client.loop_stop()

    if not answered:
        return "DOWN", f"no CONNACK within {cfg.timeout}s", elapsed_ms

    rc = result["reason_code"]
    if getattr(rc, "is_failure", False):
        # Broker rejected us (e.g. bad credentials) -> it is alive and well.
        return "UP", f"broker responded, auth rejected ({rc})", elapsed_ms
    return "UP", f"broker responded, connection accepted ({rc})", elapsed_ms


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Ping an MQTT broker by connecting, attempting auth, and disconnecting."
    )
    p.add_argument("--host", default=os.environ.get("MQTT_HOST", "localhost"),
                   help="broker host (env MQTT_HOST, default: localhost)")
    p.add_argument("--port", type=int, default=int(os.environ.get("MQTT_PORT", "1883")),
                   help="broker port (env MQTT_PORT, default: 1883)")
    p.add_argument("--username", default=os.environ.get("MQTT_USERNAME", "healthcheck"),
                   help="username to send (env MQTT_USERNAME, default: healthcheck)")
    p.add_argument("--password", default=os.environ.get("MQTT_PASSWORD", "healthcheck"),
                   help="password to send (env MQTT_PASSWORD, default: healthcheck)")
    p.add_argument("--client-id", default=os.environ.get("MQTT_CLIENT_ID", "mqtt-ping"),
                   help="MQTT client id (env MQTT_CLIENT_ID, default: mqtt-ping)")
    p.add_argument("--interval", type=float, default=float(os.environ.get("MQTT_INTERVAL", "5")),
                   help="seconds between pings (env MQTT_INTERVAL, default: 5)")
    p.add_argument("--timeout", type=float, default=float(os.environ.get("MQTT_TIMEOUT", "5")),
                   help="per-attempt timeout in seconds (env MQTT_TIMEOUT, default: 5)")
    p.add_argument("--keepalive", type=int, default=int(os.environ.get("MQTT_KEEPALIVE", "10")),
                   help="MQTT keepalive seconds (default: 10)")
    p.add_argument("--tls", action="store_true",
                   help="use TLS (you probably also want --port 8883)")
    p.add_argument("--insecure", action="store_true",
                   help="with --tls, skip cert/hostname verification (liveness only)")
    p.add_argument("--once", action="store_true",
                   help="ping a single time and exit (exit 0 if UP, 1 if DOWN)")
    return p


def main() -> int:
    cfg = build_parser().parse_args()

    target = f"{cfg.host}:{cfg.port}"
    if cfg.once:
        status, detail, elapsed_ms = ping_once(cfg)
        log(f"[{status}] {target} — {detail} ({elapsed_ms:.0f} ms)")
        return 0 if status == "UP" else 1

    log(f"Pinging MQTT broker at {target} every {cfg.interval}s (Ctrl-C to stop)")
    try:
        while True:
            status, detail, elapsed_ms = ping_once(cfg)
            log(f"[{status}] {target} — {detail} ({elapsed_ms:.0f} ms)")
            time.sleep(cfg.interval)
    except KeyboardInterrupt:
        log("stopped")
        return 0


if __name__ == "__main__":
    sys.exit(main())
