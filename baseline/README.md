# Week 2: data model, synthetic data and non-AI baseline

| File | What it is |
| --- | --- |
| `schema.sql` | Database schema (SQLite): device, session, packet, window, window_score, prediction |
| `data_dictionary.md` | Every field explained |
| `generate_synthetic.py` | Creates the synthetic dataset in `data/synthetic/` (fixed seed, same files every time) |
| `data/synthetic/` | 10 synthetic sessions (CSV) + `manifest.csv` with label and purpose of each |
| `load_db.py` | Checks the CSV rows and loads them into `presence.db` |
| `csi_baseline.py` | The baseline rules (no AI, one hand-chosen threshold) |
| `run_baseline.py` | Runs the baseline on every session and stores the decisions |
| `run_tests.py` | 15 test cases; writes `results/Week2_Test_Log.csv` and `.xlsx` |

## Run it

Needs Python 3.10+ only (standard library); `openpyxl` is optional for the `.xlsx` test log.

```bash
cd wifi-csi-presence-detection
python3 baseline/generate_synthetic.py      # 1. synthetic CSV files (already in the repo)
python3 baseline/load_db.py                 # 2. CSV -> baseline/presence.db
python3 baseline/run_baseline.py            # 3. baseline, one line per session
python3 baseline/run_baseline.py --session syn_03_person --details   # every window
python3 baseline/run_tests.py               # 4. tests + test log
```

## Baseline rules

1. Amplitude = sqrt(imaginary^2 + real^2) per subcarrier.
2. Only subcarriers with mean amplitude >= 0.5 in the window are used.
3. Each packet is divided by its mean amplitude (removes receiver gain changes).
4. Sender score = mean over subcarriers of the standard deviation over time (2 s window).
5. A sender needs >= 10 packets in the window; with no usable subcarrier it is NO_SIGNAL.
6. Zone score = mean of the usable senders' scores.
7. **PERSON if zone score > 0.05, else EMPTY.** No packets at all: NO_DATA.
