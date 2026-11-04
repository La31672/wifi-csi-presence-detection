# Decision Log

| Date | Decision | Why |
| --- | --- | --- |
| | Device-free sensing with CSI instead of RSSI | CSI shows the change on every subcarrier; much more detail than signal strength |
| | 3 senders + 1 receiver | One USB stream and one clock, no syncing; three links cover the zone |
| | ESP-NOW for sending packets | No router needed; receiver identifies senders by MAC address |
| | Random Forest as main model, SVM for comparison, threshold as baseline | Random Forest worked best in similar ESP32-S3 projects and shows feature importance |
| 2026-11-04 | ESP-IDF v5.5 via the command line on macOS, ESP32-S3 target only | Official Espressif framework required by esp-csi; installing one target saves space and time |
