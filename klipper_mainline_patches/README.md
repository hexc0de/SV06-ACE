# SV06 ACE on mainline Klipper

This folder documents how a Sovol SV06 ACE runs on **mainline Klipper** instead of Sovol's fork.
Everything here was set up and tested on one printer. It is a community fork of the official repo, not supported by Sovol.

| Part | Version |
|---|---|
| Host (RK3308, Sovol RG-4Z board, Debian 11, Python 3.9) | Klipper `v0.14.0` (`c9559fa04`, updated 2026-12-02) + the patch below |
| Main MCU `mcu` (STM32F407) | **stock** Sovol firmware `v0.12.0-267`, not reflashed |
| Toolhead MCU `extra_mcu` (STM32F103) | **stock** Sovol firmware `v0.12.0-267`, not reflashed |

Klipper warns that the MCU firmware version differs from the host. That warning is harmless here: the MCU command set is compatible, and Klipper stops only if the protocol really is incompatible. Not reflashing the MCUs means the stock load cell firmware on the toolhead stays as it is, and you can still go back to Sovol's host software.

What works: load cell probing (homing, `PROBE_CALIBRATE`, bed mesh, `Z_TILT_ADJUST`), both LIS2DW accelerometers (input shaper), MCU temperature sensors, HelixScreen, Mainsail.

## Files

| Path | What it is |
|---|---|
| `BASE_COMMIT` | Mainline Klipper commit the patch applies to |
| `sv06ace-mainline.patch` | Changes to mainline files (see below) |
| `extras/hx711.py` | Sovol's (Makerbase) HX711 load cell driver from `sovol/klipper`. One line differs: the unused `BulkDataQueue` is commented out because that API does not exist in mainline. |
| `extras/gcode_shell_command.py` | Same as `sovol/kiauh/resources/gcode_shell_command.py` |
| `extras/calibrate_shaper_config.py` | Sovol's `SAVE_INPUT_SHAPER` command |
| `kinematics/limited_cartesian.py` | Per-axis acceleration limits (`max_x_accel` / `max_y_accel`, `SET_KINEMATICS_LIMIT`). Copied unchanged from Kalico (`KalicoCrew/kalico` @ `122c70c8`); works on mainline as is. Goes to `klippy/kinematics/`. |
| `config/` | Live printer config: `printer.cfg`, `Macro.cfg`, `fast_z_home.cfg`, `MCU_ID.cfg`, HelixScreen includes |

The `SAVE_CONFIG` block at the end of `config/printer.cfg` (z_offset, PID, bed mesh, input shaper) belongs to this printer. Recalibrate on yours.

## What the patch changes

- **`lis2dw.py`**: the stock MCU firmware only knows the old `config_lis2dw oid=%c spi_oid=%c` command. The patch checks which form the MCU advertises and sends that one, so the accelerometers work without reflashing.
- **`temperature_mcu.py`**: if the STM32F4 factory calibration values read back identical, mainline divides by zero. The patch then falls back to fixed typical constants.
- **`mcu.py`**: `TRSYNC_TIMEOUT` 25 ms → 50 ms. Z homing spans two MCUs: the load cell triggers on the toolhead MCU (USB), the Z steppers run on the main MCU (UART). A longer timeout is the usual fix for "Communication timeout during homing" in such setups. The original reason for this hunk was not recorded.
- **`smart_effector.py`**: Sovol drives the load cell through mainline's `[smart_effector]` probe. Its trigger output goes to `extra_mcu:PB6`, and HX711 tare happens in Klipper.
  - Before each probe, the patch waits for the toolhead to stop (`wait_moves`), tares the HX711 and pauses for `hx711_settle_time`. After the probe, the HX711 is stopped.
  - Sovol's code slept a fixed 1.0 s after taring. Now the pause is set by `hx711_settle_time` in the config and by `SET_SMART_EFFECTOR SETTLE_TIME=`.

## Installing (reconstructed steps)

These steps were reconstructed from the result. They have not been re-run on a fresh printer.

