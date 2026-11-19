"""Private deterministic HTTP fixture for CLI recovery, NOT an OpenCode proof."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading


class ProtocolHost:
    def __init__(self, output):
        self.statuses, self.events, self.confirm = {}, [], True
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                owner.events.append({"method": "GET", "path": self.path,
                                     "statuses": dict(owner.statuses)})
                self.respond(owner.statuses)

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                actor = self.path.split("/")[2]
                owner.events.append({"method": "POST", "path": self.path, "confirmed": owner.confirm})
                if owner.confirm:
                    owner.statuses[actor] = {"type": "idle"}
                self.respond(owner.confirm)

            def respond(self, value):
                body = json.dumps(value).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        class Server(ThreadingHTTPServer):
            def server_bind(self):
                self.socket.bind(self.server_address)
                self.server_address = self.socket.getsockname()
                self.server_name, self.server_port = self.server_address

        self.server = Server(("127.0.0.1", 0), Handler)
        self.output = output
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        (self.output / "protocol-host.json").write_text(json.dumps({
            "source": "HTTP fixture, not OC", "url": self.url, "events": self.events}, indent=2) + "\n")
