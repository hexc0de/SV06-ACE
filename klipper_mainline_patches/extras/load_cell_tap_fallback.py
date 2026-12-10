# Rough Z homing and probe retries when the load cell tap fit fails
#
# Mainline load_cell_probe does not take the 75 g trigger point as the probe
# result: it lifts the nozzle and fits the force curve of the ascent to find
# the exact moment of contact. With a blob of plastic on the nozzle the curve
# is smeared and the fit fails with "Insufficient ascent samples", which
# aborts G28 and any macro that called it. G-code macros cannot catch errors,
# so a dirty nozzle had to be cleaned by hand before homing.
#
# This module wraps the fit. During G28 only, and only while enabled, a failed
# fit falls back to the raw trigger point. That point is off by the height of
# the blob plus a few hundredths of a millimetre of trigger delay: good enough
# to find the wiper, not good enough to print. Every fallback is reported in
# the console and counted, so a macro can check it.
#
# Everywhere else (PROBE, PROBE_ACCURACY, Z_TILT_ADJUST, BED_MESH_CALIBRATE)
# there is no fallback: a failed fit only repeats the same touch, up to
# probe_retries times. The nozzle has already lifted off before the fit, so
# the repeat is a normal new touch at the same XY. If the repeats fail too,
# the error stands as before. On 2026-12-10 a single failed fit at the first
# point of an adaptive mesh cancelled a print in START_PRINT.
#
# Usage in printer.cfg (anywhere after [load_cell_probe]):
#   [load_cell_tap_fallback]
#   #probe_retries: 1   # repeats of a failed fit outside G28 (0 = off)
#
# G-code:
#   SET_TAP_FALLBACK ENABLE=0|1   - allow the fallback during G28 (default 1)
#   SET_TAP_FALLBACK TEST_FAIL=n  - make the next n G28 touches skip the fit
#                                   and take the fallback (for testing)
#   SET_TAP_FALLBACK TEST_PROBE_FAIL=n - make the next n fits outside G28
#                                   fail (for testing the retries)
# Status (printer.load_cell_tap_fallback):
#   enabled         - current setting
#   last_home_rough - True if the last G28 Z used the fallback for any touch
#   rough_count     - fallbacks since Klipper start
#   probe_retries   - current setting
#   retry_count     - repeated touches outside G28 since Klipper start
#
# Lives outside the Klipper git tree, like temperature_mcu_safe.py.
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging

class LoadCellTapFallback:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.enabled = config.getboolean('enabled', True)
        self.probe_retries = config.getint('probe_retries', 1,
                                           minval=0, maxval=3)
        self.last_home_rough = False
        self.rough_count = 0
        self.retry_count = 0
        self.test_fail = 0
        self.test_probe_fail = 0
        self.printer.register_event_handler("klippy:connect",
                                            self._handle_connect)
        gcode = self.printer.lookup_object('gcode')
        gcode.register_command("SET_TAP_FALLBACK", self.cmd_SET_TAP_FALLBACK,
                               desc=self.cmd_SET_TAP_FALLBACK_help)

    def _handle_connect(self):
        probe = self.printer.lookup_object('probe', None)
        tapping_move = getattr(probe, '_tapping_move', None)
        if tapping_move is None or not hasattr(tapping_move, '_analyze_ascent')\
                or not hasattr(tapping_move, 'run_tap'):
            raise self.printer.config_error(
                "[load_cell_tap_fallback] needs [load_cell_probe] with the"
                " tap fit (TappingMove.run_tap, TappingMove._analyze_ascent)")
        original = tapping_move._analyze_ascent
        original_run_tap = tapping_move.run_tap
        phoming = self.printer.lookup_object('homing')

        def analyze_ascent(gcmd, samples, ascent_start_time, toolhead, raw_z):
            # A new G28 Z starts: forget the previous result. (Z homing via
            # the probe does not send homing:home_rails_begin.)
            if phoming.check_probe_first_home(gcmd):
                self.last_home_rough = False
            try:
                if self.test_fail > 0 and gcmd.get_command() == 'G28':
                    self.test_fail -= 1
                    raise self.printer.command_error("TEST_FAIL")
                if self.test_probe_fail > 0 and gcmd.get_command() != 'G28':
                    self.test_probe_fail -= 1
                    raise self.printer.command_error(
                        "Insufficient ascent samples (TEST_PROBE_FAIL)")
                return original(gcmd, samples, ascent_start_time, toolhead,
                                raw_z)
            except self.printer.command_error as e:
                if not self.enabled or gcmd.get_command() != 'G28':
                    raise
                # On the first homing touch load_cell_probe has already moved
                # the toolhead frame so that the trigger point is Z=0; raw_z
                # is still in the old frame. On later touches it is not moved.
                trigger_z = 0. if phoming.check_probe_first_home(gcmd) \
                    else raw_z
                self.last_home_rough = True
                self.rough_count += 1
                msg = ("Tap fit failed (%s). Using the raw trigger point:"
                       " Z is rough, clean the nozzle and home again before"
                       " printing." % (str(e),))
                logging.info("load_cell_tap_fallback: %s", msg)
                gcmd.respond_info(msg)
                return trigger_z

        def run_tap(gcmd):
            # G28 never gets here with a failed fit while the fallback is
            # enabled; with it disabled G28 keeps failing as before.
            tries = 0
            while True:
                try:
                    return original_run_tap(gcmd)
                except self.printer.command_error as e:
                    if gcmd.get_command() == 'G28' \
                            or tries >= self.probe_retries \
                            or not str(e).startswith(
                                "Insufficient ascent samples"):
                        raise
                    tries += 1
                    self.retry_count += 1
                    msg = ("Tap fit failed (%s). Probing this point again"
                           " (%d/%d)." % (str(e), tries, self.probe_retries))
                    logging.info("load_cell_tap_fallback: %s", msg)
                    gcmd.respond_info(msg)

        tapping_move._analyze_ascent = analyze_ascent
        tapping_move.run_tap = run_tap

    cmd_SET_TAP_FALLBACK_help = ("Allow G28 to fall back to the raw load"
                                 " cell trigger point when the tap fit fails")
    def cmd_SET_TAP_FALLBACK(self, gcmd):
        self.enabled = bool(gcmd.get_int('ENABLE', int(self.enabled),
                                         minval=0, maxval=1))
        self.test_fail = gcmd.get_int('TEST_FAIL', self.test_fail, minval=0)
        self.test_probe_fail = gcmd.get_int('TEST_PROBE_FAIL',
                                            self.test_probe_fail, minval=0)
        gcmd.respond_info("Tap fallback during G28: %s, test failures"
                          " pending: %d; probe retries: %d, test probe"
                          " failures pending: %d"
                          % ("enabled" if self.enabled else "disabled",
                             self.test_fail, self.probe_retries,
                             self.test_probe_fail))

    def get_status(self, eventtime):
        return {'enabled': self.enabled,
                'last_home_rough': self.last_home_rough,
                'rough_count': self.rough_count,
                'probe_retries': self.probe_retries,
                'retry_count': self.retry_count}

def load_config(config):
    return LoadCellTapFallback(config)
