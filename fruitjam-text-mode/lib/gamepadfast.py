# gamepadfast2.py - seesaw gamepad (I2C0, GPIO 20/21, address 0x53), drop-in for gamepadfast.
# Changes: no 500 us waits; pull-ups on the button pins only (they used to shift the stick centre
# by about 41 after a power cycle); START button; no printing: .ok is False when the pad is missing,
# and it is set up again by itself when it comes back.
from machine import I2C, Pin
from micropython import const

_LOST = const(5)                        # failed reads in a row before everything is released

class Gamepad:
    def __init__(self):
        self.i2c = I2C(0, scl=Pin(21), sda=Pin(20), freq=400_000)
        self.addr = 0x53
        # Same names as gamepadfast: Galaga, Stunt and FluidFM poll the pad with these themselves.
        self.read_adc0 = b'\x09\x15'    # ADC base, channel 14 = x
        self.read_adc1 = b'\x09\x16'    # ADC base, channel 15 = y
        self.read_gpio = b'\x01\x04'    # GPIO base, bulk read
        self.adc0 = bytearray(2)
        self.adc1 = bytearray(2)
        self.gpio = bytearray(4)
        self._pull = b'\x01\x0b\x00\x01\x00\x67'    # pull-ups: SELECT B Y A X START
        self._fails = 0
        self.ok = True
        self._release()
        self.i2c.writeto(self.addr, self._pull)     # raises OSError if there is no pad
        self._axis(self.read_adc0, self.adc0)                     # first conversion is thrown away
        self.x_offset = self._axis(self.read_adc0, self.adc0)     # the stick must be centred here
        self.y_offset = self._axis(self.read_adc1, self.adc1)

    def _release(self):
        self.x = self.y = 0
        self.buttons = 0xff             # a 0 bit means pressed, as before
        self.left = self.right = self.up = self.down = self.start = 0

    def _axis(self, cmd, b):
        self.i2c.writeto(self.addr, cmd)
        self.i2c.readfrom_into(self.addr, b)
        return (b[0] << 8) | b[1]

    def read(self):                     # never raises, never allocates; returns ok
        try:
            i2c = self.i2c
            addr = self.addr
            if self._fails:             # it may have lost power: set the pull-ups again
                i2c.writeto(addr, self._pull)
            i2c.writeto(addr, self.read_gpio)
            g = self.gpio
            i2c.readfrom_into(addr, g)
            x = self.x_offset - self._axis(self.read_adc0, self.adc0)
            y = self._axis(self.read_adc1, self.adc1) - self.y_offset
        except OSError:
            self._fails += 1
            if self._fails >= _LOST:
                self._fails = _LOST
                self._release()
                self.ok = False
            return False
        self._fails = 0
        self.ok = True
        b = g[3]
        self.buttons = b
        self.right = 0 if b & 0x20 else 1
        self.left = 0 if b & 0x04 else 1
        self.up = 0 if b & 0x40 else 1
        self.down = 0 if b & 0x02 else 1
        self.start = 0 if g[1] & 1 else 1
        self.x = 0 if -20 < x < 20 else x
        self.y = 0 if -20 < y < 20 else y
        return True
