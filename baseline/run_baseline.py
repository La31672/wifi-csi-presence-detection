"""Run the non-AI threshold baseline on every session in the database.

    python baseline/run_baseline.py                  # uses baseline/presence.db
    python baseline/run_baseline.py --session syn_03_person --details

Writes window, window_score and prediction rows and prints one line per session
(and per window with --details).
"""

import argparse
import sqlite3
from collections import Counter
from pathlib import Path

import csi_baseline as cb

HERE = Path(__file__).resolve().parent
METHOD = "threshold_baseline"


def run_session(con, sid):
    """Score every 2 s window of one session; returns a list of window results."""
    con.execute("DELETE FROM prediction WHERE window_id IN (SELECT window_id FROM window WHERE session_id = ?)", (sid,))
    con.execute("DELETE FROM window_score WHERE window_id IN (SELECT window_id FROM window WHERE session_id = ?)", (sid,))
    con.execute("DELETE FROM window WHERE session_id = ?", (sid,))
    is_person = con.execute("SELECT is_person FROM session WHERE session_id = ?", (sid,)).fetchone()[0]
    truth = "PERSON" if is_person else "EMPTY"
    senders = [m for (m,) in con.execute(
        "SELECT DISTINCT sender_id FROM packet WHERE session_id = ? ORDER BY sender_id", (sid,))]
    end = con.execute("SELECT MAX(t_s) FROM packet WHERE session_id = ?", (sid,)).fetchone()[0]
    results = []
    if end is None:                                     # no packets at all
        wid = con.execute("INSERT INTO window (session_id, start_s, end_s, n_packets) VALUES (?, 0, 0, 0)",
                          (sid,)).lastrowid
        con.execute("INSERT INTO prediction VALUES (?, ?, NULL, 'NO_DATA', ?)", (wid, METHOD, truth))
        con.commit()
        return [{"start": 0.0, "senders": {}, "zone": None, "decision": "NO_DATA", "truth": truth}]
    n_windows = int(end // cb.WINDOW_S) + 1
    for w in range(n_windows):
        start, stop = w * cb.WINDOW_S, (w + 1) * cb.WINDOW_S
        per_sender, sender_res, total = {}, [], 0
        for mac in senders:
            amps = [cb.amplitudes(cb.parse_csi(csi)) for (csi,) in con.execute(
                "SELECT csi FROM packet WHERE session_id = ? AND sender_id = ? AND t_s >= ? AND t_s < ? ORDER BY t_s",
                (sid, mac, start, stop))]
            total += len(amps)
            status, score, n_active = cb.score_sender(amps)
            per_sender[mac] = (status, score, len(amps), n_active)
            sender_res.append((status, score))
        zone, decision = cb.decide(sender_res)
        wid = con.execute("INSERT INTO window (session_id, start_s, end_s, n_packets) VALUES (?, ?, ?, ?)",
                          (sid, start, stop, total)).lastrowid
        for mac, (status, score, n, n_active) in per_sender.items():
            con.execute("INSERT INTO window_score VALUES (?, ?, ?, ?, ?, ?)", (wid, mac, n, n_active, score, status))
        con.execute("INSERT INTO prediction VALUES (?, ?, ?, ?, ?)", (wid, METHOD, zone, decision, truth))
        results.append({"start": start, "senders": per_sender, "zone": zone, "decision": decision, "truth": truth})
    con.commit()
    return results


def fmt(v):
    return "   -  " if v is None else f"{v:.4f}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(HERE / "presence.db"))
    ap.add_argument("--session", help="only this session")
    ap.add_argument("--details", action="store_true", help="print every window")
    args = ap.parse_args()
    con = sqlite3.connect(args.db)
    sessions = [s for (s,) in con.execute("SELECT session_id FROM session ORDER BY session_id")]
    if args.session:
        sessions = [s for s in sessions if s == args.session]
    print(f"Threshold baseline: PERSON if zone score > {cb.THRESHOLD}  (window {cb.WINDOW_S} s, "
          f"min {cb.MIN_PACKETS} packets per sender)\n")
    print(f"{'session':26s} {'truth':7s} {'windows':>7s}  {'EMPTY':>5s} {'PERSON':>6s} {'other':>5s}  {'correct':>7s}  mean score")
    for sid in sessions:
        res = run_session(con, sid)
        c = Counter(r["decision"] for r in res)
        decided = [r for r in res if r["decision"] in ("EMPTY", "PERSON")]
        correct = sum(r["decision"] == r["truth"] for r in decided)
        scores = [r["zone"] for r in decided]
        other = len(res) - len(decided)
        acc = f"{correct}/{len(decided)}" if decided else "-"
        mean = f"{sum(scores) / len(scores):.4f}" if scores else "-"
        extra = "" if not other else "  (" + ", ".join(f"{k} {v}" for k, v in c.items() if k not in ("EMPTY", "PERSON")) + ")"
        print(f"{sid:26s} {res[0]['truth']:7s} {len(res):7d}  {c['EMPTY']:5d} {c['PERSON']:6d} {other:5d}  {acc:>7s}  {mean}{extra}")
        if args.details:
            for r in res:
                cells = "  ".join(f"{mac[-2:]}:{fmt(s[1]) if s[0] == 'OK' else s[0][:6]:>7s}({s[2]:2d})"
                                  for mac, s in r["senders"].items())
                print(f"    {r['start']:5.1f}-{r['start'] + cb.WINDOW_S:4.1f} s  {cells}  zone {fmt(r['zone'])}  -> {r['decision']}")
    print(f"\nResults stored in table 'prediction' of {Path(args.db).name}")


if __name__ == "__main__":
    main()
