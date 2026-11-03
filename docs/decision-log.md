# Decision Log

| Date | Decision | Why |
| --- | --- | --- |
| | Device-free sensing with CSI instead of RSSI | CSI shows the change on every subcarrier; much more detail than signal strength |
| | 3 senders + 1 receiver | One USB stream and one clock, no syncing; three links cover the zone |
| | ESP-NOW for sending packets | No router needed; receiver identifies senders by MAC address |
| | Random Forest as main model, SVM for comparison, threshold as baseline | Random Forest worked best in similar ESP32-S3 projects and shows feature importance |
