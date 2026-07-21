"""Minimal VL53L0X Time-of-Flight driver for the VisionAid Raspberry Pi node.

Only the register sequence needed for continuous ranging is implemented. The
sensor is used as a *hardware gate*: the Pi runs expensive YOLO inference only
when an object is close enough to matter.
"""
from __future__ import annotations

import time

from smbus2 import SMBus

VL53L0X_ADDRESS = 0x29

# Register addresses (ST VL53L0X datasheet)
IDENTIFICATION_MODEL_ID = 0xC0
SYSTEM_SEQUENCE_CONFIG = 0x01
SYSTEM_RANGE_CONFIG = 0x09
SYSTEM_INTERRUPT_CONFIG_GPIO = 0x0A
SYSTEM_INTERRUPT_CLEAR = 0x0B
SYSTEM_MODE_GPIO = 0x10
GPIO_HV_MUX_ACTIVE_HIGH = 0x84
SYSRANGE_START = 0x00
RESULT_INTERRUPT_STATUS = 0x13
RESULT_RANGE_STATUS = 0x14
OSC_CALIBRATE_VAL = 0xF8
GLOBAL_CONFIG_SPAD_ENABLES_REF_0 = 0xB0


class VL53L0X:
    def __init__(self, bus: int = 1, address: int = VL53L0X_ADDRESS) -> None:
        self._bus = SMBus(bus)
        self._address = address
        self._fast_osc_frequency = 0

    def start(self) -> bool:
        """Initialise the sensor. Returns False if no device answers on I2C."""
        try:
            model_id = self._read_byte(IDENTIFICATION_MODEL_ID)
            if model_id != 0xEE:
                return False
            self._write_byte(0x89, 0x00)   # soft reset
            time.sleep(0.002)
            self._write_byte(0x00, 0x01)
            self._write_byte(0x01, 0x02)   # sequence config: range only
            self._write_byte(0x0A, 0x00)   # no GPIO interrupt
            self._write_byte(GPIO_HV_MUX_ACTIVE_HIGH, 0x00)
            self._write_byte(0x01, 0xE8)
            self._write_byte(SYSTEM_RANGE_CONFIG, 0x01)
            self._write_byte(0x0A, 0x01)
            self._write_byte(0x01, 0x02)
            self._write_byte(0x0E, 0x01)
            return True
        except OSError:
            return False

    def read_range_mm(self) -> int:
        """Blocking single-shot range measurement in millimetres."""
        self._write_byte(SYSRANGE_START, 0x01)
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            if self._read_byte(RESULT_INTERRUPT_STATUS) & 0x07:
                distance = (
                    self._read_byte(RESULT_RANGE_STATUS + 10) << 8
                ) | self._read_byte(RESULT_RANGE_STATUS + 11)
                self._write_byte(SYSTEM_INTERRUPT_CLEAR, 0x01)
                return distance
            time.sleep(0.005)
        return 8191  # ST's documented "out of range" sentinel

    def close(self) -> None:
        self._bus.close()

    def _write_byte(self, register: int, value: int) -> None:
        self._bus.write_byte_data(self._address, register, value)

    def _read_byte(self, register: int) -> int:
        return self._bus.read_byte_data(self._address, register)


if __name__ == "__main__":
    sensor = VL53L0X()
    if not sensor.start():
        raise SystemExit("VL53L0X not found on I2C bus 1")
    try:
        while True:
            print(f"{sensor.read_range_mm()} mm", flush=True)
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        sensor.close()
