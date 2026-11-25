"""Run the Week 2 test cases and write the test log (expected vs actual).

    python baseline/run_tests.py          # needs baseline/presence.db (run load_db.py first)

Writes baseline/results/Week2_Test_Log.csv (and .xlsx if openpyxl is installed).
"""

import csv
import datetime as dt
import shutil
import sqlite3
import tempfile
from pathlib import Path

import csi_baseline as cb
import load_db
import run_baseline

HERE = Path(__file__).resolve().parent
DB = HERE / "presence.db"
SYN = HERE / "data" / "synthetic"

# Hand-calculated example (Week 2 report, section 6): 4 packets x 3 subcarriers.
# Pairs are (imaginary, real); subcarrier 3 is a dead guard subcarrier (0, 0).
HAND_WINDOW = [
    [3, 4, 9, 12, 0, 0],      # amplitudes 5, 15, 0
    [12, 16, 12, 16, 0, 0],   # 20, 20, 0  (receiver gain doubled)
    [3, 4, 9, 12, 0, 0],      # 5, 15, 0
    [6, 8, 6, 8, 0, 0],       # 10, 10, 0
]


def decisions(con, sid):
    return [d for (d,) in con.execute(
        "SELECT p.decision FROM prediction p JOIN window w USING (window_id) WHERE w.session_id = ? ORDER BY w.start_s", (sid,))]


def count(lst, value):
    return sum(x == value for x in lst)


def tc_normal_empty(con):
    d = decisions(con, "syn_01_empty")
    return "EMPTY in 15/15 windows", f"EMPTY in {count(d, 'EMPTY')}/{len(d)} windows", count(d, "EMPTY") == 15 == len(d)


def tc_normal_person(con):
    d = decisions(con, "syn_03_person")
    return "PERSON in 15/15 windows", f"PERSON in {count(d, 'PERSON')}/{len(d)} windows", count(d, "PERSON") == 15 == len(d)


def tc_weaker_person(con):
    d = decisions(con, "syn_04_person")
    return "PERSON in 15/15 windows", f"PERSON in {count(d, 'PERSON')}/{len(d)} windows", count(d, "PERSON") == 15 == len(d)


def tc_hand_example(con):
    amps = [cb.amplitudes(p) for p in HAND_WINDOW]
    score, n_active = cb.variation_score(amps)
    _, decision = cb.decide([("OK", score)])
    ok = abs(score - 0.25) < 1e-9 and n_active == 2 and decision == "PERSON"
    return "score 0.2500, 2 active subcarriers, PERSON", f"score {score:.4f}, {n_active} active subcarriers, {decision}", ok


def tc_gain_invariance(con):
    amps = [cb.amplitudes(p) for p in HAND_WINDOW]
    tripled = [[3 * a for a in p] for p in amps]
    s1, _ = cb.variation_score(amps)
    s3, _ = cb.variation_score(tripled)
    return "same score 0.2500 when every amplitude is x3", f"{s1:.4f} vs {s3:.4f}", abs(s1 - s3) < 1e-9


def tc_zero_packets(con):
    d = decisions(con, "syn_06_zero_packets")
    return "1 window, decision NO_DATA, no crash", f"{len(d)} window(s): {', '.join(d)}", d == ["NO_DATA"]


def tc_gap(con):
    rows = con.execute("SELECT w.start_s, p.decision FROM prediction p JOIN window w USING (window_id) "
                       "WHERE w.session_id = 'syn_07_gap' ORDER BY w.start_s").fetchall()
    gap = [s for s, d in rows if d == "INSUFFICIENT_DATA"]
    empty = count([d for _, d in rows], "EMPTY")
    ok = gap == [10.0, 12.0, 14.0] and empty == 12
    return ("windows 10-16 s INSUFFICIENT_DATA (3), other 12 EMPTY",
            f"INSUFFICIENT_DATA at {', '.join(f'{s:g}-{s + 2:g} s' for s in gap) or 'none'}; EMPTY {empty}", ok)


