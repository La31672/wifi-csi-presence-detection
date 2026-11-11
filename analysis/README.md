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
4. **Features per sender, inside each window only, independent of signal strength:**
   - `motion_ratio`, `motion_ratio_p90`: slow movement (5-packet moving average) divided by packet-to-packet noise, median and 90th percentile over subcarriers
   - `band_power`: share of signal energy at 0.5–5 Hz (body movement)
   - `rssi_std`: RSSI spread

No calibration recording is needed. Two earlier feature sets failed on my data (see the Decision Log):
calibration-relative features (the signal level jumped up to 13 dB between empty recordings) and raw
variation features (an empty room with a strong, clean signal looked like someone fidgeting).
Movement relative to noise was 0.41–0.43 in all three empty rooms, whatever the signal strength.

## Models

| Model | Role |
| --- | --- |
| Threshold on the variation ratio | Baseline the AI must beat (threshold chosen on training sessions) |
| Random Forest (300 trees) | First main model |
| SVM (RBF kernel) | Comparison |
| Logistic Regression | Added 11 Nov: simplest learned model, strongest candidate so far |
| Gradient Boosting | Added 11 Nov: comparison |

**Testing:** leave-one-session-out. Each recording session is held out once and the
models are trained on all the others, so overlapping windows of one recording are never
in both training and test data. Reported: accuracy, F1, detection rate, false-alarm rate, AUC, and
detection when every model is set to the same 10% false-alarm rate (the fair comparison).
Full comparison: [`results/algorithm_comparison.md`](results/algorithm_comparison.md).

## Results

**My recordings, 9 Nov 2026** (1 sender; 3 empty, 3 walking, 3 fidgeting; 1 minute each), see
[`results/with_fidget.md`](results/with_fidget.md). Share of windows called "person":

| Behaviour | Threshold baseline | Random Forest | SVM |
| --- | ---: | ---: | ---: |
| empty (false alarms) | 11.8% | 15.9% | **8.2%** |
| fidgeting in place | 63.6% | **88.7%** | 81.5% |
| walking | 99.5% | 100% | 99.5% |
| **accuracy overall** | 83.8% | **90.9%** | **90.9%** |

The simple rule misses a third of the fidgeting windows; the learned models catch most of them.
Only 3 empty recordings so far: more are needed, at different signal levels and times of day.

**Practice data** (10 IALR sessions, one ESP32-S3 link, empty vs. moving), see
[`results/ialr_practice.md`](results/ialr_practice.md):

| Model | Accuracy | False alarms |
| --- | ---: | ---: |
| Threshold baseline | 69.5% | 28.0% |
| **Random Forest** | **92.2%** | 9.1% |
| SVM | 91.9% | 7.1% |

Still small data: next come more recordings, 3 senders, and a person standing still.
