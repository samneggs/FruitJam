#!/usr/bin/env python3
"""Copy files to /sd/ember on the board's SD card: push_sounds.py [file ...]
With no names it sends every sound and the compiled game, ../ember.mpy.

Needs `pip install mpremote`, and sd_spi.py on the board. Much faster than `mpremote cp`: raw 16 KB blocks over
USB, SHA-256 checked on what the card gives back, and only then is the old file replaced.
Set PORT if the board is not /dev/ttyACM0.
It stops whatever is running on the board. Writes nothing to flash."""
import hashlib, os, pathlib, sys, time
from mpremote.transport_serial import SerialTransport
here = pathlib.Path(__file__).resolve().parent
files = [pathlib.Path(a) for a in sys.argv[1:]] or sorted(here.glob('*.wav')) + [here.parent / 'ember.mpy']
BLK = 16384
RX = f'''
import sys, os, micropython, hashlib, sd_spi
sd_spi.mount('/sd')
if 'ember' not in os.listdir('/sd'): os.mkdir('/sd/ember')
b = bytearray({BLK}); m = memoryview(b)
def rx(tmp, n):
    i = sys.stdin.buffer; o = sys.stdout
    micropython.kbd_intr(-1)
    try:
        with open(tmp, 'wb') as f:
            o.write('R')
            while n:
                k = min(n, {BLK}); p = 0
                while p < k: p += i.readinto(m[p:k])
                f.write(m[:k]); n -= k
                o.write('K')
    finally:
        micropython.kbd_intr(3)
def sha(tmp):
    h = hashlib.sha256()
    with open(tmp, 'rb') as f:
        while True:
            k = f.readinto(b)
            if not k: return h.digest().hex()
            h.update(m[:k])
'''
t = SerialTransport(os.environ.get('PORT', '/dev/ttyACM0'), 115200)
t.enter_raw_repl(soft_reset=True)
try:
    t.exec(RX)
    t.serial.timeout = 10
    for f in files:
        data = f.read_bytes(); dst = '/sd/ember/' + f.name; tmp = dst + '.tmp'; t0 = time.time()
        t.exec_raw_no_follow(f'rx({tmp!r}, {len(data)})')
        def ack(c):
            r = t.serial.read(1)
            if r != c: sys.exit(f'{f.name}: transfer failed: {r + t.serial.read(400)!r}')
        ack(b'R')
        for i in range(0, len(data), BLK):
            t.serial.write(data[i:i + BLK]); ack(b'K')
        _, err = t.follow(10)
        if err: sys.exit(err.decode())
        dt = time.time() - t0
        t.exec_raw_no_follow(f'print(sha({tmp!r}))')
        got, err = t.follow(20 + len(data) // 200_000)
        if err: sys.exit(err.decode())
        if got.decode().strip() != hashlib.sha256(data).hexdigest(): sys.exit(f'{f.name}: SHA-256 mismatch, old file kept')
        t.exec(f'''
try: os.remove({dst!r})
except OSError: pass
os.rename({tmp!r}, {dst!r})''')
        print(f'{dst}: {len(data)} bytes, {len(data) / dt / 1000:.0f} KB/s, checked in {time.time() - t0 - dt:.1f} s', flush=True)
    t.exec("os.umount('/sd')")
finally:
    t.exit_raw_repl()
    t.close()
