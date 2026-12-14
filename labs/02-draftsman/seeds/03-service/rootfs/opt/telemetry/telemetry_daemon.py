"""Draftsman vessel telemetry HTTP daemon."""

from __future__ import annotations

import http.server
import json
import os
import socketserver

PORT = 8082


class TelemetryHandler(http.server.SimpleHTTPRequestHandler):
    """Serve lightweight JSON status, health, and metrics responses."""

    def _send_json(self, payload: dict[str, object]) -> None:
        body = json.dumps(payload, indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """Handle GET requests for root, health, and metrics endpoints."""
        if self.path == "/health":
            self._send_json({"status": "ok", "pid": os.getpid(), "user": os.environ.get("SVC_USER", "unknown")})
            return

        if self.path == "/metrics":
            self._send_json(
                {
                    "vessels_tracked": 3,
                    "redis_connected": True,
                    "config_file": "/etc/draftsman/telemetry.conf",
                }
            )
            return

        self._send_json(
            {
                "service": "draftsman-telemetry-daemon",
                "status": "healthy",
                "redis_cache": "127.0.0.1:6379",
                "sqlite_db": "/var/lib/draftsman/vessels.db",
                "healthcheck_binary": "/usr/local/bin/healthcheck (restricted to group: telemetry)",
            }
        )

    def log_message(self, format: str, *args: object) -> None:
        """Suppress default stderr request logging."""


def main() -> None:
    """Start the telemetry HTTP server."""
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", PORT), TelemetryHandler) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    main()
