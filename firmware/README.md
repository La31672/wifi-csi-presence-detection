# Firmware

ESP-IDF code for the boards, based on the `csi_send` and `csi_recv` examples in
[espressif/esp-csi](https://github.com/espressif/esp-csi) (Apache-2.0; the licence headers are kept).

- `sender/`: broadcasts ESP-NOW packets on channel 11 (40 MHz). **Changed:** each sender has its
  own MAC address `1a:00:00:00:00:0N` (N = sender number, set at build time) and sends
  30 packets/s by default instead of 100.
- `receiver/`: captures CSI and prints one `CSI_DATA` line per packet. **Changed:** accepts all
  senders `1a:00:00:00:00:00` to `…:09` instead of only `…:00`, and no longer prints a
  `compensate_gain` log line for every packet (it doubled the serial traffic and split lines).

Every change is marked with a "Changed for this project" comment in `main/app_main.c`.

## Flashing my firmware (3 senders + 1 receiver)

```bash
. ~/esp/esp-idf/export.sh            # once per Terminal window
cd ~/wifi-csi-presence-detection

./firmware/flash_sender.sh 1 /dev/cu.usbmodem1101    # board 1 -> 1a:00:00:00:00:01
./firmware/flash_sender.sh 2 /dev/cu.usbmodem1101    # board 2 -> 1a:00:00:00:00:02
./firmware/flash_sender.sh 3 /dev/cu.usbmodem1101    # board 3 -> 1a:00:00:00:00:03
./firmware/flash_receiver.sh /dev/cu.usbmodem1101    # board 4, opens the monitor (exit: Ctrl+])
```

Check the port with `ls /dev/cu.*` each time. After flashing, unplug each sender and power it
from a charger; if a board shows `waiting for download`, press RST once.

## Setup on macOS (what I used)

ESP-IDF v5.3.2 (`release/v5.5` branch), command-line install, ESP32-S3 target only.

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
