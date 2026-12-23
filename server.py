#!/usr/bin/env python3
"""Mini App server: one Telegram account per IP."""
import hashlib, hmac, json, os, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
TOKEN = open(os.path.join(BASE, ".token")).read().strip()
DB_PATH = os.path.join(BASE, "db.json")

PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>body{font-family:sans-serif;text-align:center;padding:40px 20px;background:#0f172a;color:#fff}
h2{font-size:22px}p{color:#cbd5e1}</style></head><body>
<h2 id="t">🔐 Verifying...</h2><p id="m">Please wait</p>
<script>
const tg = window.Telegram.WebApp; tg.ready();
fetch('/verify', {method:'POST', headers:{'Content-Type':'application/json'},
  body: JSON.stringify({initData: tg.initData})})
 .then(r => r.json()).then(d => {
   document.getElementById('t').textContent = d.ok ? '✅ Verified!' : '❌ Blocked';
   document.getElementById('m').textContent = d.message;
   if (d.ok) setTimeout(() => tg.close(), 1500);
 }).catch(() => { document.getElementById('m').textContent = 'Network error, try again.'; });
</script></body></html>"""

def load_db():
    return json.load(open(DB_PATH)) if os.path.exists(DB_PATH) else {"users": {}, "withdrawals": []}

def save_db(db):
    json.dump(db, open(DB_PATH, "w"), ensure_ascii=False, indent=1)

def validate(init_data):
    pairs = dict(urllib.parse.parse_qsl(init_data))
    got_hash = pairs.pop("hash", "")
    check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, got_hash):
        return None
    return json.loads(pairs["user"])

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def client_ip(self):
        fwd = self.headers.get("X-Forwarded-For", "")
        return fwd.split(",")[0].strip() if fwd else self.client_address[0]

    def reply(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(200, PAGE, "text/html; charset=utf-8")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length))
            user = validate(payload.get("initData", ""))
        except Exception:
            user = None
        if not user:
            return self.reply(200, {"ok": False, "message": "Verification failed. Open from the bot."})
        uid = str(user["id"])
        ip = self.client_ip()
        db = load_db()
        ip_map = db.setdefault("ip_map", {})
        owner = ip_map.get(ip)
        if owner and owner != uid:
            return self.reply(200, {"ok": False,
                "message": "Another account is already registered from this IP. Only one account per IP is allowed."})
        ip_map[ip] = uid
        rec = db["users"].setdefault(uid, {"name": user.get("first_name", ""), "balance": 0.0, "done": []})
        rec["verified"] = True
        rec["ip"] = ip
        save_db(db)
        self.reply(200, {"ok": True, "message": "Your account is verified. Go back to the bot and complete tasks!"})

if __name__ == "__main__":
    print("miniapp server on 8080", flush=True)
    HTTPServer(("127.0.0.1", 8080), Handler).serve_forever()