def tc_malformed(con):
    read, rej = con.execute("SELECT n_rows_read, n_rows_rejected FROM session WHERE session_id = 'syn_01_empty'").fetchone()
    stored = con.execute("SELECT COUNT(*) FROM packet WHERE session_id = 'syn_01_empty'").fetchone()[0]
    null_rssi = con.execute("SELECT COUNT(*) FROM packet WHERE session_id = 'syn_01_empty' AND rssi IS NULL").fetchone()[0]
    ok = (read, rej, stored, null_rssi) == (1803, 3, 1800, 5)
    return ("1803 rows read, 3 rejected, 1800 stored, 5 with RSSI NULL",
            f"{read} read, {rej} rejected, {stored} stored, {null_rssi} with RSSI NULL", ok)


def tc_zero_csi_one(con):
    s3 = con.execute("SELECT status, COUNT(*) FROM window_score ws JOIN window w USING (window_id) "
                     "WHERE w.session_id = 'syn_09_zero_csi_sender3' AND ws.sender_id = '1a:00:00:00:00:03' "
                     "GROUP BY status").fetchall()
    d = decisions(con, "syn_09_zero_csi_sender3")
    ok = s3 == [("NO_SIGNAL", 15)] and count(d, "EMPTY") == 15
    return ("sender 3 NO_SIGNAL in 15 windows; zone decided by S1+S2: EMPTY 15/15",
            f"sender 3: {', '.join(f'{s} {n}' for s, n in s3)}; EMPTY {count(d, 'EMPTY')}/{len(d)}", ok)


def tc_zero_csi_all(con):
    d = decisions(con, "syn_10_zero_csi_all")
    return "NO_SIGNAL in 15/15 windows (never EMPTY or PERSON)", f"NO_SIGNAL in {count(d, 'NO_SIGNAL')}/{len(d)} windows", \
        count(d, "NO_SIGNAL") == 15 == len(d)


def tc_duplicates(con):
    read, dup = con.execute("SELECT n_rows_read, n_duplicates FROM session WHERE session_id = 'syn_08_duplicates'").fetchone()
    stored = con.execute("SELECT COUNT(*) FROM packet WHERE session_id = 'syn_08_duplicates'").fetchone()[0]
    # Same file with the duplicate lines removed by hand -> must give identical decisions.
    tmp = Path(tempfile.mkdtemp())
    lines = (SYN / "syn_08_duplicates.csv").read_text().splitlines(keepends=True)
    seen, clean = set(), []
    for line in lines:
        if line not in seen:
            clean.append(line)
            seen.add(line)
    (tmp / "syn_08_duplicates.csv").write_text("".join(clean))
    shutil.copy(SYN / "manifest.csv", tmp / "manifest.csv")
    con2 = load_db.create_db(tmp / "clean.db")
    load_db.load_csv(con2, tmp / "syn_08_duplicates.csv")
    run_baseline.run_session(con2, "syn_08_duplicates")
    same = decisions(con, "syn_08_duplicates") == decisions(con2, "syn_08_duplicates")
    ok = (read, dup, stored) == (1980, 180, 1800) and same
    return ("1980 rows, 180 duplicates ignored, 1800 stored; decisions identical to the de-duplicated file",
            f"{read} rows, {dup} duplicates ignored, {stored} stored; decisions identical: {same}", ok)


def tc_threshold_edge(con):
    _, at = cb.decide([("OK", cb.THRESHOLD)])
    _, above = cb.decide([("OK", cb.THRESHOLD + 1e-6)])
    return (f"score = {cb.THRESHOLD} -> EMPTY; score = {cb.THRESHOLD + 1e-6:.6f} -> PERSON",
            f"{at}; {above}", (at, above) == ("EMPTY", "PERSON"))


def tc_min_packets(con):
    amps = [cb.amplitudes(p) for p in HAND_WINDOW]
    nine = (amps * 3)[:9]
    ten = (amps * 3)[:10]
    st9 = cb.score_sender(nine)[0]
    st10 = cb.score_sender(ten)[0]
    return "9 packets -> INSUFFICIENT_DATA; 10 packets -> OK", f"{st9}; {st10}", (st9, st10) == ("INSUFFICIENT_DATA", "OK")


