# Drivers

## MicroPython v1.30
The two video drivers, `dvi_rp2_hstx_frame_sync_v2.py` and `dvi_rp2_hstx_audio.py`, were updated on Dec 31, 2026 for
**MicroPython v1.30.0**, the first official release with `rp2.HSTX`. On an Adafruit Fruit Jam, use the official
[SparkFun IoT RedBoard RP2350 build](https://micropython.org/download/SPARKFUN_IOTREDBOARD_RP2350/).

- v1.30 changed part of the HSTX class from methods to attributes, so the earlier versions of these drivers stop with an
  error on it. These versions detect which kind the firmware has, so they should also still work on the older custom
  1.27 build. That hasn't been re-tested on a board.
- Both drivers were run on a Fruit Jam with v1.30.0. The games in [`apps/`](../apps) were written on 1.27 and haven't all
  been re-tested on v1.30. If one fails, please open an issue.
- If you compile files yourself, use `mpy-cross` from v1.30. Version 1.27 miscompiles some Viper code.
- Updating the firmware can erase files on the board, so back them up first.
