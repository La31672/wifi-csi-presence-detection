#!/usr/bin/env bash
# Build and flash the receiver to the board on PORT, then open the monitor (exit: Ctrl+]).
# Needs ESP-IDF loaded (. ~/esp/esp-idf/export.sh).
#
#   ./firmware/flash_receiver.sh /dev/cu.usbmodem1101
set -euo pipefail
PORT="${1:?usage: flash_receiver.sh <port>}"
cd "$(dirname "$0")/receiver"
idf.py -p "$PORT" flash monitor
