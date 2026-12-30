// Character generator for the RP2350 HSTX text display. Runs on core 1.
// Expands one character row at a time into a small ring of scanlines,
// following the beam by reading the scan-out DMA's position. No interrupts.
// The text functions at the end (print, fill, scroll, wrap...) are called from core 0.
#include <stdint.h>
#include <stddef.h>
typedef uint8_t u8;
typedef uint32_t u32;

enum Op { OP_INIT, OP_RUN, OP_ROW, OP_STEP,
          OP_PUT, OP_WRITE, OP_FILL, OP_BOX, OP_SCROLL, OP_WRAP,
          OP_NUM, OP_COLOR, OP_GLYPH };
constexpr int ABI = 4;
#ifndef ASMROW
#define ASMROW 0
#endif

// Shared with hstx_text.py (word indexes C_*): change both, and bump ABI.
struct Ctx {
    volatile u32 stop, running;     // 0, 1
    u32 cols, rows, slots;          // 2-4   slots = character rows held by the ring
    u32 ring, stride;               // 5, 6
    u32 chars, attrs;               // 7, 8  one byte each per cell
    u32 rowmap;                     // 9     u8[rows]: screen row -> buffer row
    u32 font;                       // 10    u8[256][8 or 16], bit 7 = left pixel
    u32 starts, end;                // 11,12 beam position at each row's first line, and once the last row is done
    u32 beam;                       // 13    address of the DMA READ_ADDR register
    volatile u32 cx, cy, cmode;     // 14-16 cursor; mode 0 off, 1 steady, 2 blink
    volatile u32 frames, late;      // 17,18
    volatile u32 maxcyc;            // 19    slowest row
    volatile u32 busy, lastbusy;    // 20,21 render cycles this frame / last frame
    int cur, next;                  // 22,23 row on screen, next row to render
    u32 height;                     // 24    scanlines per character, 8 to 16
    u32 pad[7];                     // 25-31
    u32 pal[16];                    // 32    RGB332 repeated in all four bytes
    u32 pairs[16];                  // 48    core 1 scratch for draw_row
    // core 0 only from here
    int a[8];                       // 64    arguments of the text functions
    int x, y;                       // 72,73 text position; x may equal cols (wrap pending)
    u32 attr;                       // 74
};
struct RowArgs { u32 font, pal, pairs, step, height; };
extern "C" void draw_row(const u8 *ch, const u8 *attr, u32 n, u32 *dst, const RowArgs *k);
static_assert(offsetof(Ctx, beam) == 13 * 4, "hstx_text.py offsets");
static_assert(offsetof(Ctx, next) == 23 * 4, "hstx_text.py offsets");
static_assert(offsetof(Ctx, pal) == 32 * 4, "hstx_text.py offsets");
static_assert(offsetof(Ctx, a) == 64 * 4, "hstx_text.py offsets");
static_assert(offsetof(Ctx, attr) == 74 * 4, "hstx_text.py offsets");

template <class T> static inline T *ptr(u32 a) { return (T *)(uintptr_t)a; }

// glyph nibble -> byte mask, leftmost pixel in the lowest byte
static const u32 mask[16] = {
    0x00000000, 0xFF000000, 0x00FF0000, 0xFFFF0000, 0x0000FF00, 0xFF00FF00, 0x00FFFF00, 0xFFFFFF00,
    0x000000FF, 0xFF0000FF, 0x00FF00FF, 0xFFFF00FF, 0x0000FFFF, 0xFF00FFFF, 0x00FFFFFF, 0xFFFFFFFF};

static inline void cell(const u8 *g, u32 h, u32 fg, u32 bg, u32 *d, u32 step) {
    u32 x = fg ^ bg;
    for (u32 i = 0; i < h; i++, d += step) {
        u32 b = g[i];
        d[0] = bg ^ (mask[b >> 4] & x);
        d[1] = bg ^ (mask[b & 15] & x);
    }
}

