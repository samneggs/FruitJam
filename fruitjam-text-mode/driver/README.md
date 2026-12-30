# Character display without a framebuffer

`hstx_text.py` is the whole library, native code and fonts included; `../lib/hstx_text.mpy` is the same
thing compiled, and the better one to install (use one or the other, not both). It needs the other files in
`../lib`, except `gamepadfast.py` and `sd_spi.py`.

```python
from hstx_text import *
t = TextDisplay()               # 100x40 in 8x15; TextDisplay('640x480', 16) gives 80x30
t.print('Hello', fg=YELLOW, bg=BLUE)
t.put(10, 5, 'at x=10, y=5')
t.wrap(2, 8, 40, 10, long_text, WHITE)      # word wrap into 40x10; returns the rows needed
t.chars[t.offset(0, 0)] = 65    # direct access; t.attrs is fg | bg << 4
t.close()
```

Any height from 8 to 16 works. If it doesn't divide the screen, the spare lines are left black,
half above and half below.

| Height | 640x480 | 800x600 | Built-in font |
|---|---|---|---|
| 8 | 80x60 | 100x75 | firmware 8x8 |
| 9 | 80x53 | 100x66 | firmware 8x8, one line of extra space |
| 10 | 80x48 | 100x60 | firmware 8x8, two rows doubled |
| 11 | 80x43 | 100x54 | as 10, one line of extra space |
| 12 | 80x40 | 100x50 | X11 Fixed 8x13, less a blank line |
| 13 | 80x36 | 100x46 | as 12, one line of extra space |
| 14 | 80x34 | 100x42 | Terminus Bold, less two lines (only the backquote changes) |
| 15 (default) | 80x32 | 100x40 (default) | Terminus Bold, less its blank last line |
| 16 | 80x30 | 100x37 | Terminus Bold 8x16 |

Your own font: `TextDisplay('800x600', 15, font='my.fnt')`, a file name or bytes. Height bytes per
character, top line first, bit 7 = left pixel; 95 characters starting at space, or up to 256 from code 0.

How it works: the driver is given an 8-line "framebuffer". `_patch()` repoints its
per-scanline DMA blocks to cycle through a ring two character rows high. Core 1 (`textgen.cpp`, `row.s`) reads the
DMA position and expands each character row while the previous one is being shown. The text
functions are native too, and run on the calling core.

Renderers compared on the board, 80 cells of 8x8, slowest row in cycles at 246 MHz:

| | one color | new color every 8 cells | every cell |
|---|---|---|---|
| C++ | 12446 | 12455 | 12450 |
| assembly (used) | 6782 | 7594 | 13792 |
| assembly + SIO interpolators | 7263 | 8102 | 14251 |

The interpolators lose because UBFX already extracts a glyph nibble in one cycle. To repeat it, build
with `-DASMROW=0`, or `-Wa,--defsym,INTERP=1`.

## Without the garbage collector
Everything except `print()`, `stats()` and `load_font()` is allocation-free, so a frame loop can run
under `micropython.heap_lock()`, as `demo.py` does. Build strings before the loop, and show numbers
with `t.num(x, y, value, width)`, which formats them natively (`decimals=1` shows 96 as 9.6).

## Sound
```python
t = TextDisplay(sound=True)         # HDMI with sound; volume=10 (percent) by default
boom = t.load_wav('/boom.wav')      # PCM, 8 or 16 bit, any rate; add_sound() takes samples from memory
t.play(boom)                        # over any others, up to 8; t.play(boom, 50, loop=True) at half volume
t.change(boom, 30)                  # new volume for one that is already playing
t.stop(boom)                        # t.stop() stops everything
t.volume(20)                        # overall, 0-100
```
Uses `hdmi_mixer2.mpy` unmodified, in an interrupt on core 0. Tested at 800x600 and 640x480: picture
and sound both good, no late rows and no dropouts after startup. Cost: 51 KB of SRAM and about 11% of core 0.
`play()`, `stop()` and `volume()` don't allocate. WAVs stay in memory (44 KB per second at 22 kHz), so load
them before the main loop.

## Pixel feed
The video driver sends 8-bit pixels to the HSTX one per FIFO word, so only 8 pixels are ever queued.
At 800x600 that made one test monitor (a W156F1) blank every minute or so. `_patch()` and `_resume()` change
it to 4 pixels per word (32 queued), and the blanking stopped. The lowest queue level seen went from 5
pixels to 24. Pin drive, clock speed and HDMI mode were tried first and did not help.

Limits
- Core 1 is fully occupied. Create the display early, while SRAM is free.
- One `TextDisplay` per run. The video driver itself runs at 79 Hz if begun twice without a soft reset.
- Writing files to flash pauses core 1, so the picture is wrong until the write ends. It then recovers.

`stats()` returns frames, late rows, slowest row in us and core 1 load. Late rows should stay at 0.

After changing `textgen.cpp` or `row.s`, run `./build.sh`: it tests on the PC, compiles and re-embeds.
`hello.py` is the smallest example, `demo.py` the demo, and `board_test.py` checks one mode on the board.
