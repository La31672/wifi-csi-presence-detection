# Firmware

ESP-IDF code for the boards, starting from the `csi_send` and `csi_recv` examples in
[espressif/esp-csi](https://github.com/espressif/esp-csi).

- `sender/`: broadcasts ESP-NOW packets at a fixed rate (start: ~30 packets/s) on one channel.
  Each of the 3 senders gets its own MAC address so the receiver can tell them apart.
- `receiver/`: captures CSI from all three senders (filtered by MAC address) and prints one line
  per packet over the native USB port.

Planned changes to the examples:

1. Give each sender a unique MAC address.
2. Make the receiver accept all three sender MAC addresses.
3. Keep the example's ESP-NOW rate (802.11n MCS0) and channel the same on all boards.

## Setup on macOS (what I used)

ESP-IDF v5.5 (`release/v5.5` branch), command-line install, ESP32-S3 target only.

```bash
# 1. Apple command-line tools
xcode-select --install

# 2. Build tools
brew install cmake ninja dfu-util python3

# 3. ESP-IDF
mkdir -p ~/esp && cd ~/esp
git clone -b release/v5.5 --recursive https://github.com/espressif/esp-idf.git
cd esp-idf && ./install.sh esp32s3
```

Load ESP-IDF in every new Terminal window (note the dot and space):

```bash
. ~/esp/esp-idf/export.sh
idf.py --version
```

## Building the esp-csi examples

```bash
cd ~/esp
git clone --recursive https://github.com/espressif/esp-csi.git

cd ~/esp/esp-csi/examples/get-started/csi_send
idf.py set-target esp32s3
idf.py build

cd ~/esp/esp-csi/examples/get-started/csi_recv
idf.py set-target esp32s3
idf.py build
```

## Flashing

```bash
ls /dev/cu.usb*                                  # find the board's port
idf.py -p /dev/cu.usbmodemXXXX flash             # sender (from csi_send)
idf.py -p /dev/cu.usbmodemXXXX flash monitor     # receiver (from csi_recv); exit with Ctrl+]
```

The receiver prints one `CSI_DATA` line per received packet.
