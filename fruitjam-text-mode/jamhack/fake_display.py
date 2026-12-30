# A stand-in for TextDisplay on the PC, used by preview_game.py
# Run torch_room.py on the PC with a stand-in display, and save pictures: preview.py frame...
import ctypes, subprocess, sys, types
import numpy as np
from PIL import Image
src = open('../driver/hstx_text.py').read()
pre = src[src.index('BLACK, BLUE'):src.index('class TextDisplay')]
pre = pre[:pre.index('@micropython')] + pre[pre.index('def _sram'):]
class FB:
    MONO_HLSB = 0
    class FrameBuffer:
        def __init__(s, *a): pass
        def fill(s, v): pass
        def text(s, *a): pass
ns = {'framebuf': FB, 'addressof': id}; exec(pre, ns)
class TextDisplay:
    def __init__(s, *a, palette=None, **k):
        s.cols, s.rows, s.height = 100, 40, 15
        s.chars, s.attrs = bytearray(b' ' * 4000), bytearray(4000); s._rowmap = bytearray(range(40))
        s.font = ns['make_font'](15); s.pal = list(palette); s.attr = 7
    def set_color(s, i, v): s.pal[i] = v
    def define_char(s, c, g): assert len(g) == 15; s.font[c * 16:c * 16 + 15] = g
    def color(s, f, b=0): s.attr = f | b << 4
    def a(s, f, b): return s.attr if f is None else f | b << 4
    def fill(s, x, y, w, h, ch=32, fg=None, bg=0):
        ch = ch if isinstance(ch, int) else ord(ch)
        for r in range(max(y, 0), min(y + h, 40)):
            for c in range(max(x, 0), min(x + w, 100)):
                o = s._rowmap[r] * 100 + c; s.chars[o] = ch; s.attrs[o] = s.a(fg, bg)
    def cls(s): s.fill(0, 0, 100, 40)
    def put(s, x, y, m, fg=None, bg=0):
        for i, c in enumerate(m if not isinstance(m, str) else map(ord, m)): s.fill(x + i, y, 1, 1, c, fg, bg)
    def num(s, x, y, v, w, fg=None, bg=0, decimals=0): s.put(x, y, str(v).rjust(w), fg, bg)
    def box(s, x, y, w, h, fg=None, bg=0):
        s.fill(x, y, w, 1, 0xC4, fg, bg); s.fill(x, y + h - 1, w, 1, 0xC4, fg, bg)
        s.fill(x, y, 1, h, 0xB3, fg, bg); s.fill(x + w - 1, y, 1, h, 0xB3, fg, bg)
        for i, j, c in ((x, y, 0xDA), (x + w - 1, y, 0xBF), (x, y + h - 1, 0xC0), (x + w - 1, y + h - 1, 0xD9)): s.fill(i, j, 1, 1, c, fg, bg)
    def scroll(s, a=0, b=40):
        m = s._rowmap; old = m[a]; s.chars[old * 100:old * 100 + 100] = b' ' * 100; s.attrs[old * 100:old * 100 + 100] = bytes([s.attr]) * 100
        m[a:b - 1] = m[a + 1:b]; m[b - 1] = old
    def image(s):
        im = np.zeros((600, 800, 3), np.uint8)
        q = [((v >> 16 & 0xE0) * 255 // 224, (v >> 8 & 0xE0) * 255 // 224, (v & 0xC0) * 255 // 192) for v in s.pal]
        for r in range(40):
            for c in range(100):
                o = s._rowmap[r] * 100 + c; g = s.font[s.chars[o] * 16:s.chars[o] * 16 + 15]; at = s.attrs[o]
                for y in range(15):
                    for x in range(8): im[r * 15 + y, c * 8 + x] = q[at & 15] if g[y] >> (7 - x) & 1 else q[at >> 4]
        return Image.fromarray(im)
