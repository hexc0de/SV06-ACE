# Read-only dump of an MCU's flash through Klipper's debug_read command
#
# Used on 2026-12-03 to save the stock bootloaders and the stock main board
# firmware (firmware/stock_dumps/) before anything was flashed. debug_read is
# part of every Klipper build, Sovol's stock firmware included; it only reads
# memory, it never writes.
#
# TEMPORARY: install it, dump, then remove it again.
#   1. Copy to ~/klipper/klippy/extras/flash_dump.py
#   2. Add a [flash_dump] section to printer.cfg, restart Klipper
#   3. Dump (ADDR and SIZE are decimal, 134217728 = 0x08000000):
#        FLASH_DUMP MCU=mcu ADDR=134217728 SIZE=32768 FILE=/home/sovol/bl_mainboard.bin
#        FLASH_DUMP MCU=extra_mcu ADDR=134217728 SIZE=20480 FILE=/home/sovol/bl_toolhead.bin
#   4. Remove the section and this file, restart Klipper
#
# One 4-byte read per round trip: about 1 KiB/s (32 KiB took 32 s, 64 KiB
# took 63 s). Klipper is busy meanwhile, so never run it during a print.
# STM32F103 (toolhead) flash size: SIZE=4 at ADDR=536868832 (0x1FFFF7E0);
# the first two bytes, little-endian, are the size in KiB.
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import struct

class FlashDump:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.printer.lookup_object("gcode").register_command(
            "FLASH_DUMP", self.cmd_FLASH_DUMP,
            desc="Read MCU memory to a file (read-only)")
    def cmd_FLASH_DUMP(self, gcmd):
        name = gcmd.get("MCU", "mcu")
        mcu = self.printer.lookup_object(
            "mcu" if name == "mcu" else "mcu " + name)
        addr = gcmd.get_int("ADDR", minval=0)
        size = gcmd.get_int("SIZE", minval=4)
        fn = gcmd.get("FILE")
        q = mcu.lookup_query_command("debug_read order=%c addr=%u",
                                     "debug_result val=%u")
        data = bytearray()
        for a in range(addr, addr + size, 4):
            data += struct.pack("<I", q.send([2, a])["val"] & 0xffffffff)
        with open(fn, "wb") as f:
            f.write(data)
        gcmd.respond_info("FLASH_DUMP %s: %d bytes from 0x%08x to %s"
                          % (name, len(data), addr, fn))

def load_config(config):
    return FlashDump(config)