static void render(Ctx &e, u32 row) {
    const u32 cols = e.cols, step = e.stride / 4, h = e.height, gs = h == 8 ? 3 : 4;
    const u32 src = ptr<const u8>(e.rowmap)[row] * cols;
    const u8 *ch = ptr<const u8>(e.chars) + src, *at = ptr<const u8>(e.attrs) + src;
    const u8 *font = ptr<const u8>(e.font);
    u32 *d = ptr<u32>(e.ring + (row % e.slots) * h * e.stride);
#if ASMROW
    RowArgs k = {e.font, (u32)(uintptr_t)e.pal, (u32)(uintptr_t)e.pairs, e.stride, h};
    draw_row(ch, at, cols, d, &k);
#else                                           // reference version
    for (u32 i = 0; i < cols; i++) {
        u32 a = at[i];
        cell(font + (ch[i] << gs), h, e.pal[a & 15], e.pal[a >> 4], d + i * 2, step);
    }
#endif
    u32 m = e.cmode, cx = e.cx;
    if (m && row == e.cy && cx < cols && (m == 1 || !(e.frames & 16))) {
        u32 a = at[cx];
        cell(font + (ch[cx] << gs), h, e.pal[a >> 4], e.pal[a & 15], d + cx * 2, step);
    }
}

#ifdef __arm__
static inline u32 cycles() { return *(volatile u32 *)0xE0001004; }
static inline void cycles_on() {
    *(volatile u32 *)0xE000EDFC |= 1u << 24;
    *(volatile u32 *)0xE0001000 |= 1;
}
#else
static inline u32 cycles() { return 0; }
static inline void cycles_on() {}
#endif

static inline void new_frame(Ctx &e) {
    e.cur = -1;
    e.next = 0;
    e.frames = e.frames + 1;
    e.lastbusy = e.busy;
    e.busy = 0;
}

// Look at the beam once and render at most one row.
// Row r may be drawn once row r-slots+1 is on screen, and must be done before r starts.
static void step(Ctx &e) {
    const u32 *start = ptr<const u32>(e.starts);
    const volatile u32 *beam = ptr<const volatile u32>(e.beam);
    const int rows = e.rows;
    u32 b = *beam;
    if (b < start[0] || b >= e.end) {
        if (e.cur >= 0) new_frame(e);
    } else {
        if (e.cur >= 0 && b < start[e.cur]) new_frame(e);
        while (e.cur + 1 < rows && b >= start[e.cur + 1]) e.cur++;
    }
    if (e.next <= e.cur) {                      // missed: skip ahead, keep in step
        e.late = e.late + (e.cur + 1 - e.next);
        e.next = e.cur + 1;
    }
    if (e.next >= rows || e.next > e.cur + (int)e.slots - 1) return;
    u32 t = cycles();
    render(e, e.next);
    t = cycles() - t;
    if (t > e.maxcyc) e.maxcyc = t;
    e.busy = e.busy + t;
    b = *beam;
    if (b >= start[e.next] && b < e.end) e.late = e.late + 1;
    e.next++;
}

// ---- text functions, core 0 ----

static u32 from_unicode(u32 c) {            // -> code page 437 position
    if (c < 256) return c == 0xB0 ? 0xF8 : c;
    switch (c) {
    case 0x2502: return 0xB3; case 0x2500: return 0xC4; case 0x250C: return 0xDA;
    case 0x2510: return 0xBF; case 0x2514: return 0xC0; case 0x2518: return 0xD9;
    case 0x251C: return 0xC3; case 0x2524: return 0xB4; case 0x252C: return 0xC2;
    case 0x2534: return 0xC1; case 0x253C: return 0xC5; case 0x2591: return 0xB0;
    case 0x2592: return 0xB1; case 0x2593: return 0xB2; case 0x2588: return 0xDB;
    case 0x2584: return 0xDC; case 0x258C: return 0xDD; case 0x2590: return 0xDE;
    case 0x2580: return 0xDF;
    }
    return '?';
}

