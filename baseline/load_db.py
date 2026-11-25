"""Load CSV sessions into the SQLite database defined in schema.sql.

Checks every row: malformed CSI (odd number of values, non-numbers, wrong length,
empty) is rejected and counted; a packet seen twice (same session, sender, seq)
is a duplicate and is stored once; a missing RSSI is stored as NULL.

    python baseline/load_db.py                                   # synthetic data -> baseline/presence.db
    python baseline/load_db.py --csv "data/raw/2026-11-09_*.csv" --db real.db --real
"""

import argparse
import csv
import datetime as dt
import glob
import sqlite3
from pathlib import Path

from csi_baseline import parse_csi

HERE = Path(__file__).resolve().parent
RECEIVER = "94:a9:90:d3:01:2c"
SENDERS = {"1a:00:00:00:00:00": "S0", "1a:00:00:00:00:01": "S1",
           "1a:00:00:00:00:02": "S2", "1a:00:00:00:00:03": "S3"}


def create_db(path):
    path = Path(path)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.executescript((HERE / "schema.sql").read_text())
    con.execute("INSERT INTO device VALUES (?, 'receiver', 'R', NULL, NULL)", (RECEIVER,))
    for mac, name in SENDERS.items():
        con.execute("INSERT INTO device VALUES (?, 'sender', ?, NULL, NULL)", (mac, name))
    return con


def session_label(name, folder=None):
    """Label from manifest.csv next to the file (synthetic data), else from the file name."""
    manifest = Path(folder or ".") / "manifest.csv"
    if manifest.exists():
        with open(manifest, newline="") as f:
            for r in csv.DictReader(f):
                if r["session_id"] == name:
                    return r["label"]
    for label in ("empty", "person", "fidget"):
        if f"_{label}" in name:
            return label
    raise ValueError(f"no label in file name {name}")


def load_csv(con, path, synthetic=True, location="synthetic room"):
    sid = Path(path).stem
    label = session_label(sid, Path(path).parent)
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    t0 = min((float(r["host_time"]) for r in rows), default=None)
    recorded = dt.datetime.fromtimestamp(t0, dt.timezone.utc).isoformat() if t0 else "unknown"
    con.execute("INSERT INTO session (session_id, recorded_at, location, label, is_person, receiver_id, "
                "is_synthetic, n_rows_read) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (sid, recorded, location, label, int(label != "empty"), RECEIVER, int(synthetic), len(rows)))
    rejected = duplicates = 0
    for r in rows:
        try:
            declared = int(r["len"])
            seq = int(r["seq"])
        except (TypeError, ValueError):
            rejected += 1
            continue
        values = parse_csi(r["csi"], expected_len=declared)
        if values is None or r["sender_mac"] not in SENDERS:
            rejected += 1
            continue
        rssi = int(r["rssi"]) if r["rssi"] not in ("", None) else None
        cur = con.execute("INSERT OR IGNORE INTO packet VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                          (sid, r["sender_mac"], seq, float(r["host_time"]) - t0, rssi,
                           int(r["channel"]), declared, r["csi"]))
        duplicates += cur.rowcount == 0
    con.execute("UPDATE session SET n_rows_rejected = ?, n_duplicates = ? WHERE session_id = ?",
                (rejected, duplicates, sid))
    con.commit()
    return len(rows), rejected, duplicates


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=str(HERE / "data" / "synthetic" / "syn_*.csv"))
    ap.add_argument("--db", default=str(HERE / "presence.db"))
    ap.add_argument("--real", action="store_true", help="files are real recordings, not synthetic")
    args = ap.parse_args()
    con = create_db(args.db)
    print(f"{'session':28s} {'rows':>6s} {'rejected':>9s} {'duplicates':>11s}")
    for path in sorted(glob.glob(args.csv)):
        n, rej, dup = load_csv(con, path, synthetic=not args.real,
                               location="my room" if args.real else "synthetic room")
        print(f"{Path(path).stem:28s} {n:6d} {rej:9d} {dup:11d}")
    print(f"Database written to {args.db}")


if __name__ == "__main__":
    main()
