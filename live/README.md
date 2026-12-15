# Live view

`live_view.py` shows, while the receiver is plugged in:

- **PERSON IN ZONE (94%)** or **ZONE EMPTY**: the trained Random Forest, alarm only when 2 of the last 3 windows agree
- how much the signal moves per sender over the last 30 s
- the current signal shape across subcarriers per sender
- packets per second per sender

Every change from empty to person is written to `data/detections_<date>.csv`.

```bash
source .venv/bin/activate

# 1. train and save the model (once, and again after new recordings)
python3 analysis/train.py --data "data/raw/2026-11-*.csv" --save-model analysis/models/presence_rf.joblib

# 2. live, with the receiver plugged in (close idf.py monitor and the logger first)
python3 live/live_view.py --port /dev/cu.usbmodem1101

# or replay recordings, e.g. for a demo without the boards
python3 live/live_view.py --replay data/raw/2026-11-09_empty_03.csv data/raw/2026-11-09_person_02.csv
```

Without a saved model it shows the signal graphs only. The model has to be trained with the
same senders that are running: a model trained with one sender waits for that sender.
It uses the same line reader as the logger and the same features as training
(`analysis/csi_pipeline.py`), so live detection and training never drift apart.

## Telegram alarm bot

`--telegram` sends an alarm to Telegram when someone enters the zone and lets you ask the bot:
`/status` (is someone in the zone, which senders are connected), `/last` (last 5 entries),
`/mute 30` / `/unmute`, `/help`. It also warns when a connected sender stops sending.
Only your own chat is answered.

Setup once:

1. In Telegram, open **@BotFather**, send `/newbot`, follow the steps and copy the token.
2. `cp .env.example .env` and put the token after `TELEGRAM_BOT_TOKEN=`.
   Never paste the token anywhere else; `.env` is in `.gitignore`.
3. Send any message to your new bot, then run `python3 live/chatbot.py --setup`
   and put the printed `TELEGRAM_CHAT_ID=...` line in `.env`.
4. `python3 live/chatbot.py --test` should send you "Presence alarm bot is connected".

Run:

```bash
python3 live/live_view.py --port /dev/cu.usbmodem1101 --telegram --zone "Lab 2.04"
```
