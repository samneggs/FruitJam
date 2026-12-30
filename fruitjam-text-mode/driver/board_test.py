# Checks one mode on the board: mpremote run board_test.py      (one mode per run)
MODE, HEIGHT = '640x480', 10
import gc, time
import hstx_text as H
from uctypes import addressof
t = H.TextDisplay(MODE, HEIGHT)
c = t._ctx; W = t.cols; h = t.height; N = len(t.chars)
def row(y, n=W):
    o = t.offset(0, y); return bytes(t.chars[o:o + n])
def us(f, *a):
    q = time.ticks_us()
    for _ in range(20): f(*a)
    return time.ticks_diff(time.ticks_us(), q) // 20
try:
    # text functions
    t.write('a\tb\n' + 'z' * (W + 5) + '\rQ─')
    assert row(0, 9) == b'a       b' and row(1) == b'z' * W and row(2, 5) == b'Q\xc4zzz' and (t.x, t.y) == (2, 2)
    t.goto(0, t.rows - 1); t.write('last\nnew')
    assert row(t.rows - 2, 4) == b'last' and row(t.rows - 1, 4) == b'new ' and row(1, 5) == b'Q\xc4zzz'
    t.put(-2, 0, 'abcd', 14, 1); assert row(0, 2) == b'cd' and t.attrs[t.offset(0, 0)] == 0x1E
    assert t.wrap(3, 5, 10, 4, 'one two three four', 15) == 2 and row(5, 14)[3:] == b'one two    ' and row(6, 14)[3:] == b'three four '
    print('%s 8x%d %dx%d text ok' % (MODE, h, W, t.rows))
    line = 'x' * W; s = 'word ' * 60
    print('us: put row %d fill 40x20 %d box 50x30 %d scroll %d cls %d wrap 300 chars %d' % (us(t.put, 0, 0, line, 7), us(t.fill, 9, 9, 40, 20), us(t.box, 5, 5, 50, 30), us(t.scroll), us(t.cls), us(t.wrap, 0, 0, 50, 10, s)))
    # timing, with core 0 printing hard
    for i in range(N): t.chars[i] = i * 7 & 255; t.attrs[i] = i * 13 & 255
    time.sleep_ms(50); t.reset_stats(); f0 = c[H.C_FRAMES]; q = time.ticks_ms(); n = 0
    time.sleep_ms(300)
    while time.ticks_diff(time.ticks_ms(), q) < 1200:
        t.print('line', n, 'The quick brown fox', fg=n % 15 + 1); n += 1
        if n % 500 == 0: gc.collect()
    q = time.ticks_diff(time.ticks_ms(), q); s = t.stats()
    print('fps %.2f late %d worst row %.1f of %.0f us, load %.1f%%, %d printed lines/s' % ((s[0] - f0) * 1000 / q, s[1], s[2], 1e6 * h * t.rows / (s[0] - f0) / t.rows * q / 1000 / t.display._V_TOTAL_LINES, s[3], n * 1000 // q))
    # pixels: stop core 1, render rows with the same code, compare with a plain reference
    for i in range(N): t.chars[i] = i * 7 & 255; t.attrs[i] = i * 13 & 255
    c[H.C_STOP] = 1; time.sleep_ms(20)
    gs = 8 if h == 8 else 16; bad = 0
    for r in range(0, t.rows, 13):
        c[H.C_NEXT] = r; H._dispatch(c, 2, t._entry, 0); s = r % c[H.C_SLOTS] * h * W * 8
        for x in range(W):
            o = t.offset(x, r); a = t.attrs[o]; f = c[32 + (a & 15)] & 255; b = c[32 + (a >> 4)] & 255
            for y in range(h):
                g = t.font[t.chars[o] * gs + y]
                for k in range(8): bad += t._ring[s + (y * W + x) * 8 + k] != (f if g & (128 >> k) else b)
    print('wrong pixels', bad, ' SRAM: ring %d text %d font %d code %d' % (len(t._ring), 2 * N, len(t.font), len(t._code)))
finally:
    t.close()
