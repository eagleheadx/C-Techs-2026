#!/usr/bin/env python3
"""Serve a local browser control for an active-high electromagnet relay."""
import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import signal
from threading import Lock


class SimulatedRelay:
    value = False

    def on(self):
        self.value = True

    def off(self):
        self.value = False

    def close(self):
        self.off()


class MagnetController:
    def __init__(self, relay, live):
        self.relay = relay
        self.live = live
        self.lock = Lock()
        self.stopping = False

    def state(self, enabled=None):
        with self.lock:
            if self.stopping:
                raise RuntimeError("The controller is shutting down.")
            if enabled is True:
                self.relay.on()
            elif enabled is False:
                self.relay.off()
            return {"enabled": bool(self.relay.value), "live": self.live}

    def close(self):
        with self.lock:
            self.stopping = True
            try:
                self.relay.off()
            finally:
                self.relay.close()


class LocalServer(ThreadingHTTPServer):
    def __init__(self, port, page):
        super().__init__(("127.0.0.1", port), ControlPage)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.authority}"
        self.page = page

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(3)
        return connection, address


class ControlPage(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, status, data):
        self.respond(status, json.dumps(data).encode(), "application/json")

    def is_local_host(self):
        if self.headers.get("Host") == self.server.authority:
            return True
        self.reply_json(HTTPStatus.FORBIDDEN, {"error": "Use the 127.0.0.1 address."})
        return False

    def do_GET(self):
        if not self.is_local_host():
            return
        if self.path == "/":
            self.respond(HTTPStatus.OK, self.server.page, "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self.send_state()
        else:
            self.reply_json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})

    def do_POST(self):
        if not self.is_local_host():
            return
        if self.path != "/api/state":
            self.reply_json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        if (self.headers.get("Origin") != self.server.origin
                or self.headers.get("X-Magnet-Control") != "1"):
            self.reply_json(HTTPStatus.FORBIDDEN, {"error": "Command rejected."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 64:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict) or set(data) != {"enabled"}:
                raise ValueError
            if type(data["enabled"]) is not bool:
                raise ValueError
        except (ValueError, TimeoutError):
            self.reply_json(HTTPStatus.BAD_REQUEST, {"error": "Expected an on/off command."})
            return
        self.send_state(data["enabled"])

    def send_state(self, enabled=None):
        try:
            state = self.server.controller.state(enabled)
        except Exception as exc:
            self.log_error("Relay state or command failed: %s", exc)
            self.reply_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Relay state unavailable."})
            return
        self.reply_json(HTTPStatus.OK, state)

    def log_request(self, code="-", size="-"):
        if self.command != "GET" or self.path != "/api/state" or code != HTTPStatus.OK:
            super().log_request(code, size)


def handle_shutdown(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Drive the physical relay. Default is simulation.")
    parser.add_argument("--gpio", type=int, default=22, help="BCM GPIO number (default 22).")
    parser.add_argument("--port", type=int, default=8765, help="Loopback HTTP port (default 8765).")
    args = parser.parse_args()
    page = Path(__file__).with_name("index.html").read_bytes()
    signal.signal(signal.SIGTERM, handle_shutdown)

    try:
        with LocalServer(args.port, page) as server:
            if args.live:
                from gpiozero import DigitalOutputDevice
                relay = DigitalOutputDevice(args.gpio, active_high=True, initial_value=False)
            else:
                relay = SimulatedRelay()
            controller = MagnetController(relay, args.live)
            server.controller = controller
            mode = f"LIVE GPIO {args.gpio}" if args.live else "SIMULATION"
            try:
                print(f"{mode} | {server.origin} | Ctrl+C to stop", flush=True)
                server.serve_forever()
            finally:
                controller.close()
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        parser.exit(1, f"Cannot run magnet control: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
