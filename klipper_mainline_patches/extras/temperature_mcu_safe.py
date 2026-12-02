# MCU temperature sensor that survives a missing STM32F4 factory calibration
#
# The STM32F407 on the SV06 ACE main board reads back identical factory
# calibration values (TS_CAL1 == TS_CAL2), so mainline temperature_mcu.py
# divides by zero during connect and Klipper does not start. This module adds
# a sensor type "temperature_mcu_safe" that, in that case only, falls back to
# the fixed constants of the earlier in-tree patch (ADC 1.4/3.3 at 25 C,
# slope -4.4 mV/C at 3.3 V). It lives outside the Klipper git tree so the tree
# stays clean.
#
# Usage in printer.cfg (the [temperature_mcu_safe] section must come before the
# sensor that uses it):
#   [temperature_mcu_safe]
#   [temperature_sensor mcu_Temp]
#   sensor_type: temperature_mcu_safe
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging
from . import temperature_mcu

class SafeTemperatureMCU(temperature_mcu.PrinterTemperatureMCU):
    def config_stm32f4(self, addr1=0x1FFF7A2C, addr2=0x1FFF7A2E):
        cal_adc_30 = self.read16(addr1) / 4095.
        cal_adc_110 = self.read16(addr2) / 4095.
        if abs(cal_adc_110 - cal_adc_30) < 1e-6:
            logging.info("temperature_mcu_safe: factory calibration unusable"
                         " (%.6f == %.6f), using typical values",
                         cal_adc_30, cal_adc_110)
            self.slope = 3.3 / -.004400
            self.base_temperature = self.calc_base(25., 1.4 / 3.3)
            return
        self.slope = (110. - 30.) / (cal_adc_110 - cal_adc_30)
        self.base_temperature = self.calc_base(30., cal_adc_30)

class TemperatureMCUSafeLoader:
    def __init__(self, config):
        pheaters = config.get_printer().load_object(config, "heaters")
        pheaters.add_sensor_factory("temperature_mcu_safe", SafeTemperatureMCU)

def load_config(config):
    return TemperatureMCUSafeLoader(config)
