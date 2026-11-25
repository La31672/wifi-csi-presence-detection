# Decision Log

| Date | Decision | Why |
| --- | --- | --- |
| | Device-free sensing with CSI instead of RSSI | CSI shows the change on every subcarrier; much more detail than signal strength |
| | 3 senders + 1 receiver | One USB stream and one clock, no syncing; three links cover the zone |
| | ESP-NOW for sending packets | No router needed; receiver identifies senders by MAC address |
| | Random Forest as main model, SVM for comparison, threshold as baseline | Random Forest worked best in similar ESP32-S3 projects and shows feature importance |
| 2026-11-04 | ESP-IDF v5.3.2 via the command line on macOS, ESP32-S3 target only | Official Espressif framework required by esp-csi; installing one target saves space and time |
| 2026-11-04 | Test on held-out recording sessions (leave-one-session-out) | Overlapping windows of one recording in both training and test would inflate the score |
| 2026-11-04 | Features relative to a 10 s empty-room calibration, packets divided by their mean amplitude | Removes ESP32 gain jumps and day-to-day baseline drift |
| 2026-11-04 | Practise the pipeline on the IALR ESP32-S3 recordings (MIT licence) before my own data exists | The code is ready and tested when my boards record |
| 2026-11-09 | Excluded `empty_01` (renamed `bad_...`) | I was sitting near the boards while recording it, so it was not really empty |
| 2026-11-09 | Calibrate every recording on a *different* empty recording | A file calibrated on itself looks normal by construction, which made the first test too optimistic |
| 2026-11-09 | Replaced calibration-relative features with features computed inside each window; skip the first 10 s of each recording | The signal level jumped up to 13 dB between empty recordings minutes apart (honest test: RF 66%); movement inside a window was 4-10x higher with a person (RF 93.1%) |
| 2026-11-09 | My own sender/receiver firmware based on esp-csi: sender MAC 1a:00:00:00:00:0N, 30 packets/s; receiver accepts all my senders and no longer logs a gain line per packet | The example uses one fixed MAC; the per-packet log line doubled serial traffic and split CSI lines |
| 2026-11-09 | Live view with the saved Random Forest and 2-of-3 smoothing | The MVP needs a live "empty / person" display; smoothing cuts single-window false alarms |
| 2026-11-09 | Record "fidget" (in the zone, occasionally moving limbs) as its own label; report detection per behaviour | Realistic behaviour between walking and still; shows where the simple rule fails (fidget detected 46%) |
| 2026-11-09 | Replaced raw variation features with movement-vs-noise features (motion_ratio, band_power, rssi_std) | With raw features an empty room with a strong, clean signal (-49 dBm) was called "person" in 100% of windows; motion_ratio was 0.41-0.43 in all empty rooms. False alarms 41% -> 16% (RF), 8% (SVM) |
| 2026-11-11 | Added Logistic Regression and Gradient Boosting to the comparison; report AUC and detection at an equal 10% false-alarm rate | At the default threshold each model sits at a different false-alarm level, so accuracy alone does not compare them fairly |
| 2026-11-11 | Logistic Regression is now the strongest candidate (final choice after 3-sender and more empty data) | Best AUC on my data (0.966) and IALR (0.970); at 10% false alarms it detects 84% of fidgeting vs. 68% for Random Forest; 1.4 KB and under 1 ms per window, so it could run on the ESP32-S3 |
