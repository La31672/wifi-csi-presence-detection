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

- Record **at least two `empty` recordings every day** (1 minute each). Every recording is calibrated on a *different* empty recording of the same day (the one made just before it), as the real system will work: calibrate once, then watch.
- During an `empty` recording **nobody may be in the room**. Start the logger with a delay and leave: `sleep 15 && python3 logger/csi_logger.py ... --label empty`.
- A recording that went wrong: rename it, e.g. `bad_2026-11-09_empty_01.csv`, so the date pattern no longer matches it. Don't delete it; note why in the Data Card.
- Record at least 1 minute per file, and several files per label on different days.
- Keep the file names the logger gives (`<date>_<label>_<nr>.csv`): the date links a recording to its calibration.

## Pipeline

1. **Amplitude:** CSI bytes come in (imaginary, real) pairs; amplitude = sqrt(real² + imaginary²).
2. **Preprocessing:** drop subcarriers that are always about zero; divide each packet by its mean amplitude (removes the ESP32's automatic gain jumps).
3. **Calibration:** per sender, the first 10 s of empty-room data give the normal shape and the normal amount of variation. Windows inside the calibration time are never tested.
4. **Windows:** 1.5 s, every 0.75 s, per sender; windows that mix labels are dropped.
5. **Features per sender:** variation compared with the empty room (mean, 90th percentile, max), packet-to-packet change, distance from the empty-room shape, share of energy at 0.5–5 Hz, RSSI change and spread.

## Models

| Model | Role |
| --- | --- |
| Threshold on the variation ratio | Baseline the AI must beat (threshold chosen on training sessions) |
| Random Forest (300 trees) | Main model |
| SVM (RBF kernel) | Comparison |

**Testing:** leave-one-session-out. Each recording session is held out once and the
models are trained on all the others, so overlapping windows of one recording are never
in both training and test data. Reported: accuracy, F1, detection rate and false-alarm rate.

## First results (practice data)

On the 10 IALR recording sessions (one ESP32-S3 link, empty vs. moving), see
[`results/ialr_practice.md`](results/ialr_practice.md):

| Model | Accuracy | False alarms (share of empty windows) |
| --- | ---: | ---: |
| Threshold baseline | 81.5% | 21.1% |
| Random Forest | 92.6% | 12.3% |
| SVM | 89.0% | 17.7% |

Random Forest beats the baseline by 11 points. This data is *moving* vs. empty from one
link; my recordings add a person standing still and three links.
