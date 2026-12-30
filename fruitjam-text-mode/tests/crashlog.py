# crashlog.py - find out why an RP2350 program froze. For testing; needs nothing else.
#   import crashlog; crashlog.report()      # after a restart: what happened last time
#   crashlog.arm(); ...; crashlog.disarm()  # catch processor faults on both cores; disarm before exit
#   crashlog.mark(phase, count)             # what the program is doing, readable after any restart
# A fault is saved in the POWMAN scratch registers and the board restarts at once. A hang without a fault
# needs the program's own watchdog; then only the marks are there. CODE is fault.s.
import machine
from uctypes import addressof
CODE = bytearray(b'\x1e\xf0\x04\x0f\x0c\xbf\xef\xf3\x08\x80\xef\xf3\t\x80\x0cI\x0cJ\n`\x88a\x0cK\x1ah\xca`\x1ai\naO\xf0PC\x1ahJa\x82iJ`Bi\x8a`\xc2i\xcaa\x05KO\xf0\x00B\x1a`\xfe\xe7\x00\x00\xb0\x00\x10@\x01\xd0\xa5\xc4(\xed\x00\xe0\x00\x80\r@')
_m = machine.mem32
_P = 0x401000B0                     # POWMAN scratch 0-7
_W = 0x400D8010                     # watchdog scratch 1-3 (0 is used by boot.py)
_VEC = 0x2000000C                   # HardFault entry of the vector table in SRAM
_old = 0


def arm():
    global _old
    if _m[0xE000ED08] & 0xFFFFFFFF != 0x20000000:
        raise RuntimeError('vector table is not where expected')
    clear()
    if not _old:
        _old = _m[_VEC]
    _m[_VEC] = addressof(CODE) | 1


def disarm():
    global _old
    if _old:
        _m[_VEC] = _old
        _old = 0


def mark(phase, count):
    _m[_W] = phase
    _m[_W + 4] = count


def clear():
    for i in range(8):
        _m[_P + 4 * i] = 0
    for i in range(3):
        _m[_W + 4 * i] = 0


def report():
    r = [_m[_P + 4 * i] & 0xFFFFFFFF for i in range(8)]
    c = _m[0x4010002C] & 0xFFFFFFFF
    why = [n for b, n in ((16, 'power-on'), (17, 'brownout'), (18, 'reset button'), (19, 'debugger'), (20, 'rescue'),
           (21, 'watchdog (powman)'), (22, 'watchdog (powman async)'), (23, 'watchdog (swcore)'), (24, 'switched core off'),
           (25, 'watchdog (rsm)'), (26, 'power glitch detector'), (27, 'hazard')) if c >> b & 1]
    print('last chip reset: %08x %s | watchdog reason %d' % (c, why, _m[0x400D8008] & 3))
    print('last mark: phase %d, count %d' % (_m[_W], _m[_W + 4]))
    if r[0] == 0xC4A5D001:
        f = r[3]
        what = [n for b, n in ((0, 'execute denied'), (1, 'access denied'), (8, 'instruction fetch'), (9, 'bad data address'), (10, 'imprecise bus error'),
                (12, 'stacking'), (16, 'undefined instruction'), (17, 'invalid state'), (18, 'bad return'), (19, 'no FPU'), (20, 'stack overflow'),
                (24, 'unaligned'), (25, 'divide by zero')) if f >> b & 1]
        print('FAULT on core %d: PC %08x LR %08x address %08x status %08x %s, SP %08x, xPSR %08x' % (r[5], r[1], r[2], r[4], f, what, r[6], r[7]))
        return True
    print('no processor fault recorded')
    return False
