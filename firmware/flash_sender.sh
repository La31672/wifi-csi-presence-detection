#!/usr/bin/env bash
# Build and flash sender number N (1, 2 or 3) to the board on PORT.
# Each sender gets MAC 1a:00:00:00:00:0N. Needs ESP-IDF loaded (. ~/esp/esp-idf/export.sh).
#
#   ./firmware/flash_sender.sh 1 /dev/cu.usbmodem1101
set -euo pipefail
ID="${1:?usage: flash_sender.sh <sender number 1-3> <port>}"
PORT="${2:?usage: flash_sender.sh <sender number 1-3> <port>}"
cd "$(dirname "$0")/sender"
B="build_$ID"
mkdir -p "$B"
printf 'CONFIG_CSI_SENDER_ID=%s\n' "$ID" > "$B/sdkconfig.id"
idf.py -B "$B" -D SDKCONFIG="$B/sdkconfig" -D SDKCONFIG_DEFAULTS="sdkconfig.defaults;$B/sdkconfig.id" \
       -p "$PORT" flash
echo "Sender $ID flashed: MAC 1a:00:00:00:00:0$ID. Power it from a charger now."
