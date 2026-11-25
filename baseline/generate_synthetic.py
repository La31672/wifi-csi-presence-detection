"""Create the synthetic CSI dataset (same CSV format as logger/csi_logger.py).

Every session is 30 s, 3 senders, 20 packets/s per sender, 64 subcarriers
(128 CSI bytes: imaginary/real pairs). A fixed random seed makes the files
identical on every run.

Signal model per packet and subcarrier k:
    amplitude = gain(t) * base_k * movement_k(t) + noise
    - base_k: fixed room profile (18 + 6 sin(k/7)), guard subcarriers 0-3, 32, 60-63 are 0
    - gain(t): automatic gain of the ESP32, about 1 +- 2 %, with jumps in syn_02
    - movement_k(t): 1 for an empty room; for a person 1 + A sin(2 pi f t + phase_k)
      with two frequencies (0.7 and 1.6 Hz); fidgeting = weaker and only in random bursts
    - noise: Gaussian, standard deviation 0.6

    python baseline/generate_synthetic.py            # writes baseline/data/synthetic/
"""

import argparse
import csv
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
SENDERS = ["1a:00:00:00:00:01", "1a:00:00:00:00:02", "1a:00:00:00:00:03"]
N_SC = 64
GUARD = set(range(0, 4)) | {32} | set(range(60, 64))
RATE = 20            # packets per second per sender
DURATION = 30.0
START = 1794240000.0  # 2026-11-09 18:40 UTC, fixed so files are reproducible
COLUMNS = ["host_time", "seq", "sender_mac", "rssi", "noise_floor", "channel", "bandwidth",
           "local_timestamp", "len", "first_word", "label", "csi"]

# session id, label, what it tests, generator options
SESSIONS = [
    ("syn_01_empty",            "empty",  "normal empty room; 3 malformed rows and 5 missing RSSI values", {"malformed": True}),
    ("syn_02_empty_gainjumps",  "empty",  "empty room, strong signal and gain jumps x0.7/x1.4 every 5 s", {"gain_jumps": True, "scale": 1.6}),
    ("syn_03_person",           "person", "normal: person walking", {"move": 0.15}),
    ("syn_04_person",           "person", "normal: person walking (different seed)", {"move": 0.12}),
    ("syn_05_fidget",           "fidget", "person staying in place, small movements in random bursts", {"fidget": 0.07}),
    ("syn_06_zero_packets",     "empty",  "missing data: file with header only (0 packets)", {"zero_packets": True}),
    ("syn_07_gap",              "empty",  "missing data: no packets from 10 s to 16 s (receiver unplugged)", {"gap": (10.0, 16.0)}),
    ("syn_08_duplicates",       "person", "duplicate data: 10 % of the packets appear twice", {"move": 0.15, "duplicates": 0.10}),
    ("syn_09_zero_csi_sender3", "empty",  "zero data: sender 3 sends only zeros", {"zero_senders": {2}}),
    ("syn_10_zero_csi_all",     "empty",  "zero data: every sender sends only zeros", {"zero_senders": {0, 1, 2}}),
]


def base_profile(sender_idx):
    return [0.0 if k in GUARD else 18 + 6 * math.sin(k / 7 + sender_idx) for k in range(N_SC)]


def make_session(idx, sid, label, opts, out_dir):
    rng = random.Random(1000 + idx)
    rows = []
    if not opts.get("zero_packets"):
        phases = [[rng.uniform(0, 2 * math.pi) for _ in range(N_SC)] for _ in SENDERS]
        carrier = [[rng.uniform(0, 2 * math.pi) for _ in range(N_SC)] for _ in SENDERS]
        bursts = [rng.random() < 0.45 for _ in range(int(DURATION // 2) + 1)]   # fidget: active 2 s blocks
        scale = opts.get("scale", 1.0)
        for s_idx, mac in enumerate(SENDERS):
            base = base_profile(s_idx)
            strength = [1.0, 0.8, 0.6][s_idx]          # sender 1 sees the person best
            seq0 = rng.randint(1000, 90000)
            for n in range(int(DURATION * RATE)):
                t = n / RATE + rng.uniform(0, 0.01)
                gap = opts.get("gap")
                if gap and gap[0] <= t < gap[1]:
                    continue
                gain = scale * (1 + rng.gauss(0, 0.02))
                if opts.get("gain_jumps"):
                    gain *= 0.7 if int(t // 5) % 2 == 0 else 1.4
                move = 0.0
                if "move" in opts:
                    move = opts["move"] * strength
                elif "fidget" in opts and bursts[int(t // 2)]:
                    move = opts["fidget"] * strength
                values = []
                for k in range(N_SC):
                    if k in GUARD or s_idx in opts.get("zero_senders", set()):
                        values += [0, 0]
                        continue
                    m = 1 + move * (0.6 * math.sin(2 * math.pi * 0.7 * t + phases[s_idx][k])
                                    + 0.4 * math.sin(2 * math.pi * 1.6 * t + 2 * phases[s_idx][k]))
                    a = max(0.0, gain * base[k] * m + rng.gauss(0, 0.6))
                    ph = carrier[s_idx][k] + rng.gauss(0, 0.05)
                    imag = max(-128, min(127, round(a * math.sin(ph))))
                    real = max(-128, min(127, round(a * math.cos(ph))))
                    values += [imag, real]
                rssi = round(-55 - 4 * s_idx + 20 * math.log10(scale) + rng.gauss(0, 1 + 4 * move))
                rows.append({
                    "host_time": f"{START + idx * 60 + t:.6f}", "seq": seq0 + n, "sender_mac": mac,
                    "rssi": rssi, "noise_floor": -97, "channel": 11, "bandwidth": 1,
                    "local_timestamp": int(t * 1e6), "len": len(values), "first_word": 0,
                    "label": label, "csi": " ".join(map(str, values)),
                })
        rows.sort(key=lambda r: float(r["host_time"]))
        if opts.get("malformed"):
            bad = rows[100].copy(); bad["csi"] = bad["csi"].rsplit(" ", 1)[0]; bad["seq"] = 1  # odd number of values
            bad2 = rows[200].copy(); bad2["csi"] = "12 x7 " + bad2["csi"][6:]; bad2["seq"] = 2  # not a number
            bad3 = rows[300].copy(); bad3["csi"] = ""; bad3["seq"] = 3                          # empty
            rows[100:100], rows[201:201], rows[302:302] = [bad], [bad2], [bad3]
            for i in (50, 150, 250, 350, 450):
                rows[i]["rssi"] = ""
        if opts.get("duplicates"):
            n_dup = int(len(rows) * opts["duplicates"])
            picks = sorted(rng.sample(range(len(rows)), n_dup), reverse=True)
            for i in picks:
                rows.insert(i + 1, dict(rows[i]))       # the same packet arrives twice
    path = out_dir / f"{sid}.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return path, len(rows)


def main():
    ap = argparse.ArgumentParser(description="Generate the synthetic CSI sessions.")
    ap.add_argument("--out", default=str(HERE / "data" / "synthetic"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "manifest.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["session_id", "label", "rows", "purpose"])
        for i, (sid, label, purpose, opts) in enumerate(SESSIONS, start=1):
            path, n = make_session(i, sid, label, opts, out)
            w.writerow([sid, label, n, purpose])
            print(f"{path.name:30s} {n:5d} rows  {purpose}")


if __name__ == "__main__":
    main()
