# WiFi CSI Presence Detection

Device-free presence detection with ESP32-S3 boards and WiFi Channel State Information (CSI).
A person entering a zone changes the WiFi signal between the boards; an AI model learns to tell
"zone empty" from "person in zone". No camera, and the person carries nothing.

Semester project for **Introduction to Artificial Intelligence** at SEEU.

## Setup

- **3× ESP32-S3 senders** broadcast packets over ESP-NOW on one fixed channel.
- **1× ESP32-S3 receiver** measures CSI from all three senders and streams it to the laptop over USB.
- **Laptop** runs the Python logger, feature extraction and the models.

## Quick start

```bash
pip install -r requirements.txt
python logger/csi_logger.py --port /dev/cu.usbmodem1101 --label empty --seconds 120
python analysis/train.py --data "data/raw/*.csv"
```

## Repository structure

| Folder | Contents |
| --- | --- |
| `firmware/` | Sender and receiver code (ESP-IDF), based on Espressif's esp-csi examples |
| `logger/` | Python script: reads the receiver over USB and saves CSV files |
| `analysis/` | Preprocessing, features and models (threshold baseline, Random Forest, SVM) |
| `data/` | Recordings |
| `docs/` | Project Canvas, Data Card, Decision Log, AI Use Log |

## Status

- [x] AI models chosen: Random Forest (main), SVM (comparison), threshold baseline
- [x] CSI data format studied from esp-csi and similar ESP32-S3 projects
- [x] Hardware ready
- [x] ESP-IDF v5.5 installed on macOS
- [x] `csi_send` / `csi_recv` examples built for ESP32-S3
- [x] Boards flashed (`csi_send` / `csi_recv`) and first CSI data recorded (9 Nov)
- [x] First test on my own data: Random Forest 93.1%, threshold baseline 87.7% (1 sender, empty vs. walking)
- [x] Python logger saving CSV files (tested on a saved log)
- [x] Feature + model pipeline tested on practice data (Random Forest 92.6% vs. baseline 81.5%)
- [ ] More recordings: 3 senders, person standing still, different days

## Author

Lorik Alimi
