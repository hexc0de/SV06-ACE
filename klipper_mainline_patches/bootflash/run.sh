#!/bin/bash
# One-shot: flash ~/bootflash/firmware.bin into the toolhead in the power-on bootloader window.
LOG=/home/sovol/bootflash/bootflash.log
up() { cut -d" " -f1 /proc/uptime; }
log() { echo "$(up) $*" >> $LOG; }
systemctl disable bootflash.service   # never run twice, even if this boot goes wrong
log "start, firmware md5 $(md5sum /home/sovol/bootflash/firmware.bin | cut -d" " -f1)"
dev=""
while [ "$(up | cut -d. -f1)" -lt 20 ]; do
  dev=$(ls /dev/serial/by-id/usb-STMicroelectronics_STM32_Virtual_ComPort* 2>/dev/null | head -1)
  [ -n "$dev" ] && break
  ls /dev/serial/by-id/usb-Klipper_* >/dev/null 2>&1 && { log "app already running, window missed"; exit 0; }
  sleep 0.05
done
[ -z "$dev" ] && { log "no bootloader device"; exit 0; }
acm=$(basename "$(readlink -f "$dev")")
log "bootloader $dev -> $acm"
sleep 0.5
timeout 420 /root/hid-flash /home/sovol/bootflash/firmware.bin "$acm" > /home/sovol/bootflash/hid-flash.out 2>&1
log "hid-flash exit $?"
for i in $(seq 1 75); do
  ls /dev/serial/by-id/usb-Klipper_* >/dev/null 2>&1 && { log "klipper app appeared: $(ls /dev/serial/by-id/)"; sleep 1; systemctl restart klipper; log "klipper restarted"; exit 0; }
  sleep 0.2
done
log "app did not appear within 15 s; devices: $(ls /dev/serial/by-id/)"; exit 1
