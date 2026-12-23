#!/usr/bin/env python3
import json, os, time, urllib.request, urllib.parse

BASE = os.path.dirname(os.path.abspath(__file__))
TOKEN = open(os.path.join(BASE, ".token")).read().strip()
API = f"https://api.telegram.org/bot{TOKEN}/"
DB_PATH = os.path.join(BASE, "db.json")

REWARD = 0.01          # $ per task
WITHDRAW_MIN = 0.10    # $
CHANNEL = "@monirnexus"
CHANNEL_URL = "https://t.me/monirnexus"
GROUP_URL = "https://t.me/monirnexus01"
X_URL = "https://x.com/monirnexus"
PROMO_URL = "https://t.me/monirxy"
MINIAPP_URL = os.environ.get("MINIAPP_URL", "")

TASKS = [
    {"id": "join_channel", "title": "📢 Join Telegram Channel", "url": CHANNEL_URL, "verify_chat": CHANNEL},
    {"id": "join_group", "title": "👥 Join Telegram Group", "url": GROUP_URL, "verify_chat": "@monirnexus01"},
    {"id": "follow_x", "title": "🐦 Follow on X (Twitter)", "url": X_URL, "verify_chat": None},
]

def load_db():
    if os.path.exists(DB_PATH):
        return json.load(open(DB_PATH))
    return {"users": {}, "withdrawals": []}

def save_db(db):
    json.dump(db, open(DB_PATH, "w"), ensure_ascii=False, indent=1)

