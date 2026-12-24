"""Serve The Chess Ledger dashboard locally."""

import errno
import socket
import sys
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from common import PROJECT_ROOT


def _open_browser(url):
    try:
        if webbrowser.open(url):
            return
    except Exception as error:
        print(f"Browser launch failed: {error}", file=sys.stderr)
    print(f"Open the dashboard manually at {url}", file=sys.stderr)


def start_server():
    """Serve the dashboard until Ctrl+C and return False on a server error."""
    host = "127.0.0.1"
    port = 8000
    url = f"http://{host}:{port}/"
    website_directory = PROJECT_ROOT / "website"
    handler = partial(SimpleHTTPRequestHandler, directory=str(website_directory))

    try:
        if not website_directory.is_dir():
            print(f"Dashboard directory not found: {website_directory}", file=sys.stderr)
            return False

        with ThreadingHTTPServer((host, port), handler, bind_and_activate=False) as server:
            # Windows needs an exclusive bind to reject an existing listener reliably.
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                server.allow_reuse_address = False
                server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            server.server_bind()
            server.server_activate()

            print(f"Dashboard URL: {url}", flush=True)
            print("Press Ctrl+C to stop the server.", flush=True)
            try:
                Thread(target=_open_browser, args=(url,), daemon=True).start()
            except RuntimeError as error:
                print(f"Browser launch failed: {error}. Open {url} manually.", file=sys.stderr)
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard server stopped.")
    except OSError as error:
        windows_address_in_use = getattr(errno, "WSAEADDRINUSE", errno.EADDRINUSE)
        if error.errno in (errno.EADDRINUSE, windows_address_in_use):
            print(f"Dashboard server could not start. Port {port} is already in use.", file=sys.stderr)
        else:
            print(f"Dashboard server error at {url}: {error}", file=sys.stderr)
        return False

    return True


if __name__ == "__main__":
    sys.exit(0 if start_server() else 1)
