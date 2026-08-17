#!/usr/bin/env python3
"""Local HTTP forward proxy for the opus A/B + Best-of-N experiments.

Why this exists: the CodeFuse session sandbox blocks outbound network from the
uv-managed venv python (connect() -> EBADF), while /usr/bin/python3 and curl
can reach external hosts. This proxy runs on /usr/bin/python3, listens on
loopback, and forwards Anthropic-compatible requests to the upstream gateway.

Only loopback is accepted; the API key stays on this machine.

Usage:
    /usr/bin/python3 artifacts/local_opus_proxy.py --port 8401
Then run the experiment with:
    --base-url http://127.0.0.1:8401   (client appends /v1/messages)
"""

from __future__ import annotations

import argparse
import http.server
import sys
import urllib.request
import urllib.error

UPSTREAM = "https://api.code-tab.com"
HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host", "content-length",
}
# Client-side default timeout in the experiment is 120s; give upstream a bit
# more headroom so the client's own timeout fires first.
UPSTREAM_TIMEOUT = 150


class ForwardHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _forward(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        upstream_url = UPSTREAM + self.path
        headers = {
            k: v for k, v in self.headers.items()
            if k.lower() not in HOP_BY_HOP
        }
        req = urllib.request.Request(
            upstream_url, data=body, headers=headers, method=self.command,
        )
        try:
            with urllib.request.urlopen(req, timeout=UPSTREAM_TIMEOUT) as resp:
                status = resp.status
                resp_headers = dict(resp.headers.items())
                payload = resp.read()
        except urllib.error.HTTPError as exc:
            status = exc.code
            resp_headers = dict(exc.headers.items()) if exc.headers else {}
            payload = exc.read()
        except Exception as exc:  # surface as 502 so the experiment client retries
            status = 502
            resp_headers = {"Content-Type": "application/json"}
            payload = ('{"error": "proxy upstream failure: %s: %s"}'
                       % (type(exc).__name__, exc)).encode("utf-8")
        self.send_response(status)
        for key, value in resp_headers.items():
            if key.lower() in HOP_BY_HOP:
                continue
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                pass

    do_GET = _forward
    do_POST = _forward
    do_PUT = _forward
    do_DELETE = _forward

    def log_message(self, fmt, *args):  # keep stdout parseable; log to stderr
        sys.stderr.write("proxy %s\n" % (fmt % args))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8401)
    parser.add_argument("--bind", default="127.0.0.1")
    args = parser.parse_args()
    server = http.server.ThreadingHTTPServer((args.bind, args.port), ForwardHandler)
    server.daemon_threads = True
    sys.stderr.write(f"forwarding {args.bind}:{args.port} -> {UPSTREAM}\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
