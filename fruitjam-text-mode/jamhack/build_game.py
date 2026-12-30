# Build game.cpp, glyphs.txt and glyphs2.txt into ember.py
import os, re, subprocess, sys
os.makedirs('build', exist_ok=True)
g = b''; count = []
for f in ('glyphs.txt', 'glyphs2.txt'):
    blocks = open(f).read().split('\n= ')[1:]; count.append(len(blocks))
    for block in blocks:
        rows = block.strip('\n').split('\n')[1:]
        assert len(rows) == 15 and all(len(r) >= 8 for r in rows), block
        g += bytes(sum((c == '#') << (7 - i) for i, c in enumerate(r[:8])) for r in rows)
assert count == [33, 11], count
subprocess.run([sys.executable, '../tools/build_blob.py', '-o', 'build/game.bin', 'game.cpp', '-O2'], check=True)
s = open('ember.py').read()
for tag, b in (('CODE', open('build/game.bin', 'rb').read()), ('GLYPHS', g)):
    s, n = re.subn(r"^%s = b'.*'  # @%s@" % (tag, tag), lambda m: "%s = b'%s'  # @%s@" % (tag, ''.join('\\x%02x' % c for c in b), tag), s, flags=re.M)
    assert n == 1
open('ember.py', 'w').write(s)
subprocess.run(['mpy-cross', '-march=armv7emsp', '-o', 'ember.mpy', 'ember.py'], check=True)
