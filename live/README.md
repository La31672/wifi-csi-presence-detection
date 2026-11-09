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
