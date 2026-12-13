# SV06 ACE on mainline Klipper

This folder documents how a Sovol SV06 ACE runs on **mainline Klipper** instead of Sovol's fork.
Everything here was set up and tested on one printer. It is a community fork of the official repo, not supported by Sovol.

**Step-by-step guide for a stock printer: [MIGRATION.md](MIGRATION.md).** This file is the reference behind it.

| Part | Version |
|---|---|
| Host (RK3308, Sovol RG-4Z board, Debian 11, Python 3.9) | Klipper `v0.14.0-11` (`716ec7c2d`) since 2026-12-10, updated by Moonraker from `v0.14.0` (`c9559fa04`, clean tree since 2026-12-03), plus three out-of-tree modules |
| Linux MCU `mcu rpi` (`klipper_mcu`, bed accelerometer) | `v0.14.0-0-gc9559fa04`, rebuilt 2026-12-03 |
| Main MCU `mcu` (GD32F425, STM32F407 clone) | **mainline** `v0.14.0` since 2026-12-05 (`firmware/mainboard_mainline_v0.14.0.bin`), flashed over SWD |
| Toolhead MCU `extra_mcu` (STM32F103) | **mainline** `v0.14.0` since 2026-12-02 (`firmware/extra_mcu_mainline_v0.14.0.bin`), load cell via mainline `[load_cell_probe]` |

