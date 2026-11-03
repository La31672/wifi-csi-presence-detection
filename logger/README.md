# Logger

Python script that reads the receiver over USB and writes one CSV file per recording session.

## CSV format

| Column | Meaning |
| --- | --- |
| `time` | Timestamp of the packet |
| `sender_mac` | Which of the 3 senders the packet came from |
| `rssi` | Received signal strength (dBm) |
| `csi` | CSI values: imaginary and real part per subcarrier |
| `label` | `empty` or `person` (later: zone name) |

Requirements: `pip install pyserial`
