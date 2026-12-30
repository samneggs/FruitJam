# Files and data from others

| What | Where | From | License |
|---|---|---|---|
| Video driver | `lib/dvi_rp2_hstx_audio_v2.mpy` | modified from SparkFun's Red Vision `dvi_rp2_hstx.py`, itself partly derived from CircuitPython's `Framebuffer_RP2350.c` | MIT, (c) 2025 SparkFun Electronics; (c) 2023 Scott Shawcroft for Adafruit Industries |
| Helpers | `lib/colors.py`, `lib/memory.py` | SparkFun Red Vision | MIT, (c) 2025 SparkFun Electronics |
| Font, 14 to 16 lines | inside `hstx_text` | Terminus Font Bold 8x16, characters 32-126, converted | SIL OFL 1.1, (c) 2010 Dimitar Toshkov Zhekov, Reserved Font Name "Terminus Font": [text](licenses/OFL-1.1-Terminus-Font.txt) |
| Font, 12 and 13 lines | inside `hstx_text` | X11 "Fixed" 8x13 | public domain |
| Music | `jamhack/sounds/music.wav` | composed for this game by `make_sounds.py`, played with instrument samples from TimGM6mb.sf2 | the samples are GPL-2, (c) 2004 Tim Brechbill, 2010 David Bolton: [text](licenses/GPL-2-TimGM6mb.txt) |

The 8 to 11 line fonts are read from the MicroPython firmware at run time. Every other sound is synthesized by
`make_sounds.py` and uses no samples.

## MIT license text, for the SparkFun and Adafruit parts
Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