struct Text {                               // str (UTF-8) or raw character codes
    const u8 *p;
    int n;                                  // characters left
    bool utf8;
    u32 get() {
        n--;
        u32 c = *p++;
        if (!utf8 || c < 0x80) return c;
        int more = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : 1;
        c &= 0x3F >> more;
        while (more--) c = c << 6 | (*p++ & 0x3F);
        return from_unicode(c);
    }
};

static inline u8 *chars_at(Ctx &e, int y) { return ptr<u8>(e.chars) + ptr<u8>(e.rowmap)[y] * e.cols; }
static inline u8 *attrs_at(Ctx &e, int y) { return ptr<u8>(e.attrs) + ptr<u8>(e.rowmap)[y] * e.cols; }

static void put(Ctx &e, int x, int y, Text t, u32 at) {
    if (y < 0 || y >= (int)e.rows) return;
    u8 *c = chars_at(e, y), *a = attrs_at(e, y);
    for (; t.n > 0 && x < (int)e.cols; x++) {
        u32 v = t.get();
        if (x >= 0) c[x] = v, a[x] = at;
    }
}

static void fill(Ctx &e, int x, int y, int w, int h, u32 ch, u32 at) {
    int x1 = x + w, y1 = y + h;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x1 > (int)e.cols) x1 = e.cols;
    if (y1 > (int)e.rows) y1 = e.rows;
    if (x1 <= x) return;
    for (; y < y1; y++) {
        __builtin_memset(chars_at(e, y) + x, ch, x1 - x);
        __builtin_memset(attrs_at(e, y) + x, at, x1 - x);
    }
}

static void box(Ctx &e, int x, int y, int w, int h, u32 at) {
    if (w < 2 || h < 2) return;
    int r = x + w - 1, b = y + h - 1;
    fill(e, x + 1, y, w - 2, 1, 0xC4, at);
    fill(e, x + 1, b, w - 2, 1, 0xC4, at);
    fill(e, x, y + 1, 1, h - 2, 0xB3, at);
    fill(e, r, y + 1, 1, h - 2, 0xB3, at);
    fill(e, x, y, 1, 1, 0xDA, at);
    fill(e, r, y, 1, 1, 0xBF, at);
    fill(e, x, b, 1, 1, 0xC0, at);
    fill(e, r, b, 1, 1, 0xD9, at);
}

// Rows top..bottom-1 move up by one. Only the row map moves; no text is copied.
static void scroll(Ctx &e, int top, int bottom, u32 at) {
    if (top < 0) top = 0;
    if (bottom > (int)e.rows) bottom = e.rows;
    if (top >= bottom) return;
    volatile u8 *m = ptr<volatile u8>(e.rowmap);
    fill(e, 0, top, e.cols, 1, ' ', at);
    u32 old = m[top];
    for (int i = top; i < bottom - 1; i++) m[i] = m[i + 1];
    m[bottom - 1] = old;
}

static void newline(Ctx &e, u32 at) {
    e.x = 0;
    if (e.y >= (int)e.rows - 1) scroll(e, 0, e.rows, at);
    else e.y++;
}

static void write(Ctx &e, Text t, u32 at) {
    const int cols = e.cols;
    while (t.n > 0) {
        u32 c = t.get();
        switch (c) {
        case '\n': newline(e, at); break;
        case '\r': e.x = 0; break;
        case '\b': if (e.x > 0) e.x--; break;
        case '\t': e.x = (e.x | 7) + 1; if (e.x > cols) e.x = cols; break;
        default:
            if (e.x >= cols) newline(e, at);
            chars_at(e, e.y)[e.x] = c;
            attrs_at(e, e.y)[e.x++] = at;
        }
    }
    e.cx = e.x < cols ? e.x : cols - 1;
    e.cy = e.y;
}

