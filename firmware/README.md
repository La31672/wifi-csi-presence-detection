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