All three MCUs run `v0.14.0`. On 2026-12-10 Moonraker updated the host to `v0.14.0-11` (and Moonraker to `v0.11.0-11`); those 11 Klipper commits change host code only (nothing under `src/`), so the MCU firmware was not rebuilt. Klipper starts without a warning (`configfile.warnings` is empty) and the three out-of-tree modules survived the update. (Until 2026-12-05 the main board ran Sovol's `v0.12.0-267` with the mainline host; that worked, with a harmless version warning.)

What works: load cell probing (homing, `PROBE_CALIBRATE`, bed mesh, `Z_TILT_ADJUST`), both LIS2DW accelerometers (input shaper), MCU temperature sensors, HelixScreen, Mainsail.

## Toolhead on mainline firmware (2026-12-02)

The toolhead used to run Sovol's firmware, whose load cell logic is a closed library (`sovol/klipper/src/libdev_hx711.a`, driven by `extras/hx711.py` + `[smart_effector]` through a PB5 → PB6 trigger loop). It now runs plain mainline 0.14 and uses mainline's own `[load_cell_probe]` with the HX711 (DOUT PB15, SCLK PB13, 80 SPS).

- **Firmware:** `firmware/extra_mcu_mainline_v0.14.0.bin`, built from `firmware/extra_mcu_mainline.config`: STM32F103, 8 MHz crystal, USB on PA11/PA12, **20 KiB bootloader** (app at `0x08005000`; the stock image sets `SCB->VTOR = 0x08005000`), `INITIAL_PINS = !PB0,!PA6` (Sovol's firmware also pulls these fan pins low at boot: per the toolhead pinout in `../Motherboard/Extra.pdf`, PB0 is the part cooling fan FAN3 and PA6 the PWM of the unused 4-pin FAN1 header, which is PA6 · PA1 (tach) · 24V · GND). Since 2026-12-03 it is built on the printer (see "Building firmware on the printer"): 37 080 bytes, version `v0.14.0-0-gc9559fa04`, about 8 KB left in a 64 KiB layout. The first image, built on a Mac with GCC 15.2, was 43 840 bytes.
- **Config:** `config/load_cell_probe.cfg`, included from `printer.cfg`. The old `[hx711]` / `[smart_effector]` sections are kept in `printer.cfg` commented with `#LC#`.
- **Calibration:** `LOAD_CELL_CALIBRATE` with a kitchen scale under the nozzle (1174 g): `counts_per_gram` 207.53, `reference_tare_counts` 898889, `sensor_orientation: inverted` (counts drop under load). The tare sits about 10.7 % off centre; that is mechanical preload and only costs a little range.
- **Result:** `LOAD_CELL_TEST_TAP` 3/3, `PROBE_ACCURACY` 10 samples at bed centre with a cold nozzle: std dev 0.0075 mm, range 0.020 mm. `z_offset` from `PROBE_CALIBRATE` on paper (nozzle 140 °C, bed 60 °C) was -0.220, and the first layer printed far too high and came off. A first-layer test with live babystepping settled at -0.150 on top of -0.145, so **`z_offset` = +0.005** (2026-12-03). With this probe the paper test leaves the nozzle about 0.2 mm too high; calibrate with a first-layer test instead (lowering the nozzle by d means `z_offset` += d). On the old (worn, grooved) side of the PEI sheet the bed measured as a bowl, centre about 0.15 mm below the edges; after flipping the sheet to its unused textured side the 7×7 mesh spans only 0.096 mm, so most of that was the sheet. The mesh is now `probe_count: 7,7` (was 5,5). The +0.005 offset was confirmed on the new side with a 9-pad first-layer test: all pads good except a slightly over-squished front-left corner, which lies outside the mesh (`mesh_min` 10,10). Later the same day a Benchy came off the bed near the end of the print, so the nozzle went 0.01 mm lower: **`z_offset` = +0.015**. `TRIGGER_FORCE` 30/75/150 g changes the probed height by at most ~0.015 mm, so the bed does not flex under the probe.
- **Heaters and `SAVE_CONFIG`:** running `SAVE_CONFIG` (or `RESTART`) while the nozzle is heating puts `extra_mcu` into shutdown, because its heater stops getting updates; `FIRMWARE_RESTART` clears it. With mainline on the head, `FIRMWARE_RESTART` comes back cleanly; it no longer leaves the head stuck in the bootloader as the stock firmware did.
- **Tap fit failures (`Insufficient ascent samples ... for piecewise fit`):** the 0.14 tap analysis fits the force curve while the nozzle lifts off and needs at least 3 samples on each side of the contact. It failed when Z was homed with a hot nozzle on the rear edge of the plate (stock `CLEAN_NOZZLE` homes at X110 Y222 at 200 °C) and when a blob of PLA hung on the nozzle. `CLEAN_NOZZLE` in `config/Macro.cfg` now homes Z on the bed centre before heating. The rear edge is 0.07…0.16 mm above the bed centre, so the stock Z-0.3 rub there became Z-0.16 to keep the stock depth (2026-12-13). Earlier versions of these notes took that edge for the silicone wiper; the wiper is at the back left, X20-60. `lift_speed` is 5 since 2026-12-12: with a clean nozzle on the bed (20 taps per speed, no failed fits) the spread was 0.010 mm at 10 mm/s, 0.005 at 5 and 0.003 at 3, in about the same time, and the HX711 at 80 SPS gets twice as many samples per mm as at 10. The contact reads about 0.01 mm lower at 5 than at 10 (0.04 mm lower at 3), so check the first layer after changing it. An earlier try at 5 looked worse, but that was with plastic on the nozzle. Keep the nozzle clean before probing.

### Flashing the toolhead

The Makerbase bootloader on the head only talks to `hid-flash` in its **power-on window** (about 10 s after power is applied, longer while commands keep coming). After a software reset (`FIRMWARE_RESTART`), which is what Sovol's `extra_mcu_update.sh` relies on, the bootloader shows up as `STM32_Virtual_ComPort` but never answers and stays there until the next power cycle.

**Timing matters.** The window runs from about 1.2 s to 10.9 s after power-on; the first command has to arrive well inside it. Flashes that started `hid-flash` at ~7.5–8.7 s worked. Two that started at ~9.4 s failed: once the bootloader answered and then dropped off USB after the first 1 KB page, once it never answered and hung until the next power cycle. In both cases the head was left without a working firmware but the bootloader stayed intact, and the next flash fixed it.

So the flash is started by udev the moment the bootloader's USB device appears, and only when armed (`bootflash/`):

1. Install once: `run.sh` to `~/bootflash/`, `bootflash.service` to `/etc/systemd/system/`, `99-bootflash.rules` to `/etc/udev/rules.d/`, then `sudo systemctl daemon-reload && sudo udevadm control --reload`.
2. To flash: copy the image to `~/bootflash/firmware.bin` and `touch ~/bootflash/ARMED`.
3. Power-cycle the printer. When the bootloader (`0483:5740`) shows up, udev starts `bootflash.service`. `run.sh` renames `ARMED` to `ARMED.taken` first (so it runs once), finds the bootloader's `ttyACM`, runs `/root/hid-flash firmware.bin ttyACMx`, waits for the Klipper USB device and restarts Klipper. Logs: `~/bootflash/bootflash.log`, `~/bootflash/hid-flash.out`.
4. Flashing takes about 2.5 minutes (~250 bytes/s). Klipper reports `extra_mcu: Unable to connect` until it is done. Do not switch off during that time.

History: the first version was a service in `sysinit.target`. As a `oneshot` it held up the whole boot (and Wi-Fi failed to come up); as `Type=simple` it started too late on a slow boot, which caused the two failures above.

To go back to stock: flash `sovol/extra_mcu.bin` the same way, restore the `#LC#` sections and remove the `load_cell_probe.cfg` include and the `[load_cell_probe]` autosave entries.

## Building firmware on the printer

Debian 11's ARM toolchain works and gives smaller images than GCC 15.2 (head 37 080 vs 43 840 bytes, main board 37 048 vs 44 040):

```bash
sudo apt-get install --no-install-recommends gcc-arm-none-eabi libnewlib-arm-none-eabi   # GCC 8.3.1, ~0.8 GB
sudo apt-get install --reinstall binutils-arm-none-eabi   # Sovol's image had the package registered but its files deleted
sudo apt-get clean
```

Sovol's `~/printer_data/start.sh` purges `gcc-arm-none-eabi` and `libnewlib-arm-none-eabi` on every boot; on this printer those two `nohup` lines are commented out.

The toolchain takes about 1.1 GB of the 7.1 GB root, so it is **not kept installed**: after both boards were flashed it was purged again (2026-12-05, together with `binutils-arm-none-eabi` and `libnewlib-dev`; the free space went from 0.7 to 2.0 GB). Install it with the commands above before the next build. Since `binutils-arm-none-eabi` is now purged properly, a plain install brings its files back.

Build out of tree so the Klipper checkout stays clean (about 5 minutes each with `-j2`):

```bash
cd ~/klipper
cp /path/to/firmware/extra_mcu_mainline.config /tmp/head.config
make KCONFIG_CONFIG=/tmp/head.config OUT=/tmp/out_head/ olddefconfig
make KCONFIG_CONFIG=/tmp/head.config OUT=/tmp/out_head/ -j2
# main board: the same with firmware/mainboard_mainline.config and OUT=/tmp/out_mb/
```

## Main board (flashed 2026-12-05 over SWD)

- **Chip:** GD32F425, an STM32F407 clone (per [alkalint's guide](https://github.com/alkalint/Mainline-Klipper-for-the-Sovol-SV06-ACE)). 8 MHz crystal: the stock firmware programs `RCC->PLLCFGR = 0x07402a04`.
- **Bootloader:** Makerbase UART bootloader on USART1 (`/dev/ttyS1`), application at `0x08008000` (32 KiB). It is **not Katapult**, whatever Sovol support says: it has no Katapult signature, so Klipper's serial bootloader request is ignored. It contains the text commands `bootloader`, `start`, `ok1`, `ok2`, `ok`, `finish` and speaks the same `hid-flash` protocol as the toolhead.
- **Entry:** after a reset the bootloader waits about 1 s before jumping to the application. Sending Klipper's `reset` command to the running firmware and opening `ttyS1` at 115200 right away works: the `hid-flash` "basic" command was answered 20 ms after the reset (`a5 00 00 02 01 01 6f ba`), and without further commands the board went back to Klipper. That is presumably what Sovol's `/root/mcu_update.sh` (`hid-flash klipper.bin ttyS1`) relies on.
- **Risk:** the 1 s window is only reachable from a running firmware. A firmware that does not start, or a flash that breaks off, can only be recovered over SWD (pads next to the MCU: VDD, GND, SWDIO, SWCLK, RST) with an ST-Link. Do not flash the main board without one at hand.
- **Flashed 2026-12-05** with an ST-Link (WeAct Mini Debugger, ST-Link/V2-1) from a Mac: `st-flash write firmware/mainboard_mainline_v0.14.0.bin 0x08008000` erased sectors 2–4 only, the bootloader stayed. Read back: bootloader and application match byte for byte. Klipper reports `mcu` `v0.14.0-0-gc9559fa04`, 168 MHz, no retransmits.
- **SWD header:** board RG-4Z V1.2 has a populated 2×3 pin header under the GD32F425RET6, between the AMS1117 and the `TB` label (reach it by moving the wire bundle left of the power terminals). With `DET0` below it: top row (towards the chip) `VDD · GND · GND`, bottom row `SWDIO · SWCLK · NRST`. Check with a meter first (top-left to top-right ≈ 3.3 V). Leave VDD unconnected and power the board from its own PSU.
- **SWD side effects:** an ST-Link without USB power holds NRST low, so the MCU stays in reset and Klipper shuts down; plug the ST-Link into USB first or expect that. After a reset over SWD, stop Klipper first: if Klipper talks to `ttyS1` during the bootloader's 1 s window, the bootloader stays in update mode (PC around `0x080026ae`) and Klipper reports "No communication with MCU". Working order: `systemctl stop klipper` → `st-flash reset` → start Klipper.
- **Firmware:** `firmware/mainboard_mainline_v0.14.0.bin` (37 048 bytes, built on the printer, `v0.14.0-0-gc9559fa04`) from `firmware/mainboard_mainline.config`: F407, 8 MHz, 32 KiB bootloader, USART1 PA10/PA9, 250000. Checked against the stock image: same stack pointer, VTOR value, PLL setting, serial pins and baud.

### Stock dumps (`firmware/stock_dumps/`)

Read 2026-12-03 through Klipper's `debug_read` command with the temporary read-only `FLASH_DUMP` command (`extras/flash_dump.py`, removed from the printer afterwards):

| File | What | MD5 |
|---|---|---|
| `bl_mainboard_0x08000000_32k.bin` | Main board bootloader area (10.6 KiB used) | `c51764a95ea2cc2c5ec3ec15319700cd` |
| `bl_toolhead_0x08000000_20k.bin` | Toolhead bootloader area (14 KiB used, USB `0483:5740`) | `1a06cd4b40242b50d1380df52a283408` |
| `mainboard_app_v0.12.0-267-20240821_0x08008000.bin` | The main board firmware as installed (`v0.12.0-267-…-20240821_114929`), newer than `sovol/klipper.bin` | `2d74f8a46b149451030dfd6f59a84bc9` |
| `mainboard_full_flash_512k_swd_20261205.bin` | Whole main board flash (512 KiB) read over SWD just before the mainline flash; its first 32 KiB and the application match the two files above, the rest is erased | `9e5a6b903dd54e7bf1f9b7d7f79070a0` |

With these and an ST-Link both MCUs can be put back to their factory state.

## Files

| Path | What it is |
|---|---|
| `BASE_COMMIT` | Mainline Klipper commit the move and the prebuilt firmware are based on (`v0.14.0`). The printer's host has since been updated by Moonraker, see the version table at the top. |
| `extras/temperature_mcu_safe.py` | Sensor type `temperature_mcu_safe` for the main board MCU temperature (see below). Goes to `klippy/extras/`. |
| `extras/load_cell_tap_fallback.py` | `G28` survives a dirty nozzle: falls back to the raw load cell trigger point when the tap fit fails (see "Dirty nozzle" below). Goes to `klippy/extras/`. |
| `extras/trsync_timeout.py` | `[trsync_timeout]`: raises `mcu.TRSYNC_TIMEOUT` from 25 to 50 ms at startup, without changing Klipper's files (see the `mcu.py` row below). Goes to `klippy/extras/`. |
| `extras/flash_dump.py` | **Temporary, not installed.** `[flash_dump]` adds `FLASH_DUMP MCU= ADDR= SIZE= FILE=`, a read-only dump of MCU memory over `debug_read` (about 1 KiB/s). Made the files in "Stock dumps" above; install, dump, remove. |
| `sv06ace-mainline.patch` | **Only for the stock toolhead firmware.** The patch the host needed while the head ran Sovol's firmware (until 2026-12-02). Not applied now. |
| `extras/hx711.py` | **Only for the stock toolhead firmware.** Sovol's (Makerbase) HX711 load cell driver from `sovol/klipper`. One line differs: the unused `BulkDataQueue` is commented out because that API does not exist in mainline. |
| `extras/gcode_shell_command.py` | Not used by the current config. Same as `sovol/kiauh/resources/gcode_shell_command.py` |
| `extras/calibrate_shaper_config.py` | Not used by the current config. Sovol's `SAVE_INPUT_SHAPER` command |
| `kinematics/limited_cartesian.py` | **Not used** (dropped 2026-12-03, see "Per-axis acceleration"). Per-axis acceleration limits copied unchanged from Kalico (`KalicoCrew/kalico` @ `122c70c8`); it does work on mainline as is. |
| `config/` | Live printer config: `printer.cfg`, `Macro.cfg`, `fast_z_home.cfg`, `load_cell_probe.cfg`, `MCU_ID.cfg`, HelixScreen includes |
| `firmware/` | Mainline toolhead firmware and the `.config` it was built from |
| `bootflash/` | udev rule + service + script that flash the toolhead in the bootloader's power-on window, once, when `~/bootflash/ARMED` exists |

The `SAVE_CONFIG` block at the end of `config/printer.cfg` (z_offset, PID, bed mesh, input shaper) belongs to this printer. Recalibrate on yours.

## Klipper tree: clean since 2026-12-03

With the toolhead on mainline firmware the host needs no changes to Klipper's own files. `git describe` on the printer gives `v0.14.0` without `-dirty`, so Moonraker's update manager can update Klipper normally. What happened to each hunk of the old patch:

| Hunk | Now |
|---|---|
| `lis2dw.py` | Dropped. Both accelerometers run mainline firmware (head and `mcu rpi`) and speak the new `config_lis2dw` form. |
| `smart_effector.py` | Dropped. `[smart_effector]` is replaced by `[load_cell_probe]`. |
| `mcu.py` (`TRSYNC_TIMEOUT` 50 ms) | Dropped on 2026-12-03: with the default 25 ms, 4 × `G28`, `PROBE_ACCURACY` 15 samples (std dev 0.008 mm) and a full bed mesh passed. Brought back on 2026-12-05 as `extras/trsync_timeout.py` (`[trsync_timeout]` in `load_cell_probe.cfg`): a print was cancelled in START_PRINT by "Communication timeout during homing" on a `BED_MESH_CALIBRATE` touch. The comms were clean (no retransmits); klippy.log showed a host stall `Reactor ... busy for 0.066` at that moment, and stalls of 50–75 ms show up hundreds of times a day. |
| `temperature_mcu.py` | Moved out of the tree into `extras/temperature_mcu_safe.py`. Without it Klipper stops at connect with `float division by zero`: the STM32F407's factory calibration reads back identical. Setting `sensor_temperature1/adc1` in the config does not help, because mainline reads the factory values first. |

Out-of-tree files on the printer: `klippy/extras/temperature_mcu_safe.py`, `klippy/extras/load_cell_tap_fallback.py`, `klippy/extras/trsync_timeout.py` and the linux MCU build config `config.linux.old`. They are listed in `~/klipper/.git/info/exclude`, so `git status` stays empty. A git pull keeps them, but copy them back after a Moonraker "Recover".

`mcu rpi` (the linux MCU process `klipper_mcu` that drives the bed LIS2DW on `spidev1.0`) was rebuilt from the clean tree on 2026-12-03 and reports `v0.14.0-0-gc9559fa04`. To rebuild it after an update: `make KCONFIG_CONFIG=/tmp/config.linux OUT=/tmp/out_linux/` with `config.linux.old` copied to `/tmp/config.linux`, then `sudo systemctl stop klipper-mcu`, `sudo install -m 755 /tmp/out_linux/klipper.elf /usr/local/bin/klipper_mcu`, `sudo systemctl start klipper-mcu`, `FIRMWARE_RESTART`.

### The old patch (stock toolhead firmware only)

- **`lis2dw.py`**: the stock MCU firmware only knows the old `config_lis2dw oid=%c spi_oid=%c` command. The patch checks which form the MCU advertises and sends that one, so the accelerometers work without reflashing.
- **`temperature_mcu.py`**: if the STM32F4 factory calibration values read back identical, mainline divides by zero. The patch then falls back to fixed typical constants.
- **`mcu.py`**: `TRSYNC_TIMEOUT` 25 ms → 50 ms. Z homing spans two MCUs: the load cell triggers on the toolhead MCU (USB), the Z steppers run on the main MCU (UART). A longer timeout is the usual fix for "Communication timeout during homing" in such setups. The original reason for this hunk was not recorded.
- **`smart_effector.py`**: Sovol drives the load cell through mainline's `[smart_effector]` probe. Its trigger output goes to `extra_mcu:PB6`, and HX711 tare happens in Klipper.
  - Before each probe, the patch waits for the toolhead to stop (`wait_moves`), tares the HX711 and pauses for `hx711_settle_time`. After the probe, the HX711 is stopped.
  - Sovol's code slept a fixed 1.0 s after taring. Now the pause is set by `hx711_settle_time` in the config and by `SET_SMART_EFFECTOR SETTLE_TIME=`.

## Installing the host part

The full move, including both MCUs, is in [MIGRATION.md](MIGRATION.md). The block below is the host part as first reconstructed; on this printer the existing `~/klipper` was switched in place instead of cloned (see MIGRATION.md step 2). It has not been re-run on a fresh printer.

```bash
cd ~
mv klipper klipper.sovol                      # keep Sovol's fork for rollback
git clone https://github.com/Klipper3d/klipper.git
cd klipper
git checkout $(cat /path/to/klipper_mainline_patches/BASE_COMMIT)
cp /path/to/klipper_mainline_patches/extras/temperature_mcu_safe.py klippy/extras/
cp /path/to/klipper_mainline_patches/extras/load_cell_tap_fallback.py klippy/extras/
cp /path/to/klipper_mainline_patches/extras/trsync_timeout.py klippy/extras/
echo "klippy/extras/temperature_mcu_safe.py" >> .git/info/exclude
echo "klippy/extras/load_cell_tap_fallback.py" >> .git/info/exclude
echo "klippy/extras/trsync_timeout.py" >> .git/info/exclude
~/klippy-env/bin/pip install -r scripts/klippy-requirements.txt
sudo systemctl restart klipper
```

This assumes the toolhead already runs mainline firmware (see "Flashing the toolhead"). With the stock head firmware you also need `git apply sv06ace-mainline.patch`, `extras/hx711.py` and the `#LC#` sections of `printer.cfg` instead of `load_cell_probe.cfg`.

Then go through `config/printer.cfg` and `config/Macro.cfg`. The config changes are listed in the next section.

A Moonraker "Recover" (hard reset) may remove the out-of-tree files; copy them back afterwards.

To roll back (if you kept Sovol's tree as above): stop Klipper, `mv ~/klipper ~/klipper.mainline && mv ~/klipper.sovol ~/klipper`, put Sovol's `printer.cfg` / `Macro.cfg` back (`sovol/printer_data/config/` in this repo), and start Klipper again.

### Stock MCU firmware (for going back after a reflash)

Before the move both MCUs ran Sovol's builds of their Klipper fork `v0.12.0-267-g12cd1d9e`; these files put them back. None of Sovol's OTA packages (11 to 19, the last one built 2024-11-28) touch the main board. OTA 16 added the toolhead firmware and its flash script, and OTA 19 ships the same file again.

| File | What | Version (from the embedded data dictionary) | MD5 |
|---|---|---|---|
| `sovol/extra_mcu.bin` | Toolhead STM32F103. Identical to `~/extra_mcu.bin` on the printer and to the firmware the head ran before 2026-12-02. | `v0.12.0-267-g12cd1d9e-dirty-20240831_120341-fly-vm` | `7c2226e1467d01fdad569e4addf02929` |
| `sovol/klipper.bin` | Main board STM32F407, from Sovol's first commit. **Older than the firmware on this board** (`…-20240821_114929-fly-vm`), which is in no OTA. | `v0.12.0-267-g12cd1d9e-dirty-20240802_141732-fly-vm` | `a28d6b48217b89980882a3bced3c939e` |
| `sovol/root/hid-flash` | Sovol's HID bootloader flasher (aarch64), copied from `/root/hid-flash` | — | `8b19c3a99b11f09bbebf4b22b5599109` |
| `sovol/root/extra_mcu_update.sh` | Sovol's toolhead flash script (`/root/extra_mcu_update.sh`): stops Klipper, waits for the STM32 HID bootloader, runs `hid-flash ~/extra_mcu.bin ttyACM*`, starts Klipper | — | `c7820e128e0cb3603c42eea10463fc14` |

The script expects the head to be in its bootloader already. Sovol's screen client puts it there; doing that by hand has not been tried.

## Config changes vs Sovol stock

### Required for mainline

- `[printer]`: `max_accel_to_decel` → `minimum_cruise_ratio: 0.5` (the old option is gone in mainline).

### Per-axis acceleration (tried 2026-12-02, dropped 2026-12-03)

- Tried `kinematics: limited_cartesian` (from Kalico) with `max_x_accel: 7700` (head) and `max_y_accel: 3400` (bed), the `SHAPER_CALIBRATE` suggestions for MZV at 51.0 Hz (X) and 34.4 Hz (Y).
- Result on an Orca calibration cube (outer walls 6000 mm/s² at 200 mm/s): the vertical edges came out rippled and uneven. Same G-code with the limits lifted (`SET_KINEMATICS_LIMIT X_ACCEL=20000 Y_ACCEL=20000`) and then on plain `cartesian`: clearly cleaner edges, the two indistinguishable. At every corner X ran at 6000 and Y at 3400, so the toolhead braked and accelerated differently around the corner and pressure advance (tuned at one acceleration) over- or under-shot.
- Back on `kinematics: cartesian`. Limit wall accelerations in the slicer instead (e.g. outer walls ~3500–4000, infill/travel higher); that keeps Y ringing down without changing the acceleration in the middle of a corner.
- If it is ever tried again: lift the limits before `SHAPER_CALIBRATE`, or the Y sweep is capped below what `resonance_tester` asks for.
- `END_PRINT` / `CANCEL_PRINT`: `SET_GCODE_OFFSET Z=0 MOVE=1` → `SET_GCODE_OFFSET Z=0`.
  - Mainline clears homing on `M84`. When a babystep was active, the offset move ran after `M84` and failed with "Must home axis first", and the print was marked *cancelled*.
  - With babystep at 0 the move has zero length and is skipped, so this shows up only after Z was adjusted during the print.

### Load cell probing (tuned 2026-11-14)

`[smart_effector]` changes:

| Option | Stock | Now | Why |
|---|---|---|---|
| `recovery_time` | 0.8 | 0.1 | the settle pause now comes after the tare |
| `hx711_settle_time` | — (hard-coded 1.0 s) | 0.15 | new option from the patch |
| `lift_speed` | = speed (3) | 10 | |
| `probe_accel` | 10 | 50 | |
| `sample_retract_dist` | 2.0 | 1.0 | |
| `speed` | 3 | 3 | 5 was tested: worse repeatability, more overshoot |

Results:
- 10 probes take 16.6 s instead of 32.3 s.
- `PROBE_ACCURACY` standard deviation is 0.010–0.012 mm. Before the change it was 0.014 mm (one run).
- The trigger point moved by about 0.1 mm, so `z_offset` has to be recalibrated after this change. On this printer: -0.140 → -0.209, checked with a first layer print.

### Faster Z homing (`config/fast_z_home.cfg`)

Replaces Sovol's `[homing_override]`.

- `M84` / `M18` (motors-off button, end of print, idle timeout) save the current Z to `variables.cfg`. They do this only if Z was really homed since the last motor-off.
- The next `G28` uses that value once:
  - moves down at 15 mm/s to Z 8;
  - homes with the load cell as before.
- The saved Z is cleared when homing starts and on `SET_KINEMATIC_POSITION` / `FORCE_MOVE` of a Z stepper.
- After a crash, `FIRMWARE_RESTART`, e-stop or power loss nothing is saved, and homing falls back to the slow full-height descent.
- Gantry sag with motors off was measured: about 0.01 mm after 60 s, which is within probe noise.
- Also fixes a stock bug: `set_position_z: 0` reset an already homed Z to 0 on every `G28 X` / `G28 Y`.
- `[stepper_z] homing_retract_dist: 2` (default 5) shortens the second, slow touch.

| `G28` from | Before | After |
|---|---|---|
| Z 200 | ~75 s | 30 s |
| Z 50 | ~30 s | 20 s |

### Dirty nozzle: rough Z homing, probe retries and automatic wipe (2026-12-04, retries 2026-12-10)

Mainline `load_cell_probe` does not use the 75 g trigger point as the result. It lifts the nozzle and fits the force curve of the ascent to find the moment of contact. With a blob of plastic on the nozzle the curve is smeared and the fit fails with `Insufficient ascent samples`. That aborts `G28` and any macro that called it, and G-code macros cannot catch errors, so the nozzle had to be cleaned by hand before homing.

`extras/load_cell_tap_fallback.py` (`[load_cell_tap_fallback]` in `load_cell_probe.cfg`) wraps the fit:
- During `G28` only, a failed fit falls back to the raw trigger point, prints a warning and sets `printer.load_cell_tap_fallback.last_home_rough`. A successful fit is used unchanged.
- `PROBE`, `PROBE_ACCURACY`, `Z_TILT_ADJUST` and `BED_MESH_CALIBRATE` never fall back. Since 2026-12-10 a failed fit there repeats the same touch once (`probe_retries: 1`, 0 turns it off) and prints `Tap fit failed (...). Probing this point again (1/1).`; if the repeat fails too, the error stands as before. The nozzle has already lifted off before the fit, so the repeat is an ordinary new touch at the same XY. Reason: a single failed fit (`2 below, 10 above`) at the first point of an adaptive mesh cancelled a PETG print in `START_PRINT`, while the same file had printed fine earlier that day.
- `SET_TAP_FALLBACK ENABLE=0|1` switches it; `SET_TAP_FALLBACK TEST_FAIL=n` makes the next n `G28` touches take the fallback, `TEST_PROBE_FAIL=n` makes the next n fits outside `G28` fail, for testing. Tested 2026-12-10 at the bed centre: `TEST_PROBE_FAIL=1` + `PROBE` repeated the touch and returned z=-0.018; `TEST_PROBE_FAIL=2` + `PROBE` repeated once and then stopped with the error.
- Measured at the bed centre with a clean nozzle: after a rough home the bed is at Z +0.134, after a precise one at +0.006, so the raw trigger point is ~0.13 mm past contact (HX711 delay at the 1.5 mm/s second touch). With a blob the error goes the other way by the blob's height.
- Klipper's `RESTART` does not reload Python modules: after changing the file restart the `klipper` service.

`CLEAN_NOZZLE` (`config/Macro.cfg`) now runs without hands:
1. Home Z on the bed with a cold nozzle (rough if the nozzle is dirty).
2. `_WIPE_NOZZLE`: heat to 200 C, rub on the rear edge of the plate, wipe on the silicone wiper at the back left, cool to 130 C pressed to the plate next to the wiper.
3. Home Z on the bed again. If that home was still rough, wipe and home once more (`_CLEAN_NOZZLE_RETRY`); if it is still rough after that, stop with an error (`_CLEAN_NOZZLE_FINAL_CHECK`).

Z is homed at the bed centre, not on the rear edge of the plate as in the stock macro. With a cold nozzle the fit works on the rear edge too (2026-12-04), but it failed there with a hot one.

### Other changes on this printer

- `[gcode_arcs]` added.
- `[extruder]`: `max_extrude_only_distance: 1000`, `max_extrude_cross_section: 80`.
- `[resonance_tester]`: `max_freq: 60` (was 50).
- `[z_tilt]`: new points and retries.
- `[screws_tilt_adjust]` added.
- `START_PRINT` runs `Z_TILT_ADJUST` only once per session.
- PID values moved to the `SAVE_CONFIG` block.
- `moonraker_obico_macros.cfg` include removed.
- HelixScreen macros (`helix_macros.cfg`, `helixscreen/sovol_sv06_ace.cfg`) and filament load/unload macros added.

## Known issues / notes

- The bed mesh covers 10…210 mm, but the bed is 0…220. The outer 10 mm use the values of the nearest probed points.
- The toolhead USB-C cable on the ACE appears to carry 24 V on VBUS. Never plug a USB device such as a U2C CAN adapter into it.
