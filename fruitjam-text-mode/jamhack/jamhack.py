# JamHack: Ember Halls launcher. The game, its sounds and settings are on the SD card in /sd/ember.
# From the REPL: import jamhack; jamhack.main()
import os, sys


def main():
    try:
        os.stat('/sd/ember')
    except OSError:
        try:
            import sd_spi
            sd_spi.mount('/sd')
            os.stat('/sd/ember')
        except OSError as e:
            print('JamHack needs its SD card (/sd/ember):', e)
            return
    if '/sd/ember' not in sys.path:
        sys.path.insert(0, '/sd/ember')
    import ember
    ember.main()


if __name__ == '__main__':
    main()
