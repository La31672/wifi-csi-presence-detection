# Logger

`csi_logger.py` reads the receiver over USB and writes one CSV file per recording
session to `data/raw/<date>_<label>_<nr>.csv` (it never overwrites a file).

```bash
pip install -r requirements.txt

# 2 minutes of an empty room
python logger/csi_logger.py --port /dev/cu.usbmodem1101 --label empty --seconds 120

# a person in the zone, stop with Ctrl+C
python logger/csi_logger.py --port /dev/cu.usbmodem1101 --label person

# only keep my three senders
python logger/csi_logger.py --port /dev/cu.usbmodem1101 --label empty \
    --allow-mac 1a:00:00:00:00:01 --allow-mac 1a:00:00:00:00:02 --allow-mac 1a:00:00:00:00:03

# convert a saved idf.py monitor log
python logger/csi_logger.py --from-file monitor_log.txt --label empty
```

Every 5 seconds it prints the packet rate per sender, so dropped packets are visible.
Close `idf.py monitor` first: only one program can use the port.

## Input

The receiver (esp-csi `csi_recv`) prints one line per packet:
`CSI_DATA,<id>,<mac>,<rssi>,...,<len>,<first_word>,"[b0,b1,...]"`.
Lines cut short on the serial link (fewer bytes than `len`) are skipped.

## CSV format

| Column | Meaning |
| --- | --- |
| `host_time` | Laptop time when the line arrived (Unix seconds) |
| `seq` | Packet counter from the receiver |
| `sender_mac` | Which sender the packet came from |
| `rssi` | Received signal strength (dBm) |
| `noise_floor` | Noise floor (dBm) |
| `channel`, `bandwidth` | WiFi channel; bandwidth 1 = 40 MHz (HT40), 0 = 20 MHz |
| `local_timestamp` | Receiver clock in microseconds (used for timing) |
| `len` | Number of CSI bytes |
| `first_word` | 1 if the first 4 CSI bytes are invalid |
| `label` | `empty` or `person` (later: zone name) |
| `csi` | Raw CSI bytes, space separated: imaginary, real, imaginary, real, ... per subcarrier |
