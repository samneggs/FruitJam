# stress.py - try to break hstx_text: text, sound, memory, garbage collection, USB, flash and I2C all at once,
# checking for corruption and late rows. Watchdog and crash recorder on: after a failure, crashlog.report().
# The runner (run_stress.py) puts MODE, HEIGHT, SOUND and SECS in front.
import array, gc, hashlib, machine, os, random, time
import crashlog
from uctypes import addressof, bytes_at
crashlog.arm()
from hstx_text import *
t = TextDisplay(MODE, HEIGHT, sound=SOUND, volume=30)
W, H = t.cols, t.rows
rnd = random.randrange
snd = []
if SOUND:
    for f in (330, 440, 554, 659):
        n = 16000 * 250 // 1000
        b = array.array('h', bytes(2 * n))
        for i in range(n):
            b[i] = ((i * f * 65536 // 16000 & 0xFFFF) - 32768) * (n - i) // n // 4      # soft saw, fading
        snd.append(t.add_sound(b, n, 16000))
gc.collect()
sram = []                                           # pattern blocks in SRAM: any stray write shows up
for i in range(6):
    b = bytearray(16384)
    sram.append(b)
ps = [bytearray(262144) for i in range(4)]          # and in PSRAM
pat = [bytes([(i * 37 + k * 101 + 13) & 255 for i in range(4096)]) for k in range(4)]
where = ['%02x' % (addressof(b) >> 24) for b in sram + ps]
def paint(b, k):
    m = memoryview(b)
    for o in range(0, len(b), 4096): m[o:o + 4096] = pat[k]
def bad(b, k):
    m = memoryview(b)
    return sum(m[o:o + 4096] != pat[k] for o in range(0, len(b), 4096))
kind = [0] * len(sram + ps)
for i, b in enumerate(sram + ps): paint(b, 0)
d = t.display
dma0 = hashlib.sha256(bytes_at(d._cb_addr, d._cb_words * 4)).digest()
code0 = hashlib.sha256(t._code).digest()
font0 = hashlib.sha256(t.font).digest()
NAMES = [f for f in os.listdir('/') if os.stat('/' + f)[0] & 0x8000 and 4000 < os.stat('/' + f)[6] < 60000][:8]
files = {}
try:
    import gamepadfast; pad = gamepadfast.Gamepad()
except Exception as e: pad = None; print('no gamepad', e)
ticks = [0]
def tick(x): ticks[0] += 1; [0] * 20                # a Python timer that allocates, like many programs have
tm = machine.Timer(period=7, mode=machine.Timer.PERIODIC, callback=tick)
err = {}
def oops(k): err[k] = err.get(k, 0) + 1; print('ERROR', k)
junk = []
wd = machine.WDT(timeout=8000)
WORDS = 'the drake sleeps under a black pool while eight cold torches gutter and somewhere a chain is dragged over stone'
def text():
    k = rnd(8); x, y, w, h = rnd(-5, W + 5), rnd(-3, H + 3), rnd(0, W + 9), rnd(0, H + 5); fg, bg = rnd(16), rnd(16)
    if k == 0: t.print(WORDS[rnd(60):], rnd(1 << 29), fg=fg, bg=bg)
    elif k == 1: t.put(x, y, WORDS, fg, bg)
    elif k == 2: t.fill(x, y, w, h, 32 + rnd(224), fg, bg)
    elif k == 3: t.box(x, y, w, h, fg, bg)
    elif k == 4: a = rnd(H - 1); t.scroll(a, a + 1 + rnd(H - a))
    elif k == 5: t.wrap(max(x, 0) % W, max(y, 0) % H, 1 + rnd(W), 1 + rnd(H), WORDS, fg, bg)
    elif k == 6: t.num(x, y, rnd(1 << 28) - (1 << 27), 1 + rnd(12), fg, bg)
    else: t.set_color(rnd(1, 16), rnd(1 << 24))
def memory():
    i = rnd(len(kind)); b = (sram + ps)[i]
    if bad(b, kind[i]): oops('memory ' + where[i])
    kind[i] = rnd(4); paint(b, kind[i])
def heap():
    for i in range(40): junk.append(bytearray(rnd(1, 3000)) if i & 1 else str(rnd(1 << 29)) * 3)
    if len(junk) > 600: del junk[rnd(300):]
    if rnd(6) == 0: gc.collect()
def flash():
    f = NAMES[rnd(len(NAMES))]; h = hashlib.sha256(open('/' + f, 'rb').read()).digest()
    if files.setdefault(f, h) != h: oops('flash ' + f)
def sound():
    if not SOUND: return
    k = rnd(6)
    if k < 4: t.play(snd[k], 60 + rnd(41))
    elif k == 4: t.stop(snd[rnd(4)])
    else: t.volume(25 + rnd(11))
def usb(): print('.' * rnd(400))
def i2c():
    if pad: pad.read()
def check():
    if hashlib.sha256(bytes_at(d._cb_addr, d._cb_words * 4)).digest() != dma0: oops('display DMA list')
    if hashlib.sha256(t._code).digest() != code0: oops('driver code')
    if hashlib.sha256(t.font).digest() != font0: oops('font')
    if sorted(t._rowmap) != list(range(H)): oops('row map')
JOBS = (text, text, text, memory, heap, flash, sound, usb, i2c, check)
print('START', MODE, HEIGHT, 'sound', SOUND, machine.freq() // 1000000, 'MHz; pattern blocks at', where, 'seconds', SECS)
start = last = time.ticks_ms(); n = 0; f0 = t.stats()[0]; t.reset_stats(); frame = f0
try:
    while time.ticks_diff(time.ticks_ms(), start) < SECS * 1000:
        k = rnd(len(JOBS)); crashlog.mark(k, n); JOBS[k](); n += 1; wd.feed()
        now = time.ticks_ms()
        if time.ticks_diff(now, last) > 5000:
            s = t.stats(); q = time.ticks_diff(now, start)
            if s[0] == frame: oops('core 1 stopped')
            frame = s[0]; last = now
            for y in range(3): t.fill(0, y, W, 1, 32, 15, 0)
            t.set_color(15, 0xFFFFFF); t.set_color(0, 0)
            t.put(2, 1, 'STRESS TEST %s  %d s  jobs %d  errors %d' % (MODE, q // 1000, n, sum(err.values())), 15, 0)
            print('\nAT %d s jobs %d fps %.2f late %d slowest %.0f us errors %s timer %d %s' % (q // 1000, n, (s[0] - f0) * 1000 / q, s[1], s[2], err, ticks[0], t.mixer.stats_line().split('|')[-1] if SOUND else ''))
finally:
    tm.deinit(); crashlog.disarm()
    s = t.stats(); t.close()
    print('\nFINISHED jobs', n, 'late', s[1], 'errors', err)
