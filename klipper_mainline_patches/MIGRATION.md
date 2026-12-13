# Stock SV06 ACE → mainline Klipper, step by step

This is the whole move in the order it should be done on a stock printer. [README.md](README.md) explains the reasons behind each step; this file only says what to do.

**Status of these steps.** Every step was done on one printer between 2026-10-17 and 2026-12-05, but not in this order and not in one go: the host ran mainline with a patch and the stock MCU firmware first, then the toolhead and the main board were reflashed. Steps marked **(not re-run)** are written from the result and have never been run exactly as written. Read each step before running it.

**Thanks** to alkalint, whose [Mainline Klipper for the Sovol SV06 ACE](https://github.com/alkalint/Mainline-Klipper-for-the-Sovol-SV06-ACE) guide was the starting point: it identified the main board chip as a GD32F425, found the SWD pads on both boards and showed that the main board can be flashed with an ST-Link.

Target state:

| Part | After the move |
|---|---|
| Host (Sovol RG-4Z, RK3308, Debian 11) | Klipper `v0.14.0` (`c9559fa04`, see [BASE_COMMIT](BASE_COMMIT)), clean tree + 3 modules outside it |
| Toolhead MCU `extra_mcu` (STM32F103) | mainline `v0.14.0`, load cell via `[load_cell_probe]` |
| Main MCU `mcu` (GD32F425 / STM32F407) | mainline `v0.14.0` |
| Linux MCU `mcu rpi` (`klipper_mcu`, bed accelerometer) | rebuilt from the same tree |

Commands are run on the printer as user `sovol` unless they say "on the PC". `REPO` is this folder (`klipper_mainline_patches/`), copied to the printer or reachable from it.

## 0. What you need

- **An ST-Link** (V2 or V2-1, e.g. WeAct Mini Debugger) and 4 female–female jumper wires, for the main board. There is no proven way to flash the main board without one, and a broken main board flash can only be fixed with one ([README](README.md#main-board-flashed-2026-12-05-over-swd)).
- **On the PC:** `stlink` tools (`brew install stlink` on macOS, `apt install stlink-tools` on Linux), optionally `openocd`.
- **A kitchen scale** that reads about 1 kg, for `LOAD_CELL_CALIBRATE`.
- **About 1.2 GB free on the printer's root** only if you build the firmware yourself (step 3). The prebuilt images in `firmware/` match `BASE_COMMIT`.
- About 2–3 hours, an empty bed, and the printer within reach of the power switch.

## 1. Back up

```bash
cd ~
tar czf ~/backup_printer_data_config_$(date +%Y%m%d).tar.gz printer_data/config
cd ~/klipper
git rev-parse HEAD > ~/klipper_sovol_head.txt            # stock: 12cd1d9e8
git status --short > ~/klipper_sovol_status.txt
git diff > ~/klipper_sovol_local.diff                     # Sovol's changes to Klipper's files
```

Copy these files off the printer. Sovol's whole Klipper tree and config as shipped are also in this repo (`../sovol/klipper`, `../sovol/printer_data/config`).

The stock MCU firmware is in the repo as well: `../sovol/extra_mcu.bin` (toolhead), `firmware/stock_dumps/` (main board bootloader + application). Your own main board is dumped over SWD in step 5 before anything is written.

To keep your own copies of what is on the MCUs now (both bootloaders, or the whole toolhead flash), read them through Klipper before flashing with the temporary read-only `extras/flash_dump.py`; how to use it is in its header. It reads about 1 KiB/s, so do it while the printer is idle. **(not re-run: here it read the bootloaders and the main board application, not a full toolhead flash)**

## 2. Switch the host to mainline Klipper

Sovol's `~/klipper` is a clone of `Klipper3d/klipper` at `12cd1d9e8` with Sovol's changes on top, so it can be switched in place. On this printer it was done that way (a Moonraker "Recover" first reset it to `origin/master`). **(not re-run as one block)**

```bash
sudo systemctl stop klipper
cd ~/klipper
git remote -v                       # must be https://github.com/Klipper3d/klipper
git fetch origin --tags
git reset --hard $(cat REPO/BASE_COMMIT)
git status --short                  # Sovol's leftovers show up here as untracked files
```

Leave untracked leftovers for now; delete them once the printer works, after checking each one is not referenced by the config.

Modules outside the Klipper tree:

```bash
cp REPO/extras/temperature_mcu_safe.py REPO/extras/load_cell_tap_fallback.py REPO/extras/trsync_timeout.py ~/klipper/klippy/extras/
cat >> ~/klipper/.git/info/exclude <<'EOF'
klippy/extras/temperature_mcu_safe.py
klippy/extras/load_cell_tap_fallback.py
klippy/extras/trsync_timeout.py
EOF
~/klippy-env/bin/pip install -r ~/klipper/scripts/klippy-requirements.txt
~/klippy-env/bin/python -c "import numpy; print(numpy.__version__)"   # the load cell tap analysis needs numpy; Sovol's image has 2.0.1
```

Keep Klipper **stopped** until both MCUs are flashed (steps 4 and 5): mainline's host cannot drive the stock toolhead's load cell.

## 3. Firmware images

Use the prebuilt images:

| File | For | MD5 |
|---|---|---|
| `firmware/extra_mcu_mainline_v0.14.0.bin` | toolhead, app at `0x08005000` | `8f08f4503a5aa26894374c92f709d7b0` |
| `firmware/mainboard_mainline_v0.14.0.bin` | main board, app at `0x08008000` | `bed66be0e29dca8461a4bbc65b799ea4` |

Or build them on the printer from `firmware/*.config` as in [README → Building firmware on the printer](README.md#building-firmware-on-the-printer) (toolchain ~1.1 GB, about 5 minutes per image). If you build, also comment out the two `apt ... --purge` lines in `~/printer_data/start.sh`, or the toolchain is removed on every boot.

## 4. Flash the toolhead

The head's bootloader only listens for about 10 s after power-on, so the flash is started by udev the moment it appears. Details: [README → Flashing the toolhead](README.md#flashing-the-toolhead).

```bash
sudo ls /root/hid-flash || sudo install -m 755 REPO/../sovol/root/hid-flash /root/hid-flash   # Sovol's flasher, aarch64
mkdir -p ~/bootflash
install -m 755 REPO/bootflash/run.sh ~/bootflash/run.sh
sudo cp REPO/bootflash/bootflash.service /etc/systemd/system/
sudo cp REPO/bootflash/99-bootflash.rules /etc/udev/rules.d/
sudo systemctl daemon-reload && sudo udevadm control --reload

cp REPO/firmware/extra_mcu_mainline_v0.14.0.bin ~/bootflash/firmware.bin
touch ~/bootflash/ARMED
```

1. Switch the printer off, wait 10 s, switch it on.
2. Wait **about 3 minutes** (the flash runs at ~250 bytes/s). Do not switch off.
3. Check: `cat ~/bootflash/bootflash.log` ends with `hid-flash exit 0` and `klipper restarted`; `ARMED` was renamed to `ARMED.taken`.
4. Find the head's new USB id and put it into `MCU_ID.cfg` (step 7):
   ```bash
   ls /dev/serial/by-id/          # usb-Klipper_stm32f103xe_<id>-if00
   ```

If the log shows a failure, the bootloader is still intact: `touch ~/bootflash/ARMED` and power-cycle again.

`run.sh` restarts Klipper when it is done. Klipper will report config errors until step 7; that is expected.

## 5. Flash the main board over SWD

The main board is in the electronics box behind the right-hand upright: undo the one screw and swing the door open. Nothing else has to come apart or be disconnected.

The SWD header is a populated 2×3 pin header under the GD32F425RET6 (board RG-4Z V1.2), between the AMS1117 and the `TB` label; move the wire bundle left of the power terminals to reach it. With `DET0` below it:

```
top row (towards the chip):  VDD    GND    GND
bottom row:                  SWDIO  SWCLK  NRST
```

1. With the printer **off**, connect ST-Link `SWDIO`, `SWCLK`, `GND` and `NRST` (also called RST) to the header. **Leave VDD/3.3V unconnected**: the board is powered by its own PSU. NRST should not be needed on the main board: [alkalint's guide](https://github.com/alkalint/Mainline-Klipper-for-the-Sovol-SV06-ACE#step-3-flashing-katapult-to-the-mainboard-mcu-easy) connects only GND, SWDIO, SWCLK and 3.3V there and runs `st-flash` without `--connect-under-reset`; only his toolhead step needs NRST. **(not tried here: NRST was always connected)** Do not copy his `st-flash erase`: it wipes the whole flash including Sovol's bootloader (he replaced it with Katapult on purpose).
2. Plug the ST-Link into the PC **first**, then switch the printer on. An ST-Link without USB power holds NRST low and keeps the MCU in reset.
3. Check with a meter if unsure: top-left to top-right is about 3.3 V.
4. Stop Klipper on the printer (`run.sh` in step 4 started it again): `sudo systemctl stop klipper`.
5. On the PC:
   ```bash
   st-info --probe                                   # must find an STM32F4-class chip
   st-flash read mainboard_full_flash_512k_$(date +%Y%m%d).bin 0x08000000 0x80000   # full backup, keep it
   st-flash write firmware/mainboard_mainline_v0.14.0.bin 0x08008000                # erases sectors 2-4 only, bootloader stays
   st-flash read after_flash_512k.bin 0x08000000 0x80000
   head -c 32768 after_flash_512k.bin | md5          # bootloader, expect c51764a95ea2cc2c5ec3ec15319700cd
   dd if=after_flash_512k.bin bs=1 skip=32768 count=37048 2>/dev/null | md5   # expect bed66be0e29dca8461a4bbc65b799ea4
   st-flash reset
   ```
   (`md5` is macOS; on Linux use `md5sum`.)
6. Start Klipper **only after** `st-flash reset`: `sudo systemctl start klipper`. If Klipper talks to `ttyS1` during the bootloader's 1 s window, the bootloader stays in update mode and Klipper reports "No communication with MCU". Then stop Klipper, `st-flash reset`, start Klipper.
7. Disconnect: first the NRST wire while the ST-Link is still on USB, then the other wires, the USB cable last.

The bootloader hash above is from one printer; if yours differs, compare with your own backup from step 5 instead.

## 6. Rebuild the Linux MCU (`mcu rpi`)

The bed accelerometer runs through `klipper_mcu`, which must match the host version. **(not re-run)**

```bash
cd ~/klipper
cp config.linux.old /tmp/config.linux 2>/dev/null || { make KCONFIG_CONFIG=/tmp/config.linux menuconfig; }   # Micro-controller: Linux process
make KCONFIG_CONFIG=/tmp/config.linux OUT=/tmp/out_linux/ olddefconfig
make KCONFIG_CONFIG=/tmp/config.linux OUT=/tmp/out_linux/ -j2
sudo systemctl stop klipper-mcu
sudo install -m 755 /tmp/out_linux/klipper.elf /usr/local/bin/klipper_mcu
sudo systemctl start klipper-mcu
```

This needs only the host compiler, not the ARM toolchain. On this printer `config.linux.old` is Sovol's file left in `~/klipper`; it is excluded in `.git/info/exclude`.

## 7. Config

Start from this repo's `config/` and keep your own calibration out of it:

```bash
cd ~/printer_data/config
cp REPO/config/printer.cfg REPO/config/Macro.cfg REPO/config/fast_z_home.cfg REPO/config/load_cell_probe.cfg .
cp REPO/config/helix_macros.cfg . ; cp -r REPO/config/helixscreen .      # only if you use HelixScreen
```

Then:

1. `MCU_ID.cfg`: `[mcu extra_mcu] serial:` = the id from step 4.
2. `printer.cfg`: delete everything below `#*# <---------------------- SAVE_CONFIG` (that block is this printer's z_offset, PID, mesh, shaper and load cell calibration).
3. `load_cell_probe.cfg`: the `counts_per_gram` and `reference_tare_counts` values belong to this printer's load cell; they are replaced in step 8.
4. Remove `[include helixscreen/...]` and `[include helix_macros.cfg]` from `printer.cfg` if you do not use HelixScreen.

What differs from Sovol's config, and why, is in [README → Config changes vs Sovol stock](README.md#config-changes-vs-sovol-stock). The only change mainline strictly needs is `max_accel_to_decel` → `minimum_cruise_ratio`; the rest are fixes and improvements.

## 8. First start, calibration, checks

`FIRMWARE_RESTART`, then check in the console or `klippy.log`:

- [ ] `mcu`, `extra_mcu` and `rpi` all report `v0.14.0-0-gc9559fa04` and no version warning.
- [ ] `trsync_timeout: TRSYNC_TIMEOUT 0.025 -> 0.050 s` in `klippy.log`.
- [ ] `mcu_Temp`, `Toolhead_Temp` and the heaters read room temperature.

Calibrate, with the nozzle clean and cold unless stated:

1. `LOAD_CELL_DIAGNOSTIC`: readings change when you press the nozzle up.
2. `LOAD_CELL_CALIBRATE` with the scale under the nozzle (follow the prompts), then `SAVE_CONFIG`.
3. `LOAD_CELL_TEST_TAP` 3/3.
4. `G28`, then `PROBE_ACCURACY SAMPLES=10` at the bed centre: std dev around 0.01 mm.
5. `Z_TILT_ADJUST`, `BED_MESH_CALIBRATE`.
6. `PID_CALIBRATE HEATER=extruder TARGET=220` and `HEATER=heater_bed TARGET=60`.
7. `SHAPER_CALIBRATE` (both accelerometers).
8. **`z_offset` by a first-layer test, not by paper:** start with `z_offset: 0`, print a first-layer test, babystep until the lines are right, then add the babystep to `z_offset` (lowering the nozzle by d means `z_offset` += d). On this printer the paper test left the nozzle ~0.2 mm too high. Final value here: +0.015.
9. `SAVE_CONFIG` **with the heaters off**: a restart while the nozzle heats puts `extra_mcu` into shutdown.
10. `CLEAN_NOZZLE` once: Z homes on the bed, the nozzle is wiped at the back of the plate and on the silicone wiper, then Z homes again.

## 9. After the move

- **Updates:** Moonraker updates Klipper from `origin` like any other install. Keep the three files in `.git/info/exclude`; a Moonraker "Recover" may delete them, copy them back afterwards.
- **After a Klipper update** that changes code under `src/` (the MCU firmware), rebuild and reflash the MCUs. Host-only updates need nothing: the update to `v0.14.0-11` on 2026-12-10 touched no `src/` file and Klipper started without a warning. To check before updating: `git -C ~/klipper diff --stat HEAD origin/master -- src/` after a fetch. If it does change, rebuild and reflash: toolhead with step 4, main board with step 5 (or `hid-flash` over `ttyS1` from the running firmware, untried), `mcu rpi` with step 6.
- **Toolchain:** if you built the firmware, purge it again to free ~1.1 GB (see README).
- **Screen:** this move does not touch Sovol's screen client (`makerbase-client.service`, `~/printer_data/build/mksclient`). On this printer it is disabled and HelixScreen (installed separately with its own installer) runs instead, so whether the stock UI works on mainline has not been tested.

## 10. Going back to stock

- **Main board:** `st-flash write <your full backup from step 5> 0x08000000` (or `firmware/stock_dumps/mainboard_app_v0.12.0-267-20240821_0x08008000.bin` at `0x08008000`).
- **Toolhead:** step 4 with `../sovol/extra_mcu.bin` as `firmware.bin`.
- **Host:** `cd ~/klipper && git reset --hard 12cd1d9e8 && git apply ~/klipper_sovol_local.diff`, copy back Sovol's untracked files (`../sovol/klipper/klippy/extras/hx711.py` and others listed in `klipper_sovol_status.txt`), rebuild `mcu rpi` (step 6), restore the config backup from step 1.
- **(not re-run):** the whole way back has never been done.
