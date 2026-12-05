# Longer timeout for homing and probing that spans two MCUs
#
# Z homing and every probe touch span two MCUs: the load cell triggers on the
# toolhead MCU (USB), the Z steppers run on the main MCU (UART). The MCUs
# only learn about each other through the host. If the host does not answer
# within mcu.TRSYNC_TIMEOUT (25 ms in mainline), the move is aborted with
# "Communication timeout during homing".
#
# On the SV06 ACE host the Klipper reactor often stalls for 50-75 ms
# (klippy.log "Reactor ... busy for 0.066"). On 2026-12-05 such a stall hit a
# BED_MESH_CALIBRATE touch and cancelled a print in START_PRINT. The old
# Klipper patch raised the constant to 50 ms in mcu.py; this module does the
# same at startup without changing Klipper's own files, so Moonraker can
# still update Klipper.
#
# Usage in printer.cfg:
#   [trsync_timeout]
#   timeout: 0.050      # seconds, default 0.050
#
# Lives outside the Klipper git tree, like temperature_mcu_safe.py.
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging
import mcu

class TrsyncTimeout:
    def __init__(self, config):
        self.timeout = config.getfloat('timeout', 0.050,
                                       minval=0.025, maxval=0.250)
        if not hasattr(mcu, 'TRSYNC_TIMEOUT'):
            raise config.error("trsync_timeout: this Klipper version has no"
                               " mcu.TRSYNC_TIMEOUT")
        self.default = mcu.TRSYNC_TIMEOUT
        mcu.TRSYNC_TIMEOUT = self.timeout
        logging.info("trsync_timeout: TRSYNC_TIMEOUT %.3f -> %.3f s",
                     self.default, self.timeout)
    def get_status(self, eventtime):
        return {'timeout': mcu.TRSYNC_TIMEOUT, 'default': self.default}

def load_config(config):
    return TrsyncTimeout(config)
