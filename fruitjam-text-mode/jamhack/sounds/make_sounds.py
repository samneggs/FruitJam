# Makes every sound of JamHack: Ember Halls on the PC: 22050 Hz 16-bit mono WAVs in this folder.
#   music.wav    64 s loop, a somber theme in D minor, from the instrument samples in TimGM6mb.sf2
#   dungeon.wav  48 s loop: wind, drips, chains, creaks, moans, a far-off door
#   the rest     game effects, synthesized
import struct, sys, wave
import numpy as np
R = 44100                                   # work at 44.1 kHz, save at half that
rng = np.random.default_rng(7)
OUT = sys.path[0] + '/'
T = lambda s: np.arange(int(s * R)) / R

# ---- filters, by FFT ----
def shape(x, f, circular=False):            # f(freqs) -> gain
    n = len(x) if circular else 2 * len(x)
    X = np.fft.rfft(x, n); return np.fft.irfft(X * f(np.fft.rfftfreq(n, 1 / R)), n)[:len(x)]
def band(x, lo, hi, circular=False, k=2):
    return shape(x, lambda f: 1 / np.sqrt(1 + (f / hi) ** (2 * k)) * (1 - 1 / np.sqrt(1 + (f / lo) ** (2 * k)) if lo else 1), circular)
def noise(s): return rng.standard_normal(int(s * R))
def reverb(x, secs, wet, dark=3000, circular=False, tail=True):
    h = noise(secs) * np.exp(-6.9 * T(secs) / secs); h = band(h, 120, dark); h[:int(.012 * R)] = 0
    h /= np.sqrt((h ** 2).sum())
    n = len(x) if circular else len(x) + len(h)
    y = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(h, n), n)
    y[:len(x)] = y[:len(x)] * wet + x[:n] * (1 - wet * .5); y[len(x):] *= wet
    return y if tail else y[:len(x)]
def add(buf, x, at, g=1.0):                 # wraps around, so loops have no seam
    i = (int(at * R) + np.arange(len(x))) % len(buf); np.add.at(buf, i, x * g)
def fade(x, a=.003, r=.03):
    x = x.copy(); a, r = int(a * R), int(r * R); x[:a] *= np.linspace(0, 1, a); x[-r:] *= np.linspace(1, 0, r); return x
