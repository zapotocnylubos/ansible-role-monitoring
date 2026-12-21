# A stand-in for an HTTP receiver (the center's ingest port, a webhook): records each request's path and
# Authorization header and the time it came, and accepts it. Usage: stub.py PORT OUTPUT [BIND_ADDRESS]
import http.server, json, sys, time
out = sys.argv[2]
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        with open(out, "a") as f:
            f.write(json.dumps({"path": self.path, "auth": self.headers.get("Authorization", ""), "bytes": len(body), "time": time.time()}) + "\n")
        self.send_response(204); self.end_headers()
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer((sys.argv[3] if len(sys.argv) > 3 else "127.0.0.1", int(sys.argv[1])), H).serve_forever()