def api(method, **params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(API + method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=35) as r:
            return json.load(r)
    except Exception as e:
        print("api error", method, e, flush=True)
        return {"ok": False}

def send(chat_id, text, keyboard=None):
    params = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if keyboard:
        params["reply_markup"] = json.dumps({"inline_keyboard": keyboard})
    return api("sendMessage", **params)

def main_keyboard(verified=True):
    kb = []
    if MINIAPP_URL and not verified:
        kb.append([{"text": "🔐 Verify (1 account per IP)", "web_app": {"url": MINIAPP_URL}}])
    kb += [
        [{"text": "📋 Tasks", "callback_data": "tasks"}],
        [{"text": "💰 Balance", "callback_data": "balance"},
         {"text": "💸 Withdraw", "callback_data": "withdraw"}],
        [{"text": "📣 Promotion / Advertise", "url": PROMO_URL}],
    ]
    return kb

def user_rec(db, uid, name=""):
    u = db["users"].setdefault(str(uid), {"name": name, "balance": 0.0, "done": []})
    if name:
        u["name"] = name
    return u

def is_member(chat, uid):
    r = api("getChatMember", chat_id=chat, user_id=uid)
    if not r.get("ok"):
        return None  # cannot verify
    status = r["result"].get("status")
    return status in ("member", "administrator", "creator", "restricted")

def show_tasks(chat_id, db, uid):
    u = user_rec(db, uid)
    if MINIAPP_URL and not u.get("verified"):
        send(chat_id, "🔐 First press <b>Verify</b> in the menu. One account per IP only.",
             main_keyboard(verified=False))
        return
    lines = [f"📋 <b>Available Tasks</b> (each pays ${REWARD:.2f})\n"]
    kb = []
    for t in TASKS:
        done = t["id"] in u["done"]
        lines.append(f"{'✅' if done else '⬜'} {t['title']} — ${REWARD:.2f}")
        if not done:
            kb.append([{"text": t["title"], "url": t["url"]},
                       {"text": "✔️ Done", "callback_data": "claim:" + t["id"]}])
    kb.append([{"text": "🏠 Menu", "callback_data": "menu"}])
    send(chat_id, "\n".join(lines) + "\n\nComplete a task, then press ✔️ Done to claim.", kb)

def handle_callback(cb, db):
    uid = cb["from"]["id"]
    chat_id = cb["message"]["chat"]["id"]
    data = cb.get("data", "")
    u = user_rec(db, uid, cb["from"].get("first_name", ""))
    api("answerCallbackQuery", callback_query_id=cb["id"])

    if data == "menu":
        send(chat_id, f"🏠 <b>Main Menu</b>\nBalance: ${u['balance']:.2f}", main_keyboard())
    elif data == "tasks":
        show_tasks(chat_id, db, uid)
    elif data == "balance":
        send(chat_id, f"💰 Your balance: <b>${u['balance']:.2f}</b>\n"
                      f"Tasks completed: {len(u['done'])}/{len(TASKS)}\n"
                      f"Minimum withdraw: ${WITHDRAW_MIN:.2f}", main_keyboard())
    elif data == "withdraw":
        if u["balance"] < WITHDRAW_MIN:
            send(chat_id, f"❌ Minimum withdraw is ${WITHDRAW_MIN:.2f}.\n"
                          f"Your balance: ${u['balance']:.2f}. Complete more tasks!",
                 main_keyboard())
        else:
            u["awaiting_address"] = True
            save_db(db)
            send(chat_id, f"💸 Withdraw <b>${u['balance']:.2f}</b> in <b>USDT (BSC / BEP20)</b> only.\n\n"
                          f"Send your BSC wallet address (starts with 0x):")
    elif data.startswith("claim:"):
        tid = data.split(":", 1)[1]
        task = next((t for t in TASKS if t["id"] == tid), None)
        if not task:
            return
        if tid in u["done"]:
            send(chat_id, "⚠️ You already claimed this task.", main_keyboard())
            return
        if task["verify_chat"]:
            member = is_member(task["verify_chat"], uid)
            if member is False:
                send(chat_id, f"❌ You have not joined yet.\nJoin here first: {task['url']}\n"
                              f"Then press ✔️ Done again.", main_keyboard())
                return
            # member True, or None (cannot verify -> trust, note in log)
            if member is None:
                print(f"unverified claim {tid} by {uid}", flush=True)
        u["done"].append(tid)
        u["balance"] = round(u["balance"] + REWARD, 4)
        save_db(db)
        send(chat_id, f"🎉 Task completed! +${REWARD:.2f}\n"
                      f"💰 New balance: <b>${u['balance']:.2f}</b>", main_keyboard())

def handle_message(msg, db):
    uid = msg["from"]["id"]
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    u = user_rec(db, uid, msg["from"].get("first_name", ""))
    save_db(db)
    if u.get("awaiting_address") and not text.startswith("/"):
        addr = text.strip()
        if len(addr) == 42 and addr.startswith("0x") and all(c in "0123456789abcdefABCDEF" for c in addr[2:]):
            amount = round(u["balance"], 2)
            db["withdrawals"].append({"user_id": uid, "name": u["name"],
                                      "amount": amount, "network": "USDT BSC (BEP20)",
                                      "address": addr, "time": int(time.time()),
                                      "status": "pending"})
            u["balance"] = 0.0
            u["awaiting_address"] = False
            save_db(db)
            send(chat_id, f"✅ Withdraw request received!\n"
                          f"Amount: <b>${amount:.2f} USDT (BSC)</b>\n"
                          f"Address: <code>{addr}</code>\n\n"
                          f"Payment will be sent soon. For support: @monirxy",
                 main_keyboard())
        else:
            send(chat_id, "❌ Invalid BSC address. It must start with 0x and be 42 characters.\n"
                          "Please send your USDT (BSC / BEP20) wallet address again:")
        return
    if text.startswith("/start"):
        send(chat_id,
             f"👋 Welcome, {u['name']}!\n\n"
             f"💵 Earn <b>${REWARD:.2f}</b> for every small task:\n"
             f"• Join our Telegram channel\n• Join our Telegram group\n• Follow us on X\n\n"
             f"💸 Minimum withdraw: <b>${WITHDRAW_MIN:.2f}</b> (USDT, BSC network only)\n"
             f"📣 For promotion, message @monirxy",
             main_keyboard())
    elif text.startswith("/tasks"):
        show_tasks(chat_id, db, uid)
    elif text.startswith("/balance"):
        send(chat_id, f"💰 Your balance: <b>${u['balance']:.2f}</b>", main_keyboard())
    else:
        send(chat_id, "Use the menu below 👇", main_keyboard())

def main():
    db = load_db()
    offset = 0
    print("bot started", flush=True)
    while True:
        r = api("getUpdates", offset=offset, timeout=30)
        if not r.get("ok"):
            time.sleep(3)
            continue
        for upd in r["result"]:
            offset = upd["update_id"] + 1
            try:
                if "callback_query" in upd:
                    handle_callback(upd["callback_query"], db)
                elif "message" in upd and upd["message"]["chat"]["type"] == "private":
                    handle_message(upd["message"], db)
            except Exception as e:
                print("handler error", e, flush=True)

if __name__ == "__main__":
    main()