def save(name, x, peak=.9, loop=False):
    x = shape(x, lambda f: (f < 10000).astype(float), loop)[::2]
    if not loop: x = fade(x, .003, .03)
    x = x / np.abs(x).max() * peak
    if loop: x = np.append(x, x[0])         # the mixer's loop is one sample shorter than the file
    w = wave.open(OUT + name + '.wav', 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
    w.writeframes((x * 32767).astype('<i2').tobytes()); w.close()
    print('%-8s %5.2f s %5d KB  rms %.3f' % (name, len(x) / 22050, len(x) * 2 // 1024, np.sqrt((x ** 2).mean())))

# ---- a small SoundFont player ----
class SF2:
    def __init__(s, path):
        d = open(path, 'rb').read(); s.c = {}
        def walk(a, b):
            while a < b - 8:
                k, n = d[a:a + 4], struct.unpack('<I', d[a + 4:a + 8])[0]
                if k in (b'RIFF', b'LIST'): walk(a + 12, a + 8 + n)
                else: s.c[k] = d[a + 8:a + 8 + n]
                a += 8 + n + (n & 1)
        walk(0, len(d)); s.pcm = np.frombuffer(s.c[b'smpl'], '<i2') / 32768
        rec = lambda k, f: [struct.unpack(f, s.c[k][i:i + struct.calcsize(f)]) for i in range(0, len(s.c[k]), struct.calcsize(f))]
        s.ph, s.pb, s.pg = rec(b'phdr', '<20sHHHIII'), rec(b'pbag', '<HH'), rec(b'pgen', '<HH')
        s.ih, s.ib, s.ig = rec(b'inst', '<20sH'), rec(b'ibag', '<HH'), rec(b'igen', '<HH'); s.sh = rec(b'shdr', '<20sIIIIIBbHH')
    def zones(s, bags, gens, a, b, last):
        base, out = {}, []
        for z in range(a, b):
            g = dict(base)
            for op, v in gens[bags[z][0]:bags[z + 1][0]]: g[op] = v if op in (43, 44, 41, 53, 54, 58) else v - 65536 if v > 32767 else v
            if last in g: out.append(g)
            elif z == a: base = g
        return out
    def note(s, prog, key, vel, dur):
        p = next(i for i, h in enumerate(s.ph) if h[1] == prog and h[2] == 0)
        ok = lambda g: all(g.get(k, 0x7F00) & 255 <= v <= g.get(k, 0x7F00) >> 8 for k, v in ((43, key), (44, vel)))
        out = np.zeros(1)
        for pz in filter(ok, s.zones(s.pb, s.pg, s.ph[p][3], s.ph[p + 1][3], 41)):
            i = pz[41]
            for z in filter(ok, s.zones(s.ib, s.ig, s.ih[i][1], s.ih[i + 1][1], 53)):
                v = lambda k, d=0: z.get(k, d) + (pz.get(k, 0) if k not in (54, 58) else 0)
                _, st, en, ls, le, rate, root, corr, _, _ = s.sh[z[53]]
                st += v(0) + 32768 * v(4); en += v(1) + 32768 * v(12); ls += v(2) + 32768 * v(45); le += v(3) + 32768 * v(50)
                root = z.get(58, root); tc = lambda k: 2 ** (max(v(k, -12000), -12000) / 1200)
                step = rate / R * 2 ** (((key - root) * v(56, 100) + v(51) * 100 + v(52) + corr) / 1200)
                rel = min(tc(38), 3); n = int((dur + rel) * R); pos = np.arange(n) * step
                if v(54) & 1 and le > ls: L = le - ls; q = ls - st; pos = np.where(pos >= q + L, q + (pos - q) % L, pos)
                else: n = min(n, int((en - st - 2) / step)); pos = pos[:n]
                x = np.interp(pos, np.arange(en - st), s.pcm[st:en]); t = np.arange(n) / R
                at, ho, de, su = tc(34), tc(35), tc(36), 10 ** (-min(max(v(37), 0), 1000) / 200)
                e = np.where(t < at, t / at, 10 ** (-np.maximum(t - at - ho, 0) / de * 5)); e = np.maximum(e, np.where(t < at, 0, su))
                e *= np.where(t > dur, 10 ** (-(t - dur) / rel * 5), 1); x *= e * 10 ** (-v(48) * .4 / 200) * (vel / 127) ** 1.5
                if len(x) > len(out): out = np.pad(out, (0, len(x) - len(out)))
                out[:len(x)] += x
        return out

def music():
    sf = SF2('/usr/share/sounds/sf2/TimGM6mb.sf2'); B = 1.0; N = int(64 * R)       # 16 bars of 4 beats, 60 a minute
    CELLO, BASS, STR, CHOIR, BELL, BOX, HARP, TIMP = 42, 43, 48, 52, 14, 10, 46, 47
    bus = {k: np.zeros(N) for k in ('pad', 'lead', 'far')}
    def n(b, prog, key, beat, dur, vel, g=1.0, soft=0):
        x = sf.note(prog, key, vel, dur * B)
        if soft: k = min(len(x), int(soft * R)); x[:k] *= np.sin(np.linspace(0, np.pi / 2, k)) ** 2
        add(bus[b], x, beat * B, g)
    # bass, then three upper voices moving by small steps
    chords = [(38, 57, 62, 65), (36, 57, 62, 65), (34, 58, 62, 65), (33, 57, 61, 64), (38, 57, 62, 65), (43, 58, 62, 67),
              (39, 58, 63, 67), (33, 57, 61, 67), (38, 57, 62, 65), (34, 58, 62, 65), (41, 57, 60, 65), (33, 55, 61, 64),
              (43, 55, 58, 62), (33, 57, 62, 65), (39, 55, 58, 63), (33, 55, 61, 64)]
    for i, (b, *up) in enumerate(chords):
        n('pad', BASS, b if b > 35 else b + 12, 4 * i, 4.1, 60, .8, .4); n('pad', STR, b + 12, 4 * i, 4.2, 58, .5, .9)
        for k in up: n('pad', STR, k, 4 * i, 4.3, 56, .5, 1.2)
        if i >= 4:
            for k in up[:2]: n('far', CHOIR, k, 4 * i, 4.4, 60, .42, 1.6)
    # a music box remembers the tune, with gaps
    for beat, k, d, v in ((1, 77, 1, 70), (2, 76, 1, 60), (3, 74, 2, 66), (7, 69, 1, 50), (9, 74, 1, 66), (10, 77, 1, 62), (11, 82, 2, 64), (13, 81, 1, 60),
                          (14, 76, 1, 54), (15, 73, 2, 58), (18, 77, 1, 62), (19, 76, 1, 54), (20.5, 79, 1.5, 62), (22.5, 74, 1, 52), (25, 79, 1, 60), (26, 75, 1, 56),
                          (27, 70, 1.5, 52), (29, 73, 1, 54), (30, 76, 2, 50), (49, 82, 1, 44), (50, 79, 1, 42), (57, 79, 1, 44), (58, 75, 1, 40), (61, 76, 1, 42), (62, 73, 1.5, 38)):
        n('far', BOX, k, beat, d, v, .75)
    # the cello takes it up in the second half
    for beat, k, d, v in ((32, 62, 2.5, 78), (34.5, 64, .5, 66), (35, 65, 1, 74), (36, 67, 1.5, 78), (37.5, 65, .5, 66), (38, 62, 2, 72), (40, 69, 2.5, 66), (42.5, 67, .5, 70),
                          (43, 65, 1, 74), (44, 64, 1.5, 76), (45.5, 61, 2.4, 70), (48, 58, 1.5, 72), (49.5, 62, .5, 66), (50, 67, 2, 80), (52, 65, 3, 76), (55, 62, 1, 66),
                          (56, 63, 2.5, 78), (58.5, 58, 1.4, 64), (60, 57, 1.5, 66), (61.5, 61, 2.4, 60)):
        n('lead', CELLO, k, beat, d + .12, v, .68, .12)
    for i in range(8, 16):                                                          # a slow harp under it
        b, *up = chords[i]
        for j, k in enumerate((b + 12, up[0], up[1], up[2], up[1] + 12, up[2], up[1], up[0])): n('far', HARP, k, 4 * i + j * .5, 1.5, 44 + 6 * (j == 0), .38)
    for beat, k, v in ((0, 50, 74), (16, 50, 60), (32, 50, 74), (28, 45, 50), (48, 43, 56)): n('far', BELL, k, beat, 5, v, .5)
    for beat, v in ((30, 40), (30.5, 46), (31, 54), (31.5, 62), (62, 38), (62.5, 44), (63, 52), (63.5, 60)): n('far', TIMP, 45, beat, 1, v, .5)
    mix = reverb(bus['pad'], 2.6, .45, 2600, True) + reverb(bus['lead'], 2.8, .5, 3200, True) + reverb(bus['far'], 3.6, .75, 3600, True)
    mix = band(mix, 55, 7500, True, 1); mix = np.tanh(mix / np.abs(mix).max() * 1.5)
    save('music', mix, .85, True)

# ---- building blocks for effects ----
def ring(freqs, decays, amps, s):           # struck metal, stone, wood
    t = T(s); return sum(a * np.exp(-t / d) * np.sin(2 * np.pi * f * t ) * np.minimum(1, t / .005) for f, d, a in zip(freqs, decays, amps))
def clink(f, s=.35): return ring(f * np.array([1, 1.53, 2.31, 3.17, 4.4]), s * np.array([.3, .22, .16, .1, .06]), [1, .8, .7, .5, .3], s)
def swell(s, at, k=2):                      # rises until at (0-1), then falls
    t = np.linspace(0, 1, int(s * R)); return np.where(t < at, (t / at) ** k, ((1 - t) / (1 - at)) ** k)
def glide(points, s): return np.interp(T(s), np.linspace(0, s, len(points)), points)
def voice(f0, s, formants, breath=.15, rough=0.0):      # a throat: buzz and breath through resonances
    f = f0 * (1 + .012 * np.sin(2 * np.pi * 4.7 * T(s))) * (1 + rough * band(noise(s), 0, 30) * 6)
    p = np.cumsum(f) / R; x = 2 * (p % 1) - 1 + breath * noise(s)
    return shape(x, lambda q: sum(g / np.sqrt(1 + ((q - c) / w) ** 4) for c, w, g in formants) / (1 + (q / 2500) ** 2))
def creak(s, lo, hi):                       # wood sticking and slipping
    x = np.zeros(int(s * R)); t = 0.02
    while t < s - .06:
        r = lo + (hi - lo) * np.sin(np.pi * t / s) ** 2; g = np.sin(np.pi * t / s) ** .7 * rng.uniform(.5, 1)
        c = ring([410, 730, 1180, 1900], [.012, .009, .006, .004], [1, .9, .6, .4], .05); i = int(t * R); x[i:i + len(c)] += c * g; t += rng.uniform(.75, 1.25) / r
    return x
def chain(s, n):
    x = np.zeros(int(s * R) + R)
    for t in np.sort(rng.beta(1.3, 1.8, n)) * s: c = clink(rng.uniform(1300, 3000), rng.uniform(.12, .35)); i = int(t * R); x[i:i + len(c)] += c * rng.uniform(.15, 1)
    return x
def soft(x, a=.004, r=.02): return fade(x, a, min(r, len(x) / R / 3))      # no click at either end
def thud(f, s, hit=.4): t = T(s); return soft(np.sin(2 * np.pi * np.cumsum(f * (1 + 1.2 * np.exp(-t / .02))) / R) * np.exp(-t / (s / 5)) + hit * band(noise(s), 100, 1400) * np.exp(-t / .02), .003, .03)

def groan(s, lo, hi):                       # a door: like creak, but one voice instead of separate clicks
    t = T(s); f = lo * 2.6 + (hi - lo) * np.sin(np.pi * t / s) ** 2
    p = np.cumsum(f * np.interp(t, np.linspace(0, s, 14), rng.uniform(.95, 1.05, 14))) / R
    x = sum(np.sin(2 * np.pi * h * p) / h ** .8 * np.exp(-((h * hi * 1.6 - 430) / 420) ** 2) for h in range(1, 12))
    x = band(x, 90, 1500) * np.sin(np.pi * t / s) ** 1.2; return .55 * x / np.abs(x).max()
def flutter(s):                             # flames: low noise whose level wavers a dozen times a second
    w = band(noise(s), 0, 12); w = 1 + .6 * w / np.abs(w).max()
    x = band(noise(s), 150, 900) * w * swell(s, .2, 1.2); return .35 * x / np.abs(x).max()

def dungeon():
    S = 48; N = S * R; x = np.zeros(N); f = np.fft.rfftfreq(N, 1 / R)
    slow = lambda k: .6 + .4 * np.sin(2 * np.pi * k * np.arange(N) / N + rng.random() * 6.28)      # whole cycles only
    wind = band(noise(S), 90, 420, True); wind /= wind.std(); howl = band(noise(S), 480, 640, True, 4); howl /= howl.std()
    near, far = np.zeros(N), np.zeros(N)
    for t in np.cumsum(rng.uniform(1.2, 4.4, 16)):                                                  # drips
        if t < S: q = T(.09); fr = rng.uniform(900, 1700); add(near, np.sin(2 * np.pi * np.cumsum(fr * (1 + 5 * q)) / R) * np.exp(-q / .016), t, rng.uniform(.15, .4))
    for t, n, d, g in ((6, 16, 1.6, .20), (21.5, 26, 2.6, .26), (38, 12, 1.0, .16)): add(far, chain(d, n), t, g)
    for t, d, lo, hi, g in ((2.5, 1.8, 14, 38, .55), (15, 2.6, 9, 30, .6), (30.5, 1.5, 18, 55, .45), (43.5, 2.0, 10, 26, .5)): add(far, creak(d, lo, hi), t, g)
    AH, OO = ((560, 90, 1), (950, 120, .5), (2300, 200, .12)), ((330, 70, 1), (760, 100, .4), (2200, 200, .06))
    for t, d, pts, fm, g in ((10, 3.4, (118, 132, 126, 98), OO, .55), (25.5, 4.2, (92, 104, 118, 110, 80), AH, .5), (34.5, 2.8, (165, 178, 150, 128), OO, .35)):
        v = voice(glide(pts, d), d, fm, .2, .01); add(far, v / np.abs(v).max() * swell(d, .4, 1.3), t, g)
    add(far, thud(62, 1.6), 19, .8); add(far, creak(.9, 20, 60), 18, .5)
    far = band(far, 60, 2600, True, 1)
    x = .055 * wind * slow(3) + .02 * howl * slow(5) * slow(2) + reverb(near, 2.8, .6, 4500, True) + reverb(far, 4.2, .85, 2400, True)
    save('dungeon', np.tanh(x * 1.6), .8, True)

def effects():
    hall = lambda x, w=.3, s=.7: reverb(x, s, w)
    cat = lambda *p: (lambda L: [L.__setitem__(slice(int(a * R), int(a * R) + len(x)), L[int(a * R):int(a * R) + len(x)] + x) for a, x in p] and L)(np.zeros(max(int(a * R) + len(x) for a, x in p)))
    grit = lambda s, lo, hi, d: soft(band(noise(s), lo, min(hi, 3000)) * np.exp(-T(s) / d), .006)
    for i, f in ((1, 95), (2, 82)): save('step%d' % i, hall(cat((0, thud(f, .12, .5)), (.035, grit(.09, 700, 3500, .018) * .6)), .2, .4), .45)
    save('door', hall(cat((0, groan(.75, 25, 90) * 1.0), (.62, thud(90, .35) * .8)), .4, 1.1), .8)
    whoosh = lambda s, lo, hi: shape(noise(s), lambda f: np.exp(-((np.log(f + 1) - np.log((lo * hi) ** .5)) / .5) ** 2)) * swell(s, .45)
    save('swing', whoosh(.24, 500, 2600), .5); save('dodge', whoosh(.2, 300, 1300), .45)
    slash = grit(.16, 900, 6500, .035); meat = thud(120, .22, .9)
    save('hit', hall(cat((0, slash * 1.4), (.02, meat)), .2, .5), .85)
    g = voice(glide((190, 150, 70), .5), .5, ((500, 120, 1), (1100, 200, .6), (2400, 300, .2)), .5, .05)
    save('kill', hall(cat((0, meat), (.03, g / np.abs(g).max() * swell(.5, .15, 1)), (.38, thud(60, .4) * .9)), .3, .8), .85)
    g = voice(glide((175, 185, 120), .28), .28, ((620, 110, 1), (1150, 150, .7), (2500, 250, .2)), .25, .02)
    save('hurt', hall(cat((0, thud(140, .2, 1.0) * .8), (.03, g / np.abs(g).max() * swell(.28, .2, 1))), .2, .5), .85)
    save('clank', hall(cat((0, clink(620, .6)), (0, grit(.06, 1000, 6000, .01) * 2)), .3, .8), .6)
    save('gold', hall(cat(*[(t, clink(f, .28) * a) for t, f, a in ((0, 2500, .8), (.07, 3100, 1), (.13, 2750, .7), (.22, 3500, .6))]), .25, .6), .5)
    pluck = lambda f, s=.5: ring([f, 2 * f, 3 * f, 4.2 * f], [s * .35, s * .2, s * .12, s * .06], [1, .4, .2, .1], s)
    save('pickup', hall(cat((0, pluck(587)), (.08, pluck(880))), .3, .6), .5)
    save('blade', hall(cat((0, whoosh(.3, 2500, 7000) * .6), (.12, clink(1500, .9))), .4, 1.0), .6)
    save('chest', hall(cat((0, groan(.45, 30, 70)), (.42, thud(100, .25)), (.5, clink(2600, .3)), (.6, clink(3200, .3)), (.72, clink(2900, .3))), .35, .8), .65)
    save('eat', cat(*[(t, grit(.1, 600, 4200, .022) * a) for t, a in ((0, 1), (.05, .5), (.24, .9), (.28, .6), (.48, .7))]), .5)
    gl = lambda f: np.sin(2 * np.pi * np.cumsum(f * (1 + 6 * T(.09))) / R) * np.sin(np.pi * T(.09) / .09) ** 2
    save('drink', hall(cat((0, gl(330)), (.15, gl(300)), (.29, gl(360)), (.45, gl(320))), .15, .4), .6)
    save('torch', cat((0, band(noise(.9), 120, 700) * swell(.9, .2, 1.4) * 1.2), (.1, flutter(.8) * .8)), .6)
    save('torchout', cat((0, band(noise(.8), 400, 1800) * np.exp(-T(.8) / .18) * swell(.8, .05, 1))), .4)
    boom = lambda s: band(noise(s), 40, 900) * swell(s, .12, 1.6) * 2.4
    save('fire', hall(cat((0, boom(1.2)), (0, thud(70, .8)), (.1, flutter(1.0) * .9)), .35, 1.0), .9)
    save('breath', hall(cat((0, boom(1.9)), (0, band(noise(1.9), 700, 3200) * swell(1.9, .3, 1.5) * .8), (.1, flutter(1.7))), .4, 1.3), .95)
    ro = voice(glide((70, 105, 92, 60, 45), 2.0), 2.0, ((260, 90, 1), (620, 160, .8), (1300, 300, .4)), .9, .09)
    save('roar', hall(ro / np.abs(ro).max() * swell(2.0, .25, 1.1), .5, 1.8), .95)
    save('inhale', hall(band(noise(1.3), 350, 1500) * np.linspace(0, 1, int(1.3 * R)) ** 2, .35, .8), .6)
    gh = voice(glide((260, 330, 240), 1.0), 1.0, ((400, 80, 1), (900, 120, .4)), .6, .01)
    save('ghost', hall(gh / np.abs(gh).max() * swell(1.0, .4), .7, 1.6), .65)
    save('level', hall(cat(*[(i * .11, pluck(f, 1.0)) for i, f in enumerate((294, 370, 440, 587, 740))]), .45, 1.3), .65)
    save('stairs', hall(cat(*[(i * .17, thud(100 - i * 7, .14, .7) * (1 - i * .15)) for i in range(5)]), .5, 1.2), .65)
    save('trap', hall(cat((0, clink(900, .3)), (.03, whoosh(.12, 2000, 7000)), (.09, clink(1700, .4) * .8), (.1, thud(110, .3, .9))), .25, .6), .85)
    dirge = lambda f, s: sum(pluck(f * k, s) * a for k, a in ((1, 1), (1.189, .7), (.5, .8)))
    save('death', hall(cat((0, dirge(294, 1.2)), (.45, dirge(262, 1.2)), (.9, dirge(220, 2.0)), (.9, thud(50, 1.2) * 1.2)), .6, 2.2), .8)
    save('win', hall(cat(*[(t, pluck(f, 1.4)) for t, f in ((0, 294), (.16, 370), (.32, 440), (.48, 587), (.8, 494), (.8, 392), (1.15, 587), (1.15, 440), (1.15, 370), (1.15, 740))]), .5, 1.8), .75)
    save('tick', pluck(740, .1), .3)

{'music': music, 'dungeon': dungeon, 'effects': effects}[sys.argv[1]]()