```bash
cd ~
mv klipper klipper.sovol                      # keep Sovol's fork for rollback
git clone https://github.com/Klipper3d/klipper.git
cd klipper
git checkout $(cat /path/to/klipper_mainline_patches/BASE_COMMIT)
git apply /path/to/klipper_mainline_patches/sv06ace-mainline.patch
cp /path/to/klipper_mainline_patches/extras/*.py klippy/extras/
cp /path/to/klipper_mainline_patches/kinematics/*.py klippy/kinematics/
~/klippy-env/bin/pip install -r scripts/klippy-requirements.txt
sudo systemctl restart klipper
```

Then go through `config/printer.cfg` and `config/Macro.cfg`. The config changes are listed in the next section.

**Do not press "Recover" / hard reset for Klipper in Moonraker's update manager.** The tree is marked `dirty` because of the patch, and a recover throws the patch and the extras away. To update, rebase the patch onto a newer commit by hand.

To roll back (if you kept Sovol's tree as above): stop Klipper, `mv ~/klipper ~/klipper.mainline && mv ~/klipper.sovol ~/klipper`, put Sovol's `printer.cfg` / `Macro.cfg` back (`sovol/printer_data/config/` in this repo), and start Klipper again.

### Stock MCU firmware (for going back after a reflash)

Both MCUs still run Sovol's builds of their Klipper fork `v0.12.0-267-g12cd1d9e`. None of Sovol's OTA packages (11 to 19, the last one built 2024-11-28) touch the main board. OTA 16 added the toolhead firmware and its flash script, and OTA 19 ships the same file again.

| File | What | Version (from the embedded data dictionary) | MD5 |
|---|---|---|---|
| `sovol/extra_mcu.bin` | Toolhead STM32F103. Identical to `~/extra_mcu.bin` on the printer and to the firmware the head runs now. | `v0.12.0-267-g12cd1d9e-dirty-20240831_120341-fly-vm` | `7c2226e1467d01fdad569e4addf02929` |
| `sovol/klipper.bin` | Main board STM32F407, from Sovol's first commit. **Older than the firmware on this board** (`…-20240821_114929-fly-vm`), which is in no OTA. | `v0.12.0-267-g12cd1d9e-dirty-20240802_141732-fly-vm` | `a28d6b48217b89980882a3bced3c939e` |
| `sovol/root/hid-flash` | Sovol's HID bootloader flasher (aarch64), copied from `/root/hid-flash` | — | `8b19c3a99b11f09bbebf4b22b5599109` |
| `sovol/root/extra_mcu_update.sh` | Sovol's toolhead flash script (`/root/extra_mcu_update.sh`): stops Klipper, waits for the STM32 HID bootloader, runs `hid-flash ~/extra_mcu.bin ttyACM*`, starts Klipper | — | `c7820e128e0cb3603c42eea10463fc14` |

The script expects the head to be in its bootloader already. Sovol's screen client puts it there; doing that by hand has not been tried.

## Config changes vs Sovol stock

### Required for mainline

- `[printer]`: `max_accel_to_decel` → `minimum_cruise_ratio: 0.5` (the old option is gone in mainline).

### Per-axis acceleration (2026-12-02)

- `[printer] kinematics: limited_cartesian` with `max_x_accel: 7700` (head) and `max_y_accel: 3400` (bed). Both values are the `SHAPER_CALIBRATE` suggestions for MZV at 51.0 Hz (X) and 34.4 Hz (Y). `max_accel: 20000` stays as the overall ceiling; the slicer's M204 is a third limit.
- Before `SHAPER_CALIBRATE`, lift the limits: `SET_KINEMATICS_LIMIT X_ACCEL=20000 Y_ACCEL=20000`. Otherwise the Y sweep is capped at 3400 mm/s² while `resonance_tester` asks for up to 6000 (`accel_per_hz` 100 × 60 Hz). A restart or `SAVE_CONFIG` brings the config limits back.
- To go back: `kinematics: cartesian` and remove `max_x_accel` / `max_y_accel`.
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
