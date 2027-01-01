# Hardened SPI-mode SD card driver for Adafruit Fruit Jam (RP2350B) - MicroPython
# Standalone (does not use the frozen sdcard module).
# Pins: SCK=34 MOSI=35 MISO=36 CS=39, card-detect=33 (HIGH = inserted).
#
# Error checking:
#   - CRC mode enabled on the card (CMD59): card verifies every command and
#     every written block, and rejects bad ones. If a card refuses CMD59,
#     writes automatically fall back to read-back verification instead.
#   - CRC7 on every command; CRC16 verified on every block read (incl. CSD)
#   - R1 error bits, data error tokens, write data-response tokens checked
#   - card status (CMD13) checked after every write
#   - failed operations retried (RETRIES); after a failed write the card is
#     software-reset (CMD0 + full init) before retrying; then OSError raised
#   - every wait has a timeout
#
# Note: SPI0's clock comes from clk_peri (48 MHz), so the 24 MHz maximum and
# all timing are unaffected by CPU overclocking.

import os, time, micropython
from machine import SPI, Pin

SD_SCK, SD_MOSI, SD_MISO, SD_CS, SD_DET = 34, 35, 36, 39, 33
RETRIES = 3
VERIFY_BLOCKS = 8         # read-back chunk for write verify (4 KB RAM)

_TOKEN_DATA = 0xFE        # single / multi-block read, single-block write
_TOKEN_MULTI = 0xFC       # multi-block write
_TOKEN_STOP = 0xFD        # end multi-block write
_R1_ERRORS = 0x7C         # param, address, erase seq, CRC, illegal command


def _crc7_bits(v, nbits):
    crc = 0
    for i in range(nbits - 1, -1, -1):
        top = (crc >> 6) & 1
        crc = (crc << 1) & 0x7F
        if ((v >> i) & 1) ^ top:
            crc ^= 0x09
    return crc


_CRC7_T = bytes(_crc7_bits(i, 8) for i in range(256))


# CRC16-CCITT (XModem: poly 0x1021, init 0), table-free, 4 bytes per load.
# CRC kept left-aligned in r3 (bits 31..16) so no masking is needed:
#   x = (crc >> 8) ^ byte;  x ^= x >> 4
#   crc = (crc << 8) ^ (x << 12) ^ (x << 5) ^ x
# r0 = buffer, r1 = length (multiple of 4, > 0). Returns the 16-bit CRC.
@micropython.asm_thumb
def _crc16w(r0, r1) -> int:
    mov(r3, 0)
    label(LOOP)
    ldr(r7, [r0, 0])
    add(r0, 4)
    lsl(r4, r7, 24)
    eor(r4, r3)
    lsr(r5, r4, 24)
    data(2, 0xEA85, 0x1515)  # eor.w r5, r5, r5, lsr #4
    lsl(r3, r3, 8)
    data(2, 0xEA83, 0x4305)  # eor.w r3, r3, r5, lsl #16
    data(2, 0xEA83, 0x5345)  # eor.w r3, r3, r5, lsl #21
    data(2, 0xEA83, 0x7305)  # eor.w r3, r3, r5, lsl #28
    lsl(r4, r7, 16)
    eor(r4, r3)
    lsr(r5, r4, 24)
    data(2, 0xEA85, 0x1515)  # eor.w r5, r5, r5, lsr #4
    lsl(r3, r3, 8)
    data(2, 0xEA83, 0x4305)  # eor.w r3, r3, r5, lsl #16
    data(2, 0xEA83, 0x5345)  # eor.w r3, r3, r5, lsl #21
    data(2, 0xEA83, 0x7305)  # eor.w r3, r3, r5, lsl #28
    lsl(r4, r7, 8)
    eor(r4, r3)
    lsr(r5, r4, 24)
    data(2, 0xEA85, 0x1515)  # eor.w r5, r5, r5, lsr #4
    lsl(r3, r3, 8)
    data(2, 0xEA83, 0x4305)  # eor.w r3, r3, r5, lsl #16
    data(2, 0xEA83, 0x5345)  # eor.w r3, r3, r5, lsl #21
    data(2, 0xEA83, 0x7305)  # eor.w r3, r3, r5, lsl #28
    mov(r4, r7)
    eor(r4, r3)
    lsr(r5, r4, 24)
    data(2, 0xEA85, 0x1515)  # eor.w r5, r5, r5, lsr #4
    lsl(r3, r3, 8)
    data(2, 0xEA83, 0x4305)  # eor.w r3, r3, r5, lsl #16
    data(2, 0xEA83, 0x5345)  # eor.w r3, r3, r5, lsl #21
    data(2, 0xEA83, 0x7305)  # eor.w r3, r3, r5, lsl #28
    sub(r1, 4)
    bne(LOOP)
    lsr(r0, r3, 16)


