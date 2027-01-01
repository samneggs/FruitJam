# Text mode for the RP2350, without a framebuffer

A character display for MicroPython on the Adafruit Fruit Jam and other RP2350 boards with HSTX video, plus
**JamHack: Ember Halls**, a torchlit roguelike that runs on it.

![JamHack](docs/jamhack.png)

- **100x40 characters at 800x600**, or 80x32 at 640x480, in 16 colors. Any character height from 8 to 16 lines.
- **No bitmap anywhere.** Core 1 turns characters into pixels just ahead of the beam. An 800x600 screen at one
  byte per pixel would need 480 KB; this uses about 126 KB of SRAM, code included, or 177 KB with sound.
- **HDMI sound**: up to 8 WAVs mixed at once.
- **Native text functions** (C++ and assembly) that allocate nothing, so a main loop can run without the
  garbage collector.

```python
from hstx_text import *
t = TextDisplay()
t.print('Hello', fg=YELLOW, bg=BLUE)
t.put(10, 5, 'at x=10, y=5')
```

## Install
Run these from this folder. Use the official **MicroPython v1.30.0**
[SparkFun IoT RedBoard RP2350 build](https://micropython.org/download/SPARKFUN_IOTREDBOARD_RP2350/), which also runs on a Fruit Jam.
JamHack was run on it with the files in `lib/`. This was developed on a custom 1.27.0 build; stock 1.27 has no `rp2.HSTX`.
If you have an earlier copy, update `lib/`: its old video driver fails on v1.30. The compiled files only run on the
RP2350's Arm cores.

```bash
mpremote mkdir :/lib            # skip if it exists
mpremote cp lib/* :/lib/        # overwrites files of the same names
mpremote run driver/hello.py
```

[driver/README.md](driver/README.md) has the full guide: fonts, sound, limits and how it works.

## JamHack
Eight floors down, a drake sleeps on the Amulet of Embers. The game and its sounds (7 MB) live on an SD card; only a
small launcher goes in flash. It uses an Adafruit seesaw gamepad at I2C address 0x53.

```bash
python3 jamhack/sounds/push_sounds.py       # game and sounds to /sd/ember; needs: pip install mpremote
mpremote cp jamhack/jamhack.py :/
mpremote exec --no-follow "import jamhack; jamhack.main()"
```

START opens the settings: music or dungeon sounds, effects, separate volumes, torch flicker and a demo.

## Folders
| | |
|---|---|
| `lib/` | everything to copy to the board |
| `driver/` | source, guide and examples for the text display |
| `jamhack/` | the game: rules and drawing in `game.cpp`, main program in `ember.py`. `build_game.py` builds it, `preview_game.py` tests it on a PC, `sim.cpp` has a bot play it |
| `tests/` | `run_stress.py` loads everything at once and checks for damage; `crashlog.py` records processor faults |
| `tools/` | builds the native code; needs `arm-none-eabi-gcc` and `mpy-cross` |

## Known issue
Two early versions, at 640x480, stopped after 13 to 18 minutes with a blank screen and no USB. The cause was never found.
The renderer has changed since, and it hasn't happened again: the stress test ran 10 minutes at 640x480 and 5 at 800x600
without an error. For a program that must stay up, use `machine.WDT`. If you see this freeze, `tests/crashlog.py` can help
find out why.

640x480 runs the chip at 246 MHz and 800x600 at 200 MHz, both above its rated 150 MHz.

## License
[MIT](LICENSE), (c) 2026 samneggs, except the files and data from others listed in [THIRD_PARTY.md](THIRD_PARTY.md):
the video driver and helpers, the fonts and the music samples.
