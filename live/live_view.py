"""Live view: the WiFi signal per sender and the presence decision of the trained model.

Plug in the receiver and run:
    python live/live_view.py --port /dev/cu.usbmodem1101

A window shows
  - top:    PERSON IN ZONE (94%) / ZONE EMPTY, from the trained Random Forest
  - below it: one box per sender, CONNECTED with packets/s or MISSING (no packet for 3 s)
  - middle: how much the signal moves, per sender, over the last 30 s
  - bottom: the current signal shape across subcarriers, per sender
Every time the zone goes from empty to person, the laptop plays an alarm sound
(turn off with --no-sound) and a line is added to data/detections_<date>.csv.

Without a trained model (analysis/models/presence_rf.joblib) it shows only the
signal graphs. Create the model with:
    python analysis/train.py --data "data/raw/*.csv" --save-model analysis/models/presence_rf.joblib

Replay recordings instead of a live board (for testing or a demo without hardware):
    python live/live_view.py --replay data/raw/2026-11-09_empty_02.csv data/raw/2026-11-09_person_02.csv
"""

import argparse
import csv
import datetime as dt
import platform
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "analysis"))
sys.path.insert(0, str(ROOT / "logger"))
import csi_pipeline as cp           # noqa: E402  same features as training
from csi_logger import parse_line   # noqa: E402  same line reader as the logger

HISTORY_S = 30.0          # seconds shown in the movement graph
BUFFER_S = 6.0            # seconds of packets kept per sender
MISSING_S = 3.0           # a sender with no packet for this long is shown as MISSING
SENDERS = ["1a:00:00:00:00:01", "1a:00:00:00:00:02", "1a:00:00:00:00:03"]   # my 3 senders


