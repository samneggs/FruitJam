#!/bin/sh
# Rebuild textgen.cpp and row.s and embed them in hstx_text.py. Needs arm-none-eabi-gcc.
set -e
cd "$(dirname "$0")"
mkdir -p build
g++ -std=c++17 -O1 -Wall -fsanitize=undefined -no-pie test_host.cpp -o build/t
build/t & build/t text & wait
python3 ../tools/build_blob.py -o build/textgen.bin textgen.cpp row.s -O2 -DASMROW=1 -Wa,--defsym,INTERP=0
python3 - <<'P'
import re
b = open('build/textgen.bin', 'rb').read()
s = open('hstx_text.py').read()
s, n = re.subn(r"CODE = b'.*'  # @CODE@", lambda m: "CODE = " + "b'" + ''.join('\\x%02x' % c for c in b) + "'  # @CODE@", s)
assert n == 1
open('hstx_text.py', 'w').write(s)
P
mpy-cross -march=armv7emsp -o ../lib/hstx_text.mpy hstx_text.py     # hstx_text.mpy: the one to install, loads faster
