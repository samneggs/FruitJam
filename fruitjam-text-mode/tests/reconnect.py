#!/usr/bin/env python3
"""reconnect.py ROUNDS TEMP_FOLDER - restart the board by watchdog in three states and time how long USB takes to come back.
Stops at the first failure, leaving the board as it is."""
import os, subprocess, sys, time, pathlib
D = os.environ.get('USB', '/sys/bus/usb/devices/1-1/devnum')       # Linux: set USB to your board's devnum file
HEAD = "import os, machine, time; os.chdir('/')\n"
OPEN = "from hstx_text import *\nt = TextDisplay('640x480', 15, sound=True)\nt.print('restart test')\n"
CASES = {'idle, 150 MHz': HEAD + "machine.WDT(timeout=1500)\n",
         'display closed, 246 MHz': HEAD + OPEN + "time.sleep_ms(500); t.close(); machine.WDT(timeout=1500)\n",
         'display running, 246 MHz': HEAD + OPEN + "machine.WDT(timeout=1500)\nwhile True: pass\n"}
def num():
    try: return open(D).read().strip()
    except OSError: return ''
times = {k: [] for k in CASES}
tmp = pathlib.Path(sys.argv[2]) / 'case.py'
for r in range(int(sys.argv[1])):
    for name, src in CASES.items():
        tmp.write_text(src); a = num()
        p = subprocess.run(['mpremote', 'run', '--no-follow', str(tmp)], capture_output=True, text=True, timeout=20)
        if p.returncode: print('could not start', name, p.stderr[-200:]); sys.exit(1)
        t = time.time()
        while time.time() - t < 45 and (num() in ('', a) or not os.path.exists('/dev/ttyACM0')): time.sleep(.05)
        if time.time() - t >= 45: print('DID NOT RECONNECT: round', r + 1, name, time.strftime('%H:%M:%S'), times); sys.exit(2)
        times[name].append(round(time.time() - t, 1)); time.sleep(1.5)
for k, v in times.items(): print(k, len(v), 'restarts, seconds to reconnect: min', min(v), 'max', max(v))