def play_alarm():
    """Short alarm sound without blocking the window (macOS sound, else the terminal bell)."""
    sound = "/System/Library/Sounds/Sosumi.aiff"
    if platform.system() == "Darwin" and Path(sound).exists():
        subprocess.Popen(["afplay", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        print("\a", end="", flush=True)


class LiveDetector:
    """Keeps the last few seconds per sender and turns them into features and a decision."""

    def __init__(self, model_bundle=None, window=1.5, smooth_k=2, smooth_n=3):
        self.bundle = model_bundle
        self.window = model_bundle["window"] if model_bundle else window
        self.lock = threading.Lock()
        self.buf = {}                    # link -> deque of (t, amp, rssi)
        self.arrivals = {}               # link -> deque of arrival times (packet rate)
        self.history = {}                # link -> deque of (t, movement level)
        self.decisions = deque(maxlen=smooth_n)
        self.smooth_k = smooth_k
        self.state = {"status": "waiting", "prob": None, "missing": [], "now": 0.0}

    def add_packet(self, link, t, amp, rssi):
        with self.lock:
            b = self.buf.setdefault(link, deque())
            if b and len(b[-1][1]) != len(amp):     # CSI length changed: start over
                b.clear()
            b.append((t, amp, rssi))
            while b and b[0][0] < t - BUFFER_S:
                b.popleft()
            arr = self.arrivals.setdefault(link, deque())
            arr.append(t)
            while arr and arr[0] < t - 5:
                arr.popleft()

    def packet_rate(self, link):
        arr = self.arrivals.get(link, ())
        return (len(arr) - 1) / (arr[-1] - arr[0]) if len(arr) > 2 and arr[-1] > arr[0] else 0.0

    def sender_status(self, expected):
        """-> list of (link, connected, packets per second) for the expected and any other senders."""
        with self.lock:
            last = {li: arr[-1] for li, arr in self.arrivals.items() if arr}
        now = max(last.values(), default=None)
        links = list(expected) + sorted(li for li in last if li not in expected)
        return [(li, now is not None and li in last and last[li] >= now - MISSING_S, self.packet_rate(li))
                for li in links]

    def evaluate(self):
        """Compute features on the latest window of every sender and update the decision."""
        with self.lock:
            if not self.buf:
                return self.state
            now = max(b[-1][0] for b in self.buf.values() if b)
            feats, shapes = {}, {}
            for link, b in self.buf.items():
                rows = [r for r in b if r[0] > now - self.window]
                if len(rows) < 5:
                    continue
                amp = np.vstack([r[1] for r in b])
                keep = cp.active_subcarriers(amp)
                a = cp.normalise(np.vstack([r[1] for r in rows]), keep)
                rssi = np.array([r[2] for r in rows], dtype=float)
                fs = (len(rows) - 1) / max(rows[-1][0] - rows[0][0], 1e-6)
                feats[link] = dict(zip(cp.FEATURE_NAMES, cp.window_features(a, rssi, fs)))
                shapes[link] = a.mean(axis=0)
                h = self.history.setdefault(link, deque())
                h.append((now, feats[link]["motion_ratio"]))
                while h and h[0][0] < now - HISTORY_S:
                    h.popleft()

        state = {"now": now, "feats": feats, "shapes": shapes, "prob": None, "missing": []}
        if self.bundle is None:
            state["status"] = "no model"
        else:
            links = self.bundle["links"]
            missing = [li for li in links if li not in feats]
            cols = self.bundle["feature_cols"]
            per_sender = len(links) == 1 and missing and feats
            state["missing"] = [] if per_sender else missing
            if missing and not per_sender:
                state["status"] = "waiting"
            else:
                if per_sender:
                    # Model trained on one link (old recordings), live data has other senders:
                    # apply it to every sender and average the probabilities.
                    x = pd.DataFrame([[f[c.split("__")[1]] for c in cols] for f in feats.values()], columns=cols)
                    prob = float(self.bundle["model"].predict_proba(x)[:, 1].mean())
                else:
                    x = pd.DataFrame([[feats[c.split("__")[0]][c.split("__")[1]] for c in cols]], columns=cols)
                    prob = float(self.bundle["model"].predict_proba(x)[0][1])
                self.decisions.append(int(prob >= 0.5))
                person = sum(self.decisions) >= self.smooth_k
                state.update(status="person" if person else "empty", prob=prob)
        self.state = state
        return state


# ------------------------------------------------------------------ packet sources

def serial_source(port_name, baud, det, stop):
    try:
        import serial
    except ImportError:
        sys.exit("pyserial is missing: pip install -r requirements.txt")
    port = serial.Serial()
    port.port, port.baudrate, port.timeout = port_name, baud, 1
    port.dtr, port.rts = False, False      # do not reset the ESP32-S3 (see logger)
    port.open()
    with port:
        port.reset_input_buffer()
        while not stop.is_set():
            line = port.readline().decode("utf-8", errors="replace")
            row = parse_line(line) if "CSI_DATA," in line else None
            if row:
                amp = cp.raw_to_amplitude([int(v) for v in row["csi"].split()], row["first_word"] == "1")
                det.add_packet(row["sender_mac"], time.time(), amp, float(row["rssi"]))


def replay_source(files, speed, det, stop, done):
    """Play logger CSV files one after another, in real time (or faster)."""
    offset, t_wall0 = 0.0, time.time()
    for f in files:
        sess = cp.load_logger_csv(f)
        print(f"Replaying {Path(f).name} ({sess.t[-1]:.0f} s)")
        for link, t, amp, rssi in zip(sess.link, sess.t, sess.amp, sess.rssi):
            if stop.is_set():
                return
            t_rec = offset + t
            wait = t_wall0 + t_rec / speed - time.time()
            if wait > 0:
                time.sleep(wait)
            det.add_packet(link, t_rec, amp, rssi)
        offset += sess.t[-1] + 0.5
    done.set()


# ------------------------------------------------------------------ window

def run_gui(det, args, stop, done):
    import matplotlib
    if args.snapshot:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig = plt.figure(figsize=(11, 8.5))
    fig.canvas.manager.set_window_title("WiFi CSI presence – live")
    gs = fig.add_gridspec(4, 1, height_ratios=[1.1, 0.55, 2, 2], hspace=0.5)
    ax_status, ax_send, ax_move, ax_shape = (fig.add_subplot(gs[i]) for i in range(4))
    ax_status.axis("off")
    ax_send.axis("off")
    ax_send.set_title("Senders", loc="left", fontsize=11)
    expected = args.senders
    send_boxes = {}
    status_txt = ax_status.text(0.5, 0.7, "", ha="center", va="center", fontsize=28, weight="bold",
                                transform=ax_status.transAxes,
                                bbox=dict(boxstyle="round,pad=0.6", facecolor="#EEEEEE", edgecolor="none"))
    info_txt = ax_status.text(0.5, -0.12, "", ha="center", va="bottom", fontsize=11, color="#444",
                              transform=ax_status.transAxes)
    ax_move.set_title("Movement in the signal per sender (last 30 s)", loc="left", fontsize=11)
    ax_move.set_ylabel("movement / noise")
    ax_move.set_xlabel("seconds ago")
    ax_shape.set_title("Signal shape across subcarriers (now)", loc="left", fontsize=11)
    ax_shape.set_xlabel("subcarrier")
    ax_shape.set_ylabel("relative amplitude")
    colors = ["#1B998B", "#E0602E", "#3A6EA5", "#8E5BA8"]
    lines_move, lines_shape = {}, {}

    log_path = ROOT / "data" / f"detections_{dt.date.today().isoformat()}.csv"
    bot = None
    if args.telegram:
        from chatbot import from_env
        bot = from_env(args.zone)
        bot.notify(f"\u2705 Dashboard started \u2013 watching {args.zone}. Send /status any time.")
    last_status = {"v": None}
    snapshots = []

    def update(_frame=None):
        st = det.evaluate()
        feats = st.get("feats", {})
        for i, link in enumerate(sorted(det.history)):
            c = colors[i % len(colors)]
            if link not in lines_move:
                lines_move[link], = ax_move.plot([], [], color=c, lw=2, label=link)
                lines_shape[link], = ax_shape.plot([], [], color=c, lw=1.5, label=link)
                ax_move.legend(loc="upper left", fontsize=9)
                ax_shape.legend(loc="upper right", fontsize=9)
            h = list(det.history[link])
            if h:
                ts = np.array([p[0] for p in h])
                lines_move[link].set_data(ts - st["now"], [p[1] for p in h])
            if link in st.get("shapes", {}):
                sh = st["shapes"][link]
                lines_shape[link].set_data(np.arange(len(sh)), sh)
        ax_move.set_xlim(-HISTORY_S, 0)
        top = max([max((p[1] for p in det.history[l]), default=0) for l in det.history] + [0.1])
        ax_move.set_ylim(0, top * 1.15)
        if st.get("shapes"):
            ax_shape.set_xlim(0, max(len(s) for s in st["shapes"].values()))
            ax_shape.set_ylim(0, max(s.max() for s in st["shapes"].values()) * 1.1)

        s = st.get("status")
        if s == "person":
            status_txt.set_text(f"PERSON IN ZONE  ({st['prob']:.0%})")
            status_txt.set_color("white")
            status_txt.get_bbox_patch().set_facecolor("#C0392B")
        elif s == "empty":
            status_txt.set_text(f"ZONE EMPTY  ({1 - st['prob']:.0%})")
            status_txt.set_color("white")
            status_txt.get_bbox_patch().set_facecolor("#1B998B")
        elif s == "no model":
            status_txt.set_text("SIGNAL ONLY (no trained model)")
            status_txt.set_color("#333")
            status_txt.get_bbox_patch().set_facecolor("#EEEEEE")
        else:
            miss = ", ".join(st.get("missing", [])) or "data"
            status_txt.set_text(f"WAITING FOR {miss}")
            status_txt.set_color("#333")
            status_txt.get_bbox_patch().set_facecolor("#F2D7A6")
        info_txt.set_text("model applied to each sender (trained on 1 sender)"
                          if det.bundle and len(det.bundle["links"]) == 1 and det.bundle["links"][0] not in feats
                          and feats else "")
        senders = det.sender_status(expected)
        if bot:
            bot.update_state(s, st.get("prob"), [(f"S{int(l[-2:], 16)}" if l.startswith("1a:00:00:00:00:") else l, ok, r)
                                                 for l, ok, r in senders])
        for i, (link, ok, rate) in enumerate(senders):
            if link not in send_boxes:
                send_boxes[link] = ax_send.text(0, 0.45, "", ha="center", va="center", fontsize=11, weight="bold",
                                                transform=ax_send.transAxes,
                                                bbox=dict(boxstyle="round,pad=0.5", edgecolor="none"))
            box = send_boxes[link]
            box.set_x((i + 0.5) / max(len(senders), 3))
            name = f"S{int(link[-2:], 16)}" if link.startswith("1a:00:00:00:00:") else link
            box.set_text(f"{name}  {link[-5:]}\n" + (f"CONNECTED  {rate:.0f} pkt/s" if ok else "MISSING"))
            box.set_color("white")
            box.get_bbox_patch().set_facecolor("#1B998B" if ok else "#9AA5A8" if rate == 0 else "#C0392B")

        if s in ("person", "empty"):
            if s == "person" and last_status["v"] == "empty":
                new = not log_path.exists()
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with open(log_path, "a", newline="") as f:
                    w = csv.writer(f)
                    if new:
                        w.writerow(["time", "event", "confidence"])
                    w.writerow([dt.datetime.now().isoformat(timespec="seconds"), "entry", f"{st['prob']:.2f}"])
                print(f"{dt.datetime.now():%H:%M:%S}  entry detected ({st['prob']:.0%})")
                if not args.no_sound and not args.snapshot:
                    play_alarm()
                if bot:
                    bot.entry(st["prob"])
            last_status["v"] = s
        if args.snapshot:
            snapshots.append((st["now"], s, st.get("prob")))
        return []

    step_ms = int(1000 * (det.bundle["step"] if det.bundle else 0.75) / max(args.speed, 1e-6))
    if args.snapshot:
        # Headless test: update on the step clock, save one picture at the end.
        while not done.is_set() and not stop.is_set():
            time.sleep(step_ms / 1000)
            update()
        update()
        fig.savefig(args.snapshot, dpi=90)
        if bot:
            bot.flush()
        stop.set()
        return snapshots

    from matplotlib.animation import FuncAnimation
    anim = FuncAnimation(fig, update, interval=step_ms, cache_frame_data=False)  # noqa: F841
    plt.show()
    if bot:
        bot.notify(f"\u23f9 Dashboard stopped \u2013 {args.zone} is no longer watched.")
        bot.flush()
    stop.set()


def main():
    ap = argparse.ArgumentParser(description="Live WiFi CSI signal and presence detection.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--port", help="serial port of the receiver, e.g. /dev/cu.usbmodem1101")
    src.add_argument("--replay", nargs="+", help="logger CSV files to play back instead of a live board")
    ap.add_argument("--model", default=str(ROOT / "analysis" / "models" / "presence_rf.joblib"))
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--speed", type=float, default=1.0, help="replay speed (2 = twice as fast)")
    ap.add_argument("--senders", nargs="*", default=None,
                    help="sender MACs to show in the status panel (default: my 3 senders when live)")
    ap.add_argument("--no-sound", action="store_true", help="no alarm sound on entry")
    ap.add_argument("--telegram", action="store_true",
                    help="send alarms to Telegram and answer /status (token and chat id in .env)")
    ap.add_argument("--zone", default="Zone 1", help="zone name used in Telegram messages")
    ap.add_argument("--snapshot", help=argparse.SUPPRESS)   # headless test: save a PNG and exit
    args = ap.parse_args()

    if args.senders is None:
        args.senders = SENDERS if args.port else []
    bundle = None
    if Path(args.model).exists():
        import joblib
        bundle = joblib.load(args.model)
        print(f"Model loaded: senders {', '.join(bundle['links'])}, "
              f"trained on {len(bundle['trained_on'])} recordings")
    else:
        print(f"No model at {args.model}: showing the signal only.")

    det = LiveDetector(bundle)
    stop, done = threading.Event(), threading.Event()
    if args.port:
        th = threading.Thread(target=serial_source, args=(args.port, args.baud, det, stop), daemon=True)
    else:
        th = threading.Thread(target=replay_source, args=(args.replay, args.speed, det, stop, done), daemon=True)
    th.start()
    result = run_gui(det, args, stop, done)
    if args.snapshot:
        return result


if __name__ == "__main__":
    main()
