#!/usr/bin/env python3
"""Combined: Telegram earning bot (polling) + Mini App IP verification server.
Set env var BOT_TOKEN on the host. PORT is provided by the host."""
import os, threading

# --- patch bot/server to read token from env ---
for mod in ("bot", "server"):
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), mod + ".py")).read()
    src = src.replace('TOKEN = open(os.path.join(BASE, ".token")).read().strip()',
                      'TOKEN = os.environ["BOT_TOKEN"].strip()')
    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), mod + ".py"), "w").write(src)

import bot
import server
from http.server import HTTPServer

def run_server():
    port = int(os.environ.get("PORT", "8080"))
    print(f"miniapp server on {port}", flush=True)
    HTTPServer(("0.0.0.0", port), server.Handler).serve_forever()

if __name__ == "__main__":
    threading.Thread(target=run_server, daemon=True).start()
    bot.main()
