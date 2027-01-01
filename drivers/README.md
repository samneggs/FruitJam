# Drivers

## MicroPython v1.30
The two video drivers, `dvi_rp2_hstx_frame_sync_v2.py` and `dvi_rp2_hstx_audio.py`, were updated on Dec 31, 2026 for
**MicroPython v1.30.0**, the first official release with `rp2.HSTX`. On an Adafruit Fruit Jam, use the official
[SparkFun IoT RedBoard RP2350 build](https://micropython.org/download/SPARKFUN_IOTREDBOARD_RP2350/).

- v1.30 changed part of the HSTX class from methods to attributes, so the earlier versions of these drivers stop with an
  error on it. These versions detect which kind the firmware has, so they should also still work on the older custom
  1.27 build. That hasn't been re-tested on a board.
- Both drivers were run on a Fruit Jam with v1.30.0. So were the games in [`apps/`](../apps) and the
  [raytracer](../raytracer): each was started and kept drawing for several seconds. That was checked over
  USB, not by playing them through or listening to the sound.
- **Fluid FM doesn't start on v1.30 yet.** It needs a single 365 KB block of SRAM, and v1.30 leaves 347 KB. Use the 1.27
  build for it.
- On any firmware, two files need a small change to run by themselves: `landscape_dvi2.py` needs `import machine` at the
  top, and `starcastle_boot.py` needs `main()` at the end.
- If you compile files yourself, use `mpy-cross` from v1.30. Version 1.27 miscompiles some Viper code.
- Updating the firmware can erase files on the board, so back them up first.