def crc16(buf):
    return _crc16w(buf, len(buf))


class SDError(OSError):
    pass


class SDSPI:
    def __init__(self, baud=24_000_000, verify=False):
        if Pin(SD_DET, Pin.IN, Pin.PULL_UP).value() == 0:
            raise SDError("No SD card inserted")
        self.baud = baud
        self.verify = verify          # read back + compare every write
        self.crc_errors = 0           # retried read failures
        self.write_errors = 0         # retried write failures
        self.cs = Pin(SD_CS, Pin.OUT, value=1)
        self.spi = SPI(0, baudrate=400_000, sck=Pin(SD_SCK),
                       mosi=Pin(SD_MOSI), miso=Pin(SD_MISO))
        self.cmdbuf = bytearray(6)
        self.b1 = bytearray(1)
        self.crcbuf = bytearray(2)
        self.ff512 = bytearray(b"\xff" * 512)
        self.vbuf = bytearray(512 * VERIFY_BLOCKS)   # verify scratch
        self._warned = False
        self._init_card()
        if not self.crc_mode:
            self.verify = True

    # ---------------------------------------------------------------- low level
    def _set_baud(self, b):
        # spi.init() without pins would move SPI0 back to its default pins
        self.spi = SPI(0, baudrate=b, sck=Pin(SD_SCK), mosi=Pin(SD_MOSI),
                       miso=Pin(SD_MISO))

    def _byte(self):
        self.spi.readinto(self.b1, 0xFF)
        return self.b1[0]

    def _wait_ready(self, timeout_ms=500):
        # card holds MISO low while busy
        rd = self.spi.readinto
        b1 = self.b1
        t0 = time.ticks_ms()
        k = 0
        while True:
            rd(b1, 0xFF)
            if b1[0] == 0xFF:
                return
            k += 1
            if not k & 63 and time.ticks_diff(time.ticks_ms(), t0) > timeout_ms:
                raise SDError("busy timeout")

    def _cmd(self, idx, arg, keep_cs=False, stuff=False):
        """Send command, return R1. CS left low if keep_cs."""
        c = self.cmdbuf
        c[0] = 0x40 | idx
        c[1] = (arg >> 24) & 0xFF
        c[2] = (arg >> 16) & 0xFF
        c[3] = (arg >> 8) & 0xFF
        c[4] = arg & 0xFF
        t = _CRC7_T
        crc = 0
        for i in range(5):
            crc = t[((crc << 1) ^ c[i]) & 0xFF]
        c[5] = (crc << 1) | 1
        self.cs(0)
        if idx != 0 and idx != 12:
            self._wait_ready()
        self.spi.write(c)
        if stuff:                     # CMD12: discard stuff byte
            self._byte()
        for _ in range(16):           # Ncr: up to 8 bytes, allow margin
            r = self._byte()
            if not r & 0x80:
                break
        else:
            self.cs(1)
            self.spi.write(b"\xff")
            raise SDError("CMD%d no response" % idx)
        if not keep_cs:
            self.cs(1)
            self.spi.write(b"\xff")
        return r

    def _end(self):
        self.cs(1)
        self.spi.write(b"\xff")

    def _check_r1(self, idx, r):
        if r & _R1_ERRORS:
            raise SDError("CMD%d R1 error %02x" % (idx, r))

    def _read_data(self, mv):
        """Read one data packet into mv (CS already low). Verifies CRC16."""
        spi = self.spi
        rd = spi.readinto
        b1 = self.b1
        t0 = time.ticks_ms()
        k = 0
        while True:
            rd(b1, 0xFF)
            tok = b1[0]
            if tok == _TOKEN_DATA:
                break
            if tok != 0xFF:
                raise SDError("read error token %02x" % tok)
            k += 1
            if not k & 63 and time.ticks_diff(time.ticks_ms(), t0) > 300:
                raise SDError("read token timeout")
        n = len(mv)
        spi.write_readinto(self.ff512 if n == 512 else self.ff512[:n], mv)
        c = self.crcbuf
        rd(c, 0xFF)
        if _crc16w(mv, n) != (c[0] << 8) | c[1]:
            raise SDError("data CRC error")

    # -------------------------------------------------------------------- init
    def _init_card(self):
        self._set_baud(400_000)
        spi = self.spi
        self.cs(1)
        spi.write(b"\xff" * 16)                      # >= 74 clocks, CS high
        for _ in range(5):
            if self._cmd(0, 0) == 0x01:
                break
            time.sleep_ms(10)
        else:
            raise SDError("no SD card (CMD0)")
        r = self._cmd(8, 0x1AA, keep_cs=True)
        r7 = bytearray(4)
        spi.readinto(r7, 0xFF)
        self._end()
        if r & 0x04:
            raise SDError("SD v1 cards not supported")
        if r7[2] & 0xF != 1 or r7[3] != 0xAA:
            raise SDError("CMD8 echo %s" % r7.hex())
        t0 = time.ticks_ms()
        while True:
            self._cmd(55, 0)
            if self._cmd(41, 0x40000000) == 0:
                break
            if time.ticks_diff(time.ticks_ms(), t0) > 1500:
                raise SDError("ACMD41 timeout")
            time.sleep_ms(10)
        # CRC ON. Sent after ACMD41: some cards (this one) reject CMD59 as
        # illegal while still in the idle state.
        r = self._cmd(59, 1)
        self.crc_mode = r == 0
        if not self.crc_mode and not self._warned:
            # Card won't check command/write CRCs. Reads are still CRC16-
            # checked by the host; writes fall back to read-back verify.
            print("sd_spi: card rejected CMD59 (R1=%02x): write CRC not "
                  "checked by card, enabling write verify" % r)
            self._warned = True
        csd = bytearray(16)
        self._check_r1(9, self._cmd(9, 0, keep_cs=True))
        try:
            self._read_data(memoryview(csd))
        finally:
            self._end()
        # Addressing mode from the CSD (CRC-checked) rather than CMD58 OCR:
        # CSD v2 <=> SDHC/SDXC block addressing. Some cards reject CMD58.
        self.sdhc = csd[0] >> 6 == 1
        if csd[0] >> 6 == 1:                         # CSD v2
            c_size = ((csd[7] & 0x3F) << 16) | (csd[8] << 8) | csd[9]
            self.blocks = (c_size + 1) * 1024
        else:                                        # CSD v1
            bl = csd[5] & 0xF
            c_size = ((csd[6] & 3) << 10) | (csd[7] << 2) | (csd[8] >> 6)
            mult = ((csd[9] & 3) << 1) | (csd[10] >> 7)
            self.blocks = (c_size + 1) << (mult + 2 + bl - 9)
        self._check_r1(16, self._cmd(16, 512))
        self._set_baud(self.baud)

    def reinit(self):
        self._end()
        self._init_card()

    def _status(self):
        """CMD13 (R2). Raise on any error bit."""
        r = self._cmd(13, 0, keep_cs=True)
        s = self._byte()
        self._end()
        if r & 0x7E or s & 0xFE:                     # ignore idle / locked bits
            raise SDError("card status error R1=%02x R2=%02x" % (r, s))

    def _recover(self):
        """Return card to a known state: stop any transfer, then CMD0 re-init."""
        try:
            self._end()
            self.spi.write(b"\xff" * 4)
            try:
                self._cmd(12, 0, stuff=True)
                self._wait_ready()
            except OSError:
                pass
            self._end()
            self.reinit()
        except OSError:
            pass

    # ------------------------------------------------------------- block device
    def _addr(self, lba):
        return lba if self.sdhc else lba * 512

    def _read(self, lba, mv, n):
        idx = 18 if n > 1 else 17
        r = self._cmd(idx, self._addr(lba), keep_cs=True)
        try:
            self._check_r1(idx, r)
            for i in range(n):
                self._read_data(mv[i * 512:(i + 1) * 512])
        finally:
            if n > 1:
                self._cmd(12, 0, stuff=True, keep_cs=True)
                self._wait_ready()
            self._end()

    def readblocks(self, lba, buf, off=0):
        mv = memoryview(buf)
        n = len(buf) // 512
        for attempt in range(RETRIES + 1):
            try:
                self._read(lba, mv, n)
                return
            except OSError as e:     # SDError, or v1.30's EIO when the SPI lost a byte
                if attempt == RETRIES:
                    raise SDError("read failed at lba %d: %s" % (lba, e))
                self.crc_errors += 1
                self._recover()

    def _write(self, lba, mv, n):
        idx = 25 if n > 1 else 24
        r = self._cmd(idx, self._addr(lba), keep_cs=True)
        spi = self.spi
        crcbuf = self.crcbuf
        try:
            self._check_r1(idx, r)
            hdr = b"\xff\xfc" if n > 1 else b"\xff\xfe"   # gap + data token
            rd = spi.readinto
            b1 = self.b1
            for i in range(n):
                blk = mv[i * 512:(i + 1) * 512]
                c = self._crc_out(blk)
                crcbuf[0] = c >> 8
                crcbuf[1] = c & 0xFF
                spi.write(hdr)
                spi.write(blk)
                spi.write(crcbuf)
                for _ in range(8):                   # data response token
                    rd(b1, 0xFF)
                    resp = b1[0]
                    if resp != 0xFF:
                        break
                resp &= 0x1F
                if resp != 0x05:
                    raise SDError("block %d rejected: %s" % (lba + i, {
                        0x0B: "CRC error", 0x0D: "write error"}.get(resp, "token %02x" % resp)))
                self._wait_ready(750)
            if n > 1:
                spi.write(bytes((_TOKEN_STOP,)))
                self._byte()
                self._wait_ready(750)
        finally:
            self._end()
        self._status()

    def _crc_out(self, blk):              # separate method so tests can inject
        return _crc16w(blk, 512)

    def _verify(self, lba, mv, n):
        vb = self.vbuf
        vmv = memoryview(vb)
        i = 0
        while i < n:                                 # multi-block read-back
            k = min(VERIFY_BLOCKS, n - i)
            self._read(lba + i, vmv, k)
            ref = mv[i * 512:(i + k) * 512]
            same = (vb == ref) if k == VERIFY_BLOCKS else (bytes(vmv[:k * 512]) == ref)
            if not same:
                raise SDError("verify mismatch at blocks %d..%d" % (lba + i, lba + i + k - 1))
            i += k

    def writeblocks(self, lba, buf, off=0):
        mv = memoryview(buf)
        n = len(buf) // 512
        for attempt in range(RETRIES + 1):
            try:
                self._write(lba, mv, n)
                if self.verify:
                    self._verify(lba, mv, n)
                return
            except OSError as e:     # SDError, or v1.30's EIO when the SPI lost a byte
                if attempt == RETRIES:
                    raise SDError("write failed at lba %d: %s" % (lba, e))
                self.write_errors += 1
                self._recover()

    def ioctl(self, op, arg):
        if op == 4:
            return self.blocks
        if op == 5:
            return 512
        return 0


def card_present():
    return Pin(SD_DET, Pin.IN, Pin.PULL_UP).value() == 1


def mount(path="/sd", baud=24_000_000, verify=False):
    sd = SDSPI(baud, verify=verify)
    try:
        os.umount(path)
    except OSError:
        pass
    os.mount(os.VfsFat(sd), path)
    return sd
