# Data dictionary

Database: SQLite, file `presence.db`, created from [`schema.sql`](schema.sql) by `load_db.py`.
Input files: CSV, one per recording session, same columns as the real logger (`logger/csi_logger.py`).

## Relationships

- `device` 1 — N `packet` (a sender sends many packets)
- `device` 1 — N `session` (the receiver records every session)
- `session` 1 — N `packet`, `session` 1 — N `window`
- `window` 1 — N `window_score` (one row per sender), `window` 1 — N `prediction` (one row per method)

## device

| Field | Type | Required | Description | Example |
| --- | --- | --- | --- | --- |
| device_id | TEXT, PK | yes | MAC address of the board | 1a:00:00:00:00:01 |
| role | TEXT | yes | `sender` or `receiver` | sender |
| name | TEXT | yes | Short name used in tables | S1 |
| position_x_m | REAL | no | X position in the room in metres (NULL = not measured) | 0.0 |
| position_y_m | REAL | no | Y position in the room in metres | 2.5 |

## session

| Field | Type | Required | Description | Example |
| --- | --- | --- | --- | --- |
| session_id | TEXT, PK | yes | File name without `.csv` | syn_03_person |
| recorded_at | TEXT | yes | UTC time of the first packet (ISO 8601); `unknown` for an empty file | 2026-11-09T18:43:00+00:00 |
| location | TEXT | yes | Where it was recorded | synthetic room |
| label | TEXT | yes | `empty`, `person` (walking) or `fidget` (in place, small movements) | person |
| is_person | INTEGER | yes | Ground truth class: 0 = empty, 1 = person or fidget | 1 |
| receiver_id | TEXT, FK device | yes | Receiver that recorded the session | 94:a9:90:d3:01:2c |
| is_synthetic | INTEGER | yes | 1 = generated, 0 = real recording | 1 |
| n_rows_read | INTEGER | yes | Data rows in the CSV file | 1803 |
| n_rows_rejected | INTEGER | yes | Rows not loaded because the CSI was malformed | 3 |
| n_duplicates | INTEGER | yes | Rows not loaded because the packet was already stored | 0 |
| notes | TEXT | no | Free text | |

## packet

| Field | Type | Required | Description | Example |
| --- | --- | --- | --- | --- |
| session_id | TEXT, PK, FK session | yes | Session the packet belongs to | syn_03_person |
| sender_id | TEXT, PK, FK device | yes | Sender MAC | 1a:00:00:00:00:02 |
| seq | INTEGER, PK | yes | Packet counter; (session, sender, seq) identifies a packet, a repeat is a duplicate | 45213 |
| t_s | REAL | yes | Seconds since the first packet of the session | 12.3504 |
| rssi | INTEGER | no | Signal strength in dBm; NULL if missing | -57 |
| channel | INTEGER | yes | WiFi channel | 11 |
| csi_len | INTEGER | yes | Number of CSI values (2 per subcarrier; 128 synthetic, 384 real) | 128 |
| csi | TEXT | yes | Space-separated signed bytes (-128..127) in (imaginary, real) pairs | 0 0 0 0 ... -7 15 ... |

## window

| Field | Type | Required | Description | Example |
| --- | --- | --- | --- | --- |
| window_id | INTEGER, PK | yes | Automatic id | 31 |
| session_id | TEXT, FK session | yes | Session | syn_03_person |
| start_s | REAL | yes | Window start (s since session start) | 4.0 |
| end_s | REAL | yes | Window end, start + 2 s | 6.0 |
| n_packets | INTEGER | yes | Packets of all senders in the window | 120 |

## window_score

| Field | Type | Required | Description | Example |
| --- | --- | --- | --- | --- |
| window_id | INTEGER, PK, FK window | yes | Window | 31 |
| sender_id | TEXT, PK, FK device | yes | Sender | 1a:00:00:00:00:01 |
| n_packets | INTEGER | yes | Packets of this sender in the window | 40 |
| n_active_subcarriers | INTEGER | yes | Subcarriers with mean amplitude >= 0.5 | 55 |
| variation_score | REAL | no | Mean std of normalised amplitude; NULL if status is not OK | 0.0812 |
| status | TEXT | yes | `OK`, `INSUFFICIENT_DATA` (< 10 packets) or `NO_SIGNAL` (no active subcarrier) | OK |

## prediction

| Field | Type | Required | Description | Example |
| --- | --- | --- | --- | --- |
| window_id | INTEGER, PK, FK window | yes | Window | 31 |
| method | TEXT, PK | yes | Method that made the decision | threshold_baseline |
| zone_score | REAL | no | Mean variation score of the OK senders | 0.0723 |
| decision | TEXT | yes | `EMPTY`, `PERSON`, `INSUFFICIENT_DATA`, `NO_SIGNAL`, `NO_DATA` | PERSON |
| ground_truth | TEXT | yes | From `session.is_person`: `EMPTY` or `PERSON` | PERSON |

## CSV input columns (one file per session)

| Column | Loaded into | Description |
| --- | --- | --- |
| host_time | packet.t_s (minus first value) | Laptop time of the packet, Unix seconds |
| seq | packet.seq | Packet counter |
| sender_mac | packet.sender_id | Sender MAC |
| rssi | packet.rssi | dBm; empty = missing |
| noise_floor | not stored | Noise level in dBm |
| channel | packet.channel | WiFi channel |
| bandwidth | not stored | 0 = 20 MHz, 1 = 40 MHz |
| local_timestamp | not stored | Receiver clock, microseconds |
| len | packet.csi_len | Declared number of CSI values; a row whose CSI has another length is rejected |
| first_word | not stored | esp-csi diagnostic field |
| label | session.label (from `manifest.csv`) | Session label |
| csi | packet.csi | CSI values |
