#!/bin/bash
# Flash ~/bootflash/firmware.bin into the toolhead as soon as its bootloader (0483:5740) appears.
# Started by udev (99-bootflash.rules -> bootflash.service). Runs only when ~/bootflash/ARMED exists.
D=/home/sovol/bootflash; LOG=$D/bootflash.log; FW=$D/firmware.bin
up() { cut -d" " -f1 /proc/uptime; }
log() { echo "$(up) $*" >> $LOG; }
exec 9>$D/.lock; flock -n 9 || exit 0            # never two flashers at once
mv $D/ARMED $D/ARMED.taken 2>/dev/null || exit 0  # one shot: disarm before doing anything
acm=""
for i in $(seq 1 100); do                          # up to 5 s for the tty node
  for t in /dev/ttyACM*; do
    [ -e "$t" ] || continue
    udevadm info -q property -n "$t" 2>/dev/null | grep -q "ID_MODEL_ID=5740" && { acm=$(basename $t); break 2; }
  done
  sleep 0.05
done
[ -z "$acm" ] && { log "bootloader tty not found"; exit 0; }
log "bootloader on $acm, starting hid-flash (fw md5 $(md5sum $FW | cut -d" " -f1))"
timeout 420 /root/hid-flash $FW "$acm" > $D/hid-flash.out 2>&1
rc=$?; log "hid-flash exit $rc, $(grep "^Has sent" $D/hid-flash.out | tail -1)"
for i in $(seq 1 100); do ls /dev/serial/by-id/usb-Klipper_* >/dev/null 2>&1 && break; sleep 0.2; done
log "devices: $(ls /dev/serial/by-id/ 2>/dev/null)"
systemctl restart klipper; log "klipper restarted"
