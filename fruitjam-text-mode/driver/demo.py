# Character display demo: live text reflow, a scrolling log, palette and glyph animation.
# The main loop allocates nothing: it runs with the heap locked, so an allocation would be an error.
# Ctrl-C stops it. Set RUN_MS to stop by itself.
import gc, micropython, time
from hstx_text import *

MODE = '800x600'            # or '640x480'
HEIGHT = 15                 # 8 to 16 lines per character
RUN_MS = 0

TEXT = ('This paragraph is stored once, as plain text. Changing the column width only works out new '
        'line breaks and writes characters: no pixels are ever drawn by the program. The second '
        'core turns each row of characters into pixels just before the beam reaches it, so there '
        'is no bitmap anywhere, only a ring of a few scanlines.')

t = TextDisplay(MODE, HEIGHT)
W, H = t.cols, t.rows
PANEL = 7 if H < 40 else 10         # rows of reflowing text
LOG = 15 + PANEL + 2                # first row of the log box


def static():
    t.color(LIGHT_GRAY, BLACK)
    t.cls()
    t.put(0, 0, (' FRUIT JAM TEXT MODE  %dx%d characters of 8x%d ' % (W, H, t.height)) + ' ' * W, BLACK, CYAN)
    t.put(2, 2, 'Characters', YELLOW)
    for c in range(32, 256):
        t.put(2 + (c - 32) % 32, 3 + (c - 32) // 32, bytes([c]), LIGHT_GREEN)
    t.put(38, 2, 'Colors', YELLOW)
    for a in range(256):
        t.put(38 + (a & 15) * 2, 3 + (a >> 4) // 2, b'Aa' if not (a >> 4) & 1 else b'', a & 15, a >> 4)
    t.put(2, 12, 'Palette and glyph animation', YELLOW)
    t.put(2, 13, '█' * 24, 13)
    t.put(28, 13, b'\x80' * 24, LIGHT_CYAN)
    t.fill(1, 15, W - 2, PANEL + 2, ' ', WHITE, BLUE)
    t.box(1, 15, W - 2, PANEL + 2, WHITE, BLUE)
    t.box(0, LOG, W, H - LOG - 1, LIGHT_GRAY)
    t.put(3, LOG, ' Log: scrolls by changing the row map ', YELLOW)


locked = False
k = y = fg = 0                      # new names inside the loop could make the globals dict grow
try:
    static()
    start = time.ticks_ms()
    n = 0
    width, dw = W - 8, -1
    top, bottom = LOG + 1, H - 2
    glyph = bytearray(t.height)
    t.fill(0, H - 1, W, 1, ' ', BLACK, LIGHT_GRAY)
    t.put(1, H - 1, 'core 1 load       %  slowest row      us  late rows', BLACK, LIGHT_GRAY)
    gc.collect()
    micropython.heap_lock()
    locked = True
    while not RUN_MS or time.ticks_diff(time.ticks_ms(), start) < RUN_MS:
        t.wait_frame()
        n += 1
        k = n * 4 & 255
        t.set_color(13, (k << 16) | ((255 - k) << 8) | 0x80)
        for y in range(t.height):
            glyph[y] = 0x11 << ((n >> 3) + y & 3)
        t.define_char(0x80, glyph)
        if n % 6 == 0:
            width += dw
            if width <= 30 or width >= W - 8:
                dw = -dw
            t.fill(3 + width, 16, W - 7 - width, PANEL, ' ', WHITE, BLUE)
            t.wrap(3, 16, width, PANEL, TEXT, WHITE, BLUE)
        if n % 10 == 0:
            t.scroll(top, bottom)
            t.put(0, bottom - 1, '│', LIGHT_GRAY)
            t.put(W - 1, bottom - 1, '│', LIGHT_GRAY)
            fg = n // 10 % 15 + 1
            t.put(2, bottom - 1, 'event        at         ms', fg)
            t.num(8, bottom - 1, n // 10, 6, fg)
            t.num(18, bottom - 1, time.ticks_ms(), 9, fg)
        if n % 60 == 0:
            t.num(14, H - 1, t.load(), 5, BLACK, LIGHT_GRAY, 1)
            t.num(34, H - 1, t.slowest(), 4, BLACK, LIGHT_GRAY)
            t.num(53, H - 1, t.late(), 5, BLACK, LIGHT_GRAY)
except KeyboardInterrupt:
    pass
finally:
    if locked:
        micropython.heap_unlock()
    s = t.stats()
    t.close()
    print('frames %d, late rows %d, slowest row %.1f us, core 1 load %.1f%%, main loop passes %d' % (s + (n,)))
