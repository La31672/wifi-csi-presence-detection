# Analysis

- `csi_pipeline.py`: loading, preprocessing, calibration, windows and features
- `train.py`: trains and compares the models with leave-one-session-out testing
- `results/`: reports written by `train.py`

```bash
pip install -r requirements.txt

# my own recordings
python analysis/train.py --data "data/raw/*.csv" --report analysis/results/my_data.md

# practice on the IALR recordings (ESP32-S3, MIT licence)
git clone --depth 1 https://github.com/IALR/csi-motion-detection data/external/csi-motion-detection
python analysis/train.py --ialr data/external/csi-motion-detection --report analysis/results/ialr_practice.md
```

## How to record (important)

- During an `empty` recording **nobody may be in the room**. Start the logger with a delay and leave: `sleep 15 && python3 logger/csi_logger.py ... --label empty`.
- The first 10 s of every recording are skipped (`--skip-start`), the time it takes to leave or enter the zone.
- Record at least 1 minute per file, alternating `empty` and `person`, and several files per label on different days.
- A recording that went wrong: rename it, e.g. `bad_2026-11-09_empty_01.csv`, so the date pattern no longer matches it. Keep it and note why in the Data Card.

## Pipeline

1. **Amplitude:** CSI bytes come in (imaginary, real) pairs; amplitude = sqrt(real² + imaginary²).
2. **Preprocessing:** drop subcarriers that are always about zero; divide each packet by its mean amplitude (removes the ESP32's automatic gain jumps).
3. **Windows:** 1.5 s, every 0.75 s, per sender, after skipping the first 10 s; windows that mix labels are dropped.
4. **Features per sender, inside each window only:** how much each subcarrier varies over time (mean, 90th percentile, max), packet-to-packet change, share of energy at 0.5–5 Hz, RSSI spread.

No calibration recording is needed. A first version compared each window with an empty-room
calibration, but in my recordings the signal level jumped by up to 13 dB between two empty
recordings a few minutes apart, so those features were unreliable (see the Decision Log).

## Models

| Model | Role |
| --- | --- |
| Threshold on the variation ratio | Baseline the AI must beat (threshold chosen on training sessions) |
| Random Forest (300 trees) | Main model |
| SVM (RBF kernel) | Comparison |

**Testing:** leave-one-session-out. Each recording session is held out once and the
models are trained on all the others, so overlapping windows of one recording are never
in both training and test data. Reported: accuracy, F1, detection rate and false-alarm rate.

## Results

**My recordings, 9 Nov 2026** (1 sender, empty vs. walking, 3 + 3 one-minute files), see
[`results/first_real_test.md`](results/first_real_test.md):

| Model | Accuracy | False alarms (share of empty windows) |
| --- | ---: | ---: |
| Threshold baseline | 87.7% | 20.0% |
| **Random Forest** | **93.1%** | **9.2%** |
| SVM | 92.1% | 12.3% |

**Practice data** (10 IALR sessions, one ESP32-S3 link, empty vs. moving), see
[`results/ialr_practice.md`](results/ialr_practice.md):

| Model | Accuracy | False alarms |
| --- | ---: | ---: |
| Threshold baseline | 73.5% | 4.1% |
| **Random Forest** | **92.9%** | 9.3% |
| SVM | 90.9% | 8.3% |

Still small data: next come more recordings, 3 senders, and a person standing still.
