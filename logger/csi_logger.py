"""Read CSI from the ESP32-S3 receiver and save one CSV file per recording session.

The receiver runs Espressif's esp-csi `csi_recv` example (or my modified version
of it). It prints one line per received packet:

    CSI_DATA,<id>,<mac>,<rssi>,<rate>,...,<len>,<first_word>,"[b0,b1,b2,...]"

This script keeps only those lines, adds the time and a label, and writes them
to data/raw/<date>_<label>_<nr>.csv.

Examples
--------
Record 2 minutes of an empty room:
    python logger/csi_logger.py --port /dev/cu.usbmodem1101 --label empty --seconds 120

Record a person walking, stop with Ctrl+C:
    python logger/csi_logger.py --port /dev/cu.usbmodem1101 --label person

Convert a saved `idf.py monitor` log instead of reading the port:
    python logger/csi_logger.py --from-file monitor_log.txt --label empty
"""

import argparse
import csv
import datetime as dt
import sys
import time
from collections import Counter
from pathlib import Path

MARKER = "CSI_DATA,"

# Field names in the order csi_recv prints them on the ESP32 / ESP32-S3 / ESP32-C3.
FIELDS_S3 = [
    "type", "seq", "mac", "rssi", "rate", "sig_mode", "mcs", "bandwidth", "smoothing",
    "not_sounding", "aggregation", "stbc", "fec_coding", "sgi", "noise_floor",
    "ampdu_cnt", "channel", "secondary_channel", "local_timestamp", "ant", "sig_len",
    "rx_format", "len", "first_word", "data",
]
# Order used on the ESP32-C5 / C6 / C61 (kept so the logger also works with those boards).
FIELDS_C6 = [
    "type", "seq", "mac", "rssi", "rate", "noise_floor", "fft_gain", "agc_gain",
    "channel", "local_timestamp", "sig_len", "rx_format", "len", "first_word", "data",
]

# Columns written to the CSV file. The CSI bytes go last, space separated.
OUT_COLUMNS = [
    "host_time", "seq", "sender_mac", "rssi", "noise_floor", "channel",
    "bandwidth", "local_timestamp", "len", "first_word", "label", "csi",
]


def parse_line(line):
    """Turn one CSI_DATA line into a dict, or return None if it is not a valid line."""
    start = line.find(MARKER)
    if start == -1:
        return None
    try:
        fields = next(csv.reader([line[start:].strip()]))
    except (csv.Error, StopIteration):
        return None

    if len(fields) == len(FIELDS_S3):
        names = FIELDS_S3
    elif len(fields) == len(FIELDS_C6):
        names = FIELDS_C6
    else:
        return None
    row = dict(zip(names, fields))

    data = row["data"].strip()
    if not (data.startswith("[") and data.endswith("]")):
        return None
    try:
        values = [int(v) for v in data[1:-1].split(",") if v.strip() != ""]
        declared_len = int(row["len"])
    except ValueError:
        return None
    # A line cut short on the serial link has fewer bytes than it says: drop it.
    if len(values) != declared_len or declared_len == 0:
        return None

    return {
        "seq": row["seq"],
        "sender_mac": row["mac"].lower(),
        "rssi": row["rssi"],
        "noise_floor": row.get("noise_floor", ""),
        "channel": row.get("channel", ""),
        "bandwidth": row.get("bandwidth", ""),
        "local_timestamp": row["local_timestamp"],
        "len": declared_len,
        "first_word": row["first_word"],
        "csi": " ".join(str(v) for v in values),
    }


