# The smallest useful program: colored text and a counter. Ctrl-C stops it.
from hstx_text import *

t = TextDisplay()                       # 100x40 characters, 8x15 font, 800x600
t.box(2, 1, 40, 5, LIGHT_CYAN)
t.put(4, 3, 'Hello from the text display', YELLOW)
t.put(4, 8, 'Frames:', WHITE)
n = 0
try:
    while True:
        t.wait_frame()
        n += 1
        t.num(12, 8, n, 8, LIGHT_GREEN)
finally:
    t.close()
