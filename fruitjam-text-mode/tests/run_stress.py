#!/usr/bin/env python3
"""run_stress.py MODE HEIGHT SOUND SECS [LOG]   e.g. 640x480 15 1 300
Runs stress.py on the board, logs what it says with the time, and after a failure waits for the restart and reports why.
First: mpremote mkdir :/test_area, then mpremote cp tests/crashlog.py :/test_area/"""
import os, pathlib, subprocess, sys, time
from mpremote.transport_serial import SerialTransport
mode, height, sound, secs = sys.argv[1], int(sys.argv[2]), sys.argv[3] == '1', int(sys.argv[4])
log = open(sys.argv[5] if len(sys.argv) > 5 else 'stress.log', 'a')
def say(*a): s = time.strftime('%H:%M:%S ') + ' '.join(map(str, a)); print(s, flush=True); log.write(s + '\n'); log.flush()
src = f'MODE, HEIGHT, SOUND, SECS = {mode!r}, {height}, {sound}, {secs}\n' + (pathlib.Path(__file__).parent / 'stress.py').read_text()
t = SerialTransport(os.environ.get('PORT', '/dev/ttyACM0'), 115200); t.enter_raw_repl(soft_reset=True)
t.exec("import os; os.chdir('/test_area')"); t.exec_raw_no_follow(src); t.serial.timeout = 1
buf = b''; quiet = time.time(); ok = False
while True:
    try: b = t.serial.read(max(1, t.serial.in_waiting))
    except Exception as e: say('USB LOST', type(e).__name__); break
    if b: quiet = time.time(); buf += b
    elif time.time() - quiet > 15: say('SILENT for 15 s'); break
    *lines, buf = buf.split(b'\n')
    for l in lines:
        l = l.decode(errors='replace').strip()
        if l and l.strip('.'): say(l)
    if b'\x04' in b: time.sleep(.5); buf += t.serial.read(t.serial.in_waiting)      # the error text comes after the first \x04
    if b'\x04' in b: ok = any(b'FINISHED' in l for l in lines) or ok; say(buf.replace(b'\x04', b' ').decode(errors='replace')[:1500]); break
try: t.close()
except Exception: pass
time.sleep(12)
for i in range(20):
    r = subprocess.run(['mpremote', 'exec', "import os; os.chdir('/test_area'); import crashlog; crashlog.report()"], capture_output=True, text=True, timeout=20)
    if r.returncode == 0: say('AFTER: ' + r.stdout.strip().replace('\n', '\n   ')); break
    time.sleep(2)
else: say('BOARD DID NOT COME BACK:', (r.stdout + r.stderr)[-200:])