def tc_gain_jumps(con):
    d = decisions(con, "syn_02_empty_gainjumps")
    return "EMPTY in 15/15 windows despite gain jumps x0.7/x1.4", f"EMPTY in {count(d, 'EMPTY')}/{len(d)} windows", \
        count(d, "EMPTY") == 15 == len(d)


def tc_fidget(con):
    d = decisions(con, "syn_05_fidget")
    return "PERSON in 15/15 windows (a person is in the zone)", f"PERSON in {count(d, 'PERSON')}/{len(d)} windows", \
        count(d, "PERSON") == 15 == len(d)


TESTS = [
    ("TC01", "Normal case", "Empty room", "syn_01_empty", tc_normal_empty),
    ("TC02", "Normal case", "Person walking", "syn_03_person", tc_normal_person),
    ("TC03", "Normal case", "Person walking, weaker movement", "syn_04_person", tc_weaker_person),
    ("TC04", "Manual calculation", "Hand-calculated 4-packet window", "HAND_WINDOW", tc_hand_example),
    ("TC05", "Manual calculation", "Same window with all amplitudes x3 (gain)", "HAND_WINDOW x3", tc_gain_invariance),
    ("TC06", "Missing data", "File with 0 packets", "syn_06_zero_packets", tc_zero_packets),
    ("TC07", "Missing data", "No packets from 10 s to 16 s", "syn_07_gap", tc_gap),
    ("TC08", "Missing data", "Malformed CSI rows and missing RSSI", "syn_01_empty", tc_malformed),
    ("TC09", "Zero data", "One sender sends only zeros", "syn_09_zero_csi_sender3", tc_zero_csi_one),
    ("TC10", "Zero data", "All senders send only zeros", "syn_10_zero_csi_all", tc_zero_csi_all),
    ("TC11", "Duplicate data", "10 % of packets received twice", "syn_08_duplicates", tc_duplicates),
    ("TC12", "Edge case", "Score exactly equal to the threshold", "score = 0.05", tc_threshold_edge),
    ("TC13", "Edge case", "Fewer packets than the minimum", "9 / 10 packets", tc_min_packets),
    ("TC14", "Edge case", "Receiver gain jumps in an empty room", "syn_02_empty_gainjumps", tc_gain_jumps),
    ("TC15", "Edge case (known limit)", "Person fidgeting in place", "syn_05_fidget", tc_fidget),
]


def main():
    if not DB.exists():
        raise SystemExit("presence.db not found: run  python baseline/load_db.py  and  python baseline/run_baseline.py  first")
    con = sqlite3.connect(DB)
    for (sid,) in con.execute("SELECT session_id FROM session").fetchall():
        run_baseline.run_session(con, sid)
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    rows = []
    for tid, cat, name, data, fn in TESTS:
        expected, actual, ok = fn(con)
        rows.append({"test_id": tid, "category": cat, "test": name, "input": data,
                     "expected": expected, "actual": actual, "result": "PASS" if ok else "FAIL", "run_at": now})
        print(f"{tid}  {'PASS' if ok else 'FAIL'}  {cat:24s} {name}")
        print(f"        expected: {expected}\n        actual:   {actual}")
    n_pass = sum(r["result"] == "PASS" for r in rows)
    print(f"\n{n_pass}/{len(rows)} passed")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    with open(out / "Week2_Test_Log.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        wb = Workbook()
        ws = wb.active
        ws.title = "Test log"
        ws.append([k.replace("_", " ").title() for k in rows[0]])
        for r in rows:
            ws.append(list(r.values()))
        head = PatternFill("solid", fgColor="0E3B43")
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), head
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
            res = row[6]
            res.font = Font(bold=True, color="1B7A3D" if res.value == "PASS" else "C0392B")
        for col, width in zip("ABCDEFGH", (8, 22, 34, 24, 46, 46, 8, 17)):
            ws.column_dimensions[col].width = width
        ws.freeze_panes = "A2"
        ws.append([])
        ws.append(["", "Summary", f"{n_pass}/{len(rows)} passed"])
        wb.save(out / "Week2_Test_Log.xlsx")
    except ImportError:
        pass
    print(f"Test log written to {out}/Week2_Test_Log.csv")


if __name__ == "__main__":
    main()
