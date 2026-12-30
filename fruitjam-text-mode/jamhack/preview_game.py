# Runs ember.py on the PC with a stand-in display, checks the controls and saves pictures in build/
import ctypes, os, subprocess
os.makedirs('build', exist_ok=True)
subprocess.run('g++ -std=c++17 -O1 -Wall -DHOST -fPIC -shared -o build/game.so game.cpp', shell=True, check=True)
exec(open('fake_display.py').read())
lib = ctypes.CDLL('./build/game.so')
class Engine:
    IO = 8
    keep = []
    def make(s):
        d = g['t']; n = lib.entry(None, 0, 0, 0); G = (ctypes.c_int * (n // 4))()
        p = ctypes.cast(G, ctypes.POINTER(ctypes.c_uint64))
        for i, b in enumerate((d.chars, d.attrs, d._rowmap)): k = (ctypes.c_uint8 * len(b)).from_buffer(b); s.keep.append(k); p[i] = ctypes.addressof(k)
        return G
    def call(s, op, arg=0): return lib.entry(g['G'], op, 0, arg)
import os, shutil
shutil.rmtree('build/sdtest', ignore_errors=True); os.makedirs('build/sdtest')         # stands in for the SD card
for f in os.listdir('sounds'):
    if f.endswith('.wav'): os.symlink(os.path.abspath('sounds/' + f), 'build/sdtest/' + f)
LOG = []; NAMES = []; LOOPS = {}
class Mix: STAT = [0]; ST_VOX = 0
TextDisplay.mixer = Mix
def load_wav(s, p): assert os.path.exists(p), p; NAMES.append(os.path.basename(p)[:-4]); return len(NAMES) - 1
def play(s, i, volume=100, loop=False):
    assert 0 < volume <= 40, volume; LOG.append((NAMES[i], volume))
    if loop: LOOPS[NAMES[i]] = volume
def stop(s, i=None): LOOPS.pop(NAMES[i])
def change(s, i, v): assert NAMES[i] in LOOPS; LOOPS[NAMES[i]] = v
TextDisplay.load_wav, TextDisplay.play, TextDisplay.stop, TextDisplay.change = load_wav, play, stop, change
fake = types.ModuleType('hstx_text'); fake.TextDisplay = TextDisplay; sys.modules['hstx_text'] = fake
sys.modules['micropython'] = types.ModuleType('micropython')
import time; clock = [777]; time.ticks_us = lambda: clock[0]
g = {'__name__': 'preview', 'Engine': Engine, 'SD': 'build/sdtest'}; exec(compile(open('ember.py').read(), 'ember.py', 'exec'), g)
I = lambda k: g['G'][g['I_' + k]]; n = [0]
def run(k, dx=0, dy=0, b=0xFF, st=False):
    for _ in range(k): g['frame'](n[0], dx, dy, b, st); n[0] += 1
def shot(name): g['t'].image().resize((1067, 600), Image.LANCZOS).save('build/%s.png' % name)
run(500); assert g['menu'] and not g['full']; run(200); assert g['full'] and not g['menu']; shot('g_full'); run(500)
run(2, b=0xFF ^ 0x20); assert g['menu'] and not g['full'] and not g['started'], 'a button brings the menu back'
run(40); assert g['demo'] and g['menu'] and I('TURNS') > 100 and LOOPS == {'music': 6} and LOG[0] == ('music', 6), (LOG, LOOPS); c = [x for x in LOG if x[0] == 'hurt' or x[0] == 'hit']; assert c and all(v == 9 for n, v in c) and len(LOG) > 60, 'the demo has effects, at the set volume'; shot('g_menu')
def area(x, y, w, h): d = g['t']; return [bytes(b[r * 100 + x:r * 100 + x + w]) for r in range(y, y + h) for b in (d.chars, d.attrs)]
box = area(16, 6, 44, 20); real = g['call']; seen = []           # the map must never draw inside the menu
def watch(op, arg=0):
    before = area(16, 6, 44, 20) if g['menu'] else None; r = real(op, arg)
    if before and op == g['OP_DRAW']: assert area(16, 6, 44, 20) == before, 'map drew over the menu'; seen.append(1)
    return r
g['call'] = watch; out = area(1, 1, 74, 5); run(300); assert g['menu'] and area(16, 6, 44, 20) == box and len(seen) > 90, 'menu is not steady'
def tap(**k): run(2, **k); run(2)
def demo_steps():                               # volumes of the demo's steps, once it has walked a while
    LOG.clear()
    for k in range(60):
        g['idle'] = 0; run(50); v = [v for n, v in LOG if n[:4] == 'step']
        if len(v) > 4: return set(v)
    return None
def go(k): 
    while g['sel'] != k: tap(dy=1)
go(1); tap(dx=1); assert LOOPS == {'dungeon': 6}, LOOPS
go(2); tap(dx=1); assert LOOPS == {'dungeon': 10}; tap(dx=-1); tap(dx=-1); assert LOOPS == {'dungeon': 4}
run(200, dx=-1); run(2); assert g['back_vol'] == 0 and LOOPS == {'dungeon': 0}; run(400, dx=1); run(2); assert g['back_vol'] == 10 and LOOPS == {'dungeon': 40}
go(1); tap(dx=1); assert LOOPS == {} and g['back'] == 0; tap(dx=1); assert LOOPS == {'music': 40}
go(4); LOG.clear(); tap(dx=1); assert g['fx_vol'] == 6 and ('hit', 13) in LOG, LOG; c = demo_steps(); assert c == {5}, ('demo follows the volume', c); tap(dx=-1); c = demo_steps(); assert c == {4}, c; tap(dx=1)
go(3); tap(dx=1); assert not g['effects']; turn = I('TURNS'); assert demo_steps() is None and not LOG, 'effects off silences the demo'; go(5); assert not LOG; m = g['mode']; tap(dx=1); assert g['mode'] == (m + 1) % 3
go(3); tap(b=0xFF ^ 0x20); assert g['effects']
go(6); tap(dx=1); q = I('TURNS'); run(200); assert I('TURNS') == q and not g['show_demo'], 'demo off'; shot('g_menu')
tap(dx=1); run(100); assert I('TURNS') > q; tap(dx=1)
run(1, st=True); run(25); assert not g['demo'] and not g['menu'] and I('TURNS') == 0 and I('DEPTH') == 1; shot('g_start')
assert open('build/sdtest/settings.txt').read() == '1 10 1 6 %d 0 0\n' % g['mode'], open('build/sdtest/settings.txt').read()
run(300); assert I('TURNS') == 0, 'time passes without input'
p = I('POTIONS'); run(20, b=0xFF ^ 0x04); assert I('POTIONS') == p - 1 and I('TURNS') == 1, 'LEFT acts once per press'
run(5); run(30, b=0xFF ^ 0x20); assert I('TURNS') > 5; print('rest turns', I('TURNS') - 1)
run(5); q = I('TORCHES'); run(3, b=0xFF ^ 0x40); assert I('TORCHES') == q; run(2)
q = I('TURNS'); tap(st=True); assert g['menu'] and not g['demo']; run(700); assert g['menu'], 'demo is off, so no takeover'; run(3, b=0xFF ^ 0x02); assert I('TURNS') == q, 'paused'; shot('g_pause')
run(2); tap(b=0xFF ^ 0x20); run(30); assert not g['menu'] and I('TURNS') == q, 'Continue keeps the game'
# Demo switched on during a game: it starts, takes the screen, and the game comes back exactly as it was
mine = bytes(g['GAME']); d0 = g['DEMO'][g['I_TURNS']]; tap(st=True); go(6); tap(dx=1); assert g['show_demo'] and g['demo'] and g['menu']
run(60); assert g['DEMO'][g['I_TURNS']] > d0, 'demo starts at once'; run(80); assert g['full']; run(600); assert g['DEMO'][g['I_TURNS']] > d0 + 60 or g['DEMO'][g['I_STATE']]
run(5, dx=1); assert g['menu'] and not g['demo'] and g['sel'] == 6 and g['show_demo'], 'stick brings the menu back'; run(3); go(0); tap(b=0xFF ^ 0x20); run(25)
now = bytes(g['GAME']); io = slice(4 * g['IO'], 4 * (g['IO'] + 40)); assert now[io.stop:io.stop + 9000] == mine[io.stop:io.stop + 9000] and I('TURNS') == q + 0 and not g['menu'], 'my game is untouched'
tap(st=True); go(6); tap(dx=1); assert not g['show_demo'] and not g['demo']; go(0); tap(b=0xFF ^ 0x20); run(25); print('demo during a game ok')
# Hits, fire and a dying torch must leave the palette and far-off light alone (calm flicker)
g['set_flicker'](1); run(60); G0 = g['G']; IX = lambda k: g['I_' + k]; d = g['t']; pal = list(d.pal); hero = (1 + I('PY')) * 100 + 1 + I('PX')
G0[IX('FLICKER')] = 0; run(3); base = bytes(d.attrs); bc = bytes(d.chars)
def changed(): return [i for i in range(4000) if d.attrs[i] != base[i] or d.chars[i] != bc[i]]
G0[IX('HEROFX')] = 1; g['flash'] = 10; run(3); assert changed() == [hero] and d.attrs[hero] == 0x8F and d.pal == pal, changed(); run(12); assert not changed()
g['burst'] = 60; run(3); c = changed(); shot('g_fire'); assert c and d.pal == pal; far = max(abs(i % 100 - hero % 100) for i in c); run(60); assert not changed(); print('fire lit', len(c), 'cells, up to', far, 'columns away')
sv = G0[IX('BURN')]; G0[IX('BURN')] = 15; run(3); lv = set()
for k in range(40): run(3); lv.add(bytes(d.attrs + d.chars)); assert d.pal == pal
c = {i for x in lv for y in lv for i in range(8000) if x[i] != y[i]}; c = {i % 4000 for i in c}; assert len(lv) > 1 and c; print('guttering touches', len(c), 'cells, up to', max(abs(i % 100 - hero % 100) for i in c), 'columns away'); G0[IX('BURN')] = sv; g['set_flicker'](g['mode'])
LOG.clear(); g['asked'] = 0; Mix.STAT[0] = 1; [g['fx'](3) for k in range(20)]; assert len(LOG) == 6, len(LOG)      # the background's channel stays free
Mix.STAT[0] = 7; g['asked'] = 0; g['fx'](3); assert len(LOG) == 6; Mix.STAT[0] = 0
moved = 0
for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
    x = I('PX'), I('PY'); run(40, *d); run(3); moved += (I('PX'), I('PY')) != x
assert moved, 'stick'
LOG.clear(); g['fx_vol'] = 5
for k in range(20000):                               # let the demo player finish this real game
    if I('STATE'): break
    a = g['call'](g['OP_BOT']); g['act'](a)
    if I('HITMON') and I('HEROFX') == 1 and 'fight' not in g: g['fight'] = 1; run(1); shot('g_fight')
    run(1)
    if I('DEPTH') == 4 and I('INSIGHT') > 1 and 'mid' not in g: g['mid'] = 1; run(3); shot('g_mid')
    if I('DEPTH') == 8 and I('INSIGHT') > 0 and 'deep' not in g: g['deep'] = 1; run(3); shot('g_deep')
assert I('STATE'); run(70); e = area(18, 10, 40, 10); run(60); assert area(18, 10, 40, 10) == e and b'killed' in b''.join(e) or I('STATE') == 2; shot('g_end'); from collections import Counter; print(Counter(n for n, v in LOG)); assert open('build/sdtest/settings.txt').read().split()[5] == str(g['best'])
print('ended', I('STATE'), 'depth', I('DEPTH'), 'score', I('SCORE'), 'best', g['best'])
run(1, st=True); run(2); assert I('STATE') == 0 and I('DEPTH') == 1 and not g['demo']; print('restart ok')
tap(st=True); go(7); tap(b=0xFF ^ 0x20); run(25); assert not g['menu'] and I('TURNS') == 0; print('new game from settings ok')
