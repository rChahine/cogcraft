import socket
import threading
from pathlib import Path

import uvicorn
import webview

from cogcraft.app import create_app


def main():
    with socket.socket() as s:  # ask the OS for a free port
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = create_app(Path.home() / ".cogcraft")
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    webview.create_window("Cogcraft", f"http://127.0.0.1:{port}", width=1280, height=800)
    webview.start()


if __name__ == "__main__":
    main()
