"""Telegram chat bot for the presence alarm.

The live dashboard (live/live_view.py --telegram) uses this module to
  - send an alarm when the zone changes from empty to person,
  - warn when a sender that was connected stops sending,
  - answer commands in the chat:
        /status     is someone in the zone, which senders are connected
        /last       the last 5 entries
        /mute 30    no alarms for 30 minutes (/unmute to undo)
        /help       this list

Only the chat in TELEGRAM_CHAT_ID gets messages and is answered; anyone else
who writes to the bot is ignored.

Setup (once)
------------
1. In Telegram, open @BotFather, send /newbot and follow the steps. It gives a token.
2. Copy .env.example to .env in the project folder and put the token in it.
   Never paste the token in a chat or push .env to GitHub (.env is in .gitignore).
3. Send any message to your new bot, then run
       python3 live/chatbot.py --setup
   It prints your chat id; put it in .env as TELEGRAM_CHAT_ID.
4. Check it:
       python3 live/chatbot.py --test
   and run the dashboard with --telegram.

Uses only the Python standard library.
"""

import argparse
import datetime as dt
import json
import os
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = os.environ.get("TELEGRAM_API", "https://api.telegram.org")
ALARM_COOLDOWN_S = 30          # at most one entry alarm per 30 s


def load_env(path=ROOT / ".env"):
    """Read KEY=VALUE lines from .env into os.environ (values already set win)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class TelegramAPI:
    def __init__(self, token):
        self.base = f"{API}/bot{token}/"

    def call(self, method, http_timeout=10, **params):
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(self.base + method, data=data)
        with urllib.request.urlopen(req, timeout=http_timeout) as r:
            body = json.loads(r.read().decode())
        if not body.get("ok"):
            raise RuntimeError(body.get("description", "Telegram error"))
        return body["result"]

    def send(self, chat_id, text):
        return self.call("sendMessage", chat_id=chat_id, text=text)


class PresenceBot:
    """Sends alarms and answers commands in background threads, so the dashboard never waits."""

    def __init__(self, token, chat_id, zone="Zone"):
        self.api = TelegramAPI(token)
        self.chat_id = str(chat_id)
        self.zone = zone
        self.outbox = queue.Queue()
        self.state = {"status": "waiting", "prob": None, "senders": []}
        self.entries = deque(maxlen=50)
        self.muted_until = 0.0
        self.last_alarm = 0.0
        self.stop = threading.Event()
        self.offset = None
        self.sending = False
        threading.Thread(target=self._send_loop, daemon=True).start()
        threading.Thread(target=self._poll_loop, daemon=True).start()

    # ----- called by the dashboard -----
    def update_state(self, status, prob, senders):
        """senders: list of (name, connected, packets per second)."""
        previous = {n: ok for n, ok, _ in self.state["senders"]}
        self.state = {"status": status, "prob": prob, "senders": senders}
        for name, ok, _ in senders:
            if previous.get(name) and not ok:
                self.notify(f"⚠️ {self.zone}: sender {name} stopped sending")

    def entry(self, prob):
        now = time.time()
        self.entries.append((dt.datetime.now(), prob))
        if now < self.muted_until or now - self.last_alarm < ALARM_COOLDOWN_S:
            return
        self.last_alarm = now
        self.notify(f"\U0001f6a8 PERSON IN ZONE – {self.zone}\n"
                    f"{dt.datetime.now():%H:%M:%S}, confidence {prob:.0%}")

    def notify(self, text):
        self.outbox.put(text)

    def flush(self, timeout=8):
        """Wait (up to timeout s) until queued messages are sent, e.g. before the program exits."""
        end = time.time() + timeout
        while (not self.outbox.empty() or self.sending) and time.time() < end:
            time.sleep(0.1)

    def close(self):
        self.stop.set()

    # ----- background work -----
    def _send_loop(self):
        while not self.stop.is_set():
            try:
                text = self.outbox.get(timeout=1)
            except queue.Empty:
                continue
            self.sending = True
            for attempt in range(3):
                try:
                    self.api.send(self.chat_id, text)
                    break
                except (urllib.error.URLError, OSError, RuntimeError) as e:
                    if attempt == 2:
                        print(f"Telegram: message not sent ({e})")
                    time.sleep(2)
            self.sending = False

    def _poll_loop(self):
        # Skip messages sent while the dashboard was off.
        try:
            old = self.api.call("getUpdates", offset=-1)
            self.offset = old[-1]["update_id"] + 1 if old else None
        except (urllib.error.URLError, OSError, RuntimeError):
            pass
        while not self.stop.is_set():
            try:
                params = {"timeout": 20}
                if self.offset is not None:
                    params["offset"] = self.offset
                updates = self.api.call("getUpdates", http_timeout=30, **params)
            except (urllib.error.URLError, OSError, RuntimeError):
                time.sleep(5)
                continue
            for u in updates:
                self.offset = u["update_id"] + 1
                msg = u.get("message") or {}
                if str(msg.get("chat", {}).get("id")) != self.chat_id:
                    continue                      # not my chat: ignore
                reply = self.answer(msg.get("text", ""))
                if reply:
                    self.notify(reply)

    def answer(self, text):
        parts = text.strip().split()
        if not parts:
            return None
        cmd = parts[0].split("@")[0].lower()
        if cmd in ("/start", "/help"):
            return ("Presence alarm bot\n/status – is someone in the zone\n/last – last 5 entries\n"
                    "/mute 30 – no alarms for 30 min\n/unmute – alarms on again")
        if cmd == "/status":
            st = self.state
            if st["status"] == "person":
                head = f"\U0001f534 PERSON IN ZONE ({st['prob']:.0%})"
            elif st["status"] == "empty":
                head = f"\U0001f7e2 Zone empty ({1 - st['prob']:.0%})"
            else:
                head = "⏳ Waiting for data"
            lines = [f"{self.zone}: {head}"]
            for name, ok, rate in st["senders"]:
                lines.append(f"{name}: " + (f"connected, {rate:.0f} pkt/s" if ok else "missing"))
            if time.time() < self.muted_until:
                lines.append(f"Alarms muted until {dt.datetime.fromtimestamp(self.muted_until):%H:%M}")
            return "\n".join(lines)
        if cmd == "/last":
            if not self.entries:
                return "No entries since the dashboard started."
            return "Last entries:\n" + "\n".join(f"{t:%H:%M:%S}  ({p:.0%})" for t, p in list(self.entries)[-5:])
        if cmd == "/mute":
            minutes = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
            self.muted_until = time.time() + 60 * minutes
            return f"Alarms muted for {minutes} min."
        if cmd == "/unmute":
            self.muted_until = 0
            return "Alarms on."
        return "Unknown command. Send /help."


def from_env(zone="Zone"):
    """PresenceBot from .env / environment, or a SystemExit with what is missing."""
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        raise SystemExit("Telegram: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env "
                         "(see live/chatbot.py for the setup steps).")
    return PresenceBot(token, chat, zone)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--setup", action="store_true", help="print the chat ids that wrote to the bot")
    g.add_argument("--test", action="store_true", help="send a test message to TELEGRAM_CHAT_ID")
    args = ap.parse_args()
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise SystemExit("Put TELEGRAM_BOT_TOKEN in .env first (copy .env.example).")
    api = TelegramAPI(token)
    if args.setup:
        updates = api.call("getUpdates")
        chats = {(m["chat"]["id"], m["chat"].get("first_name") or m["chat"].get("title", ""))
                 for u in updates for m in [u.get("message") or {}] if m}
        if not chats:
            raise SystemExit("No messages yet: send any message to your bot in Telegram, then run this again.")
        for cid, name in chats:
            print(f"TELEGRAM_CHAT_ID={cid}    ({name})")
    else:
        chat = os.environ.get("TELEGRAM_CHAT_ID", "")
        if not chat:
            raise SystemExit("Put TELEGRAM_CHAT_ID in .env first (run --setup).")
        api.send(chat, "✅ Presence alarm bot is connected.")
        print("Test message sent.")


if __name__ == "__main__":
    main()