// Word wrap into a rectangle and clear the rest of it. Returns the rows the text needs,
// which may be more than h: only the first h are drawn.
static int wrap(Ctx &e, int x, int y, int w, int h, Text t, u32 at) {
    if (w <= 0) return 0;
    int row = 0, col = 0;
    auto show = [&](int cx, int cy, u32 c) { if (cy < h) fill(e, x + cx, y + cy, 1, 1, c, at); };
    auto clear = [&] { if (row < h) fill(e, x + col, y + row, w - col, 1, ' ', at); };
    while (t.n > 0) {
        Text m = t;                         // measure the next word
        int len = 0;
        while (m.n > 0) {
            u32 c = m.get();
            if (c == ' ' || c == '\n') break;
            len++;
        }
        if (len == 0) {
            if (t.get() == '\n') { clear(); row++; col = 0; }
            else if (col && col < w) show(col++, row, ' ');
            continue;
        }
        if (col && col + len > w) { clear(); row++; col = 0; }
        while (len--) {
            if (col == w) { row++; col = 0; }       // a word longer than the line
            show(col++, row, t.get());
        }
    }
    clear();
    for (int r = row + 1; r < h; r++) fill(e, x, y + r, w, 1, ' ', at);
    return row + 1;
}

// Right-aligned number in a field of w cells, with a decimal point before the last dec digits.
// Fills the field with '*' if it doesn't fit.
static void number(Ctx &e, int x, int y, int value, int w, int dec, u32 at) {
    if (w <= 0) return;
    u32 v = value < 0 ? 0u - (u32)value : (u32)value;
    int p = w - 1, n = 0;
    fill(e, x, y, w, 1, ' ', at);
    auto cellout = [&](u32 c) { fill(e, x + p--, y, 1, 1, c, at); };
    while (p >= 0 && (v || n <= dec)) {
        if (dec && n == dec) { cellout('.'); if (p < 0) break; }
        cellout('0' + v % 10);
        v /= 10;
        n++;
    }
    if (v || n <= dec || (value < 0 && p < 0)) fill(e, x, y, w, 1, '*', at);
    else if (value < 0) cellout('-');
}

// code is the entry address itself (it travels in r2); s is the text for the functions that need it
extern "C" __attribute__((section(".first"), used)) int entry(Ctx *ctx, int op, u32 code, const u8 *s) {
    (void)code;
    Ctx &e = *ctx;
    const int *a = e.a;
    const u32 at = a[4] < 0 ? e.attr : (u32)a[4];
    switch (op) {
    case OP_ROW: render(e, e.next); return 0;
    case OP_STEP: step(e); return e.next;
    case OP_PUT: put(e, a[0], a[1], {s, a[2], a[3] != 0}, at); return 0;
    case OP_WRITE: write(e, {s, a[2], a[3] != 0}, at); return 0;
    case OP_FILL: fill(e, a[0], a[1], a[2], a[3], a[5], at); return 0;
    case OP_BOX: box(e, a[0], a[1], a[2], a[3], at); return 0;
    case OP_SCROLL: scroll(e, a[0], a[1], at); return 0;
    case OP_WRAP: return wrap(e, a[0], a[1], a[5], a[6], {s, a[2], a[3] != 0}, at);
    case OP_NUM: number(e, a[0], a[1], a[2], a[3], a[5], at); return 0;
    case OP_COLOR: {                            // 0xRRGGBB -> RGB332 in all four bytes
        u32 c = a[1];
        e.pal[a[0] & 15] = ((c >> 16 & 0xE0) | (c >> 11 & 0x1C) | (c >> 6 & 3)) * 0x01010101u;
        return 0;
    }
    case OP_GLYPH: {
        u8 *g = ptr<u8>(e.font) + ((a[0] & 255) << (e.height == 8 ? 3 : 4));
        for (u32 i = 0; i < e.height; i++) g[i] = s[i];
        return 0;
    }
    case OP_INIT: case OP_RUN: break;
    default: return -1;
    }
    e.cur = -1;
    e.next = 0;
    if (op == OP_INIT) return ABI;
    cycles_on();
    e.running = 1;
    while (!e.stop) {
        int n = e.next;
        step(e);
        __asm__ volatile("" ::: "memory");      // core 0 changes the buffers under us
        // Nothing to draw: look again in about 2 us rather than hammering the DMA registers.
        if (n == e.next) for (u32 t = cycles(); cycles() - t < 400;) {}
    }
    e.running = 0;
    return 0;
}
