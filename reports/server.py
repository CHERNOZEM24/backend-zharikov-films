import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
import redis

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
EVENTS_CHANNEL = "movies_events"


def listen_events():
    while True:
        try:
            client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
            print(f"Listening to broker queue: {EVENTS_CHANNEL}", flush=True)
            while True:
                item = client.blpop(EVENTS_CHANNEL, timeout=5)
                if item:
                    _, data = item
                    print(f"Received event: {data}", flush=True)
        except Exception as exc:
            print(f"Broker listener error: {exc}, retrying...", flush=True)
            time.sleep(2)



class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        data = json.loads(self.rfile.read(length) or b"{}")
        scores = data.get("scores", [])
        result = {
            "count": len(scores),
            "average": round(sum(scores) / len(scores), 2) if scores else None,
            "distribution": {str(s): scores.count(s) for s in sorted(set(scores))},
        }
        body = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print(self.command, self.path, args[1], flush=True)


if __name__ == "__main__":
    threading.Thread(target=listen_events, daemon=True).start()
    HTTPServer(("0.0.0.0", 8001), Handler).serve_forever()