def next_file(out_dir, label):
    """data/raw/2026-11-10_empty_01.csv, _02, ... (never overwrites a recording)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    day = dt.date.today().isoformat()
    n = 1
    while True:
        path = out_dir / f"{day}_{label}_{n:02d}.csv"
        if not path.exists():
            return path
        n += 1


def line_source(args):
    """Yield text lines from the serial port, or from a saved log file."""
    if args.from_file:
        with open(args.from_file, encoding="utf-8", errors="replace") as f:
            for line in f:
                yield line
        return
    try:
        import serial  # pyserial
    except ImportError:
        sys.exit("pyserial is missing: run  pip install pyserial")
    # Open with DTR and RTS released. On the ESP32-S3's built-in USB port these
    # lines are wired to reset/boot: if pyserial asserts them (its default), the
    # chip is held in reset or restarts into download mode and sends nothing.
    def open_port():
        port = serial.Serial()
        port.port, port.baudrate, port.timeout = args.port, args.baud, 1
        port.dtr, port.rts = False, False
        port.open()
        port.reset_input_buffer()
        return port

    # If the board drops off USB (weak cable, power dip when its WiFi starts),
    # wait up to RECONNECT_S seconds for it to come back and keep recording.
    RECONNECT_S = 30
    port = open_port()
    try:
        while True:
            try:
                raw = port.readline()
            except (serial.SerialException, OSError):
                port.close()
                print(f"  receiver disconnected, waiting up to {RECONNECT_S} s for it to come back ...")
                t0 = time.time()
                while True:
                    time.sleep(1)
                    try:
                        port = open_port()
                        print("  receiver back, recording continues")
                        break
                    except (serial.SerialException, OSError):
                        if time.time() - t0 > RECONNECT_S:
                            raise SystemExit("Receiver did not come back. Check the cable and that no other "
                                             "program (monitor, live view) has the port open.")
                continue
            if raw:
                yield raw.decode("utf-8", errors="replace")
    finally:
        port.close()


def main():
    ap = argparse.ArgumentParser(description="Save CSI from the ESP32-S3 receiver to CSV.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--port", help="serial port of the receiver, e.g. /dev/cu.usbmodem1101")
    src.add_argument("--from-file", help="parse a saved idf.py monitor log instead of a port")
    ap.add_argument("--label", required=True, help="what is happening: empty, person, ...")
    ap.add_argument("--seconds", type=float, default=0, help="stop after this many seconds (0 = until Ctrl+C)")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "data" / "raw"))
    ap.add_argument("--allow-mac", action="append", default=[],
                    help="only keep these sender MACs (repeat for each sender); default keeps all")
    args = ap.parse_args()

    allowed = {m.lower() for m in args.allow_mac}
    out_path = next_file(Path(args.out_dir), args.label)
    counts, kept, bad = Counter(), 0, 0
    t0 = last_report = time.time()

    print(f"Recording '{args.label}' to {out_path}  (Ctrl+C to stop)")
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=OUT_COLUMNS)
        writer.writeheader()
        try:
            for line in line_source(args):
                if MARKER not in line:
                    continue
                row = parse_line(line)
                if row is None:
                    bad += 1
                    continue
                if allowed and row["sender_mac"] not in allowed:
                    continue
                row["host_time"] = f"{time.time():.6f}"
                row["label"] = args.label
                writer.writerow(row)
                kept += 1
                counts[row["sender_mac"]] += 1

                now = time.time()
                if not args.from_file and now - last_report >= 5:
                    rates = ", ".join(f"{m}: {c / (now - t0):.1f}/s" for m, c in sorted(counts.items()))
                    print(f"  {now - t0:5.0f} s  {kept} packets  ({rates})  bad lines: {bad}")
                    last_report = now
                if args.seconds and now - t0 >= args.seconds:
                    break
        except KeyboardInterrupt:
            pass
        except SystemExit as e:          # receiver gone: keep what was recorded so far
            print(e)

    print(f"Saved {kept} packets to {out_path} ({bad} damaged lines skipped)")
    for mac, c in sorted(counts.items()):
        print(f"  sender {mac}: {c} packets")
    if kept == 0:
        out_path.unlink()
        print("Nothing recorded, file removed. Is the sender powered and on the same channel?")


if __name__ == "__main__":
    main()
