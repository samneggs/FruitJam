// g++ -std=c++17 -O1 -g -fsanitize=undefined -no-pie test_host.cpp -o build/t && build/t
// Moves a simulated beam through the DMA list and checks every scanline at the moment it is read.
#include "textgen.cpp"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static Ctx e;
static u8 ring[800 * 32], ch[7500], at[7500], font[4096], rmap[75];
static u32 starts[75], beam;
static u32 A(void *p) { assert((uintptr_t)p >> 32 == 0); return (u32)(uintptr_t)p; }
static u8 ref(int x, int y) {
    int H = e.height, r = y / H, c = x / 8, i = rmap[r] * e.cols + c;
    int a = at[i], f = a & 15, b = a >> 4;
    if (e.cmode && (int)e.cx == c && (int)e.cy == r && (e.cmode == 1 || !(e.frames & 16))) { int t = f; f = b; b = t; }
    return e.pal[(font[ch[i] * (H == 8 ? 8 : 16) + y % H] >> (7 - x % 8)) & 1 ? f : b];
}
static void run(int cols, int H, int rows, int slots, int blank) {
    int lines = rows * H, W = cols * 8; const u32 B = 0x20001000;
    e = Ctx{}; e.height = H;
    e.cols = cols; e.rows = rows; e.slots = slots; e.stride = W;
    e.ring = A(ring); e.chars = A(ch); e.attrs = A(at); e.rowmap = A(rmap); e.font = A(font);
    e.starts = A(starts); e.beam = A(&beam); e.cmode = 2; e.cx = cols - 1; e.cy = rows - 1;
    for (int i = 0; i < 16; i++) e.pal[i] = (rand() & 255) * 0x01010101u;
    for (auto &v : ch) v = rand(); 
    for (auto &v : at) v = rand(); 
    for (auto &v : font) v = rand();
    for (int i = 0; i < rows; i++) { rmap[i] = (i * 7 + 3) % rows; starts[i] = B + 16 * (blank + i * H * 2 + 2); }
    e.end = B + 16 * (blank + lines * 2) + 16;        // the block after the last row
    assert(entry(&e, OP_INIT, 0, 0) == ABI);
    long checked = 0;
    for (int f = 0; f < 18; f++) {
        for (int i = 0; i < blank; i++) { beam = B + 16 * (i + 1); entry(&e, OP_STEP, 0, 0); }
        for (int y = 0; y < lines; y++) {
            beam = B + 16 * (blank + y * 2 + 2);        // pixel block of line y fetched
            for (int x = 0; x < W; x++) assert(ring[(y % (slots * H)) * W + x] == ref(x, y));
            checked += W;
            entry(&e, OP_STEP, 0, 0); entry(&e, OP_STEP, 0, 0);
            for (int x = 0; x < W; x++) assert(ring[(y % (slots * H)) * W + x] == ref(x, y));
        }
    }
    assert(e.late == 0);
    // A long stall (flash write) must be counted, then recover.
    beam = starts[5]; entry(&e, OP_STEP, 0, 0); beam = starts[20]; entry(&e, OP_STEP, 0, 0);
    assert(e.late > 0 && e.cur == 20 && e.next == 22);
    printf("%dx%d ok, %ld pixels, late after stall %u\n", cols, rows, checked, e.late);
}

// ---- text functions against a plain grid that really copies rows ----
#include <string>
#include <string.h>
#include <vector>
#include <algorithm>
struct Model {
    int W, H, x = 0, y = 0; std::vector<int> g;         // char | attr << 8
    Model(int w, int h) : W(w), H(h), g(w * h, ' ' | 7 << 8) {}
    void set(int cx, int cy, int c, int a) { if (cx >= 0 && cx < W && cy >= 0 && cy < H) g[cy * W + cx] = c | a << 8; }
    void rect(int x0, int y0, int w, int h, int c, int a) { for (int j = 0; j < h; j++) for (int i = 0; i < w; i++) set(x0 + i, y0 + j, c, a); }
    void scroll(int t, int b, int a) { t = std::max(t, 0); b = std::min(b, H); if (t >= b) return;
        for (int j = t; j < b - 1; j++) for (int i = 0; i < W; i++) g[j * W + i] = g[(j + 1) * W + i];
        rect(0, b - 1, W, 1, ' ', a); }
    void nl(int a) { x = 0; if (y == H - 1) scroll(0, H, a); else y++; }
    void write(const std::string &s, int a) { for (unsigned char c : s) {
        if (c == '\n') nl(a); else if (c == '\r') x = 0; else if (c == '\b') x = std::max(0, x - 1);
        else if (c == '\t') x = std::min(W, x / 8 * 8 + 8); else { if (x == W) nl(a); set(x++, y, c, a); } } }
    int wrap(int x0, int y0, int w, int h, const std::string &s, int a) {     // greedy, on whole lines
        std::vector<std::string> L; size_t p = 0;
        for (;;) { size_t q = s.find('\n', p); std::string para = s.substr(p, q == std::string::npos ? q : q - p), line;
            size_t i = 0;
            while (i < para.size()) {
                if (para[i] == ' ') { if (line.size() && (int)line.size() < w) line += ' '; i++; continue; }
                size_t j = para.find(' ', i); if (j == std::string::npos) j = para.size();
                std::string word = para.substr(i, j - i); i = j;
                if (line.size() && (int)(line.size() + word.size()) > w) { L.push_back(line); line = ""; }
                line += word;
                while ((int)line.size() > w) { L.push_back(line.substr(0, w)); line = line.substr(w); }
            }
            L.push_back(line); if (q == std::string::npos) break; p = q + 1; }
        rect(x0, y0, w, h, ' ', a);
        for (int r = 0; r < (int)L.size() && r < h; r++) for (int i = 0; i < (int)L[r].size(); i++) set(x0 + i, y0 + r, (u8)L[r][i], a);
        return L.size(); }
};
static void texts(int cols, int rows) {
    e = Ctx{}; e.cols = cols; e.rows = rows; e.chars = A(ch); e.attrs = A(at); e.rowmap = A(rmap); e.attr = 7;
    for (int i = 0; i < rows; i++) rmap[i] = i;
    for (int i = 0; i < cols * rows; i++) ch[i] = ' ', at[i] = 7;
    Model m(cols, rows);
    auto call = [&](int op, std::vector<int> a, const std::string &s = "") { for (size_t i = 0; i < a.size(); i++) e.a[i] = a[i]; return entry(&e, op, 0, (const u8 *)s.data()); };
    for (int k = 0; k < 40000; k++) {
        int x = rand() % (cols + 20) - 10, y = rand() % (rows + 10) - 5, w = rand() % (cols + 5), h = rand() % 12, a = rand() & 255;
        std::string s; for (int n = rand() % 200; n--;) { int q = rand() % 24; s += q == 0 ? '\n' : q < 5 ? ' ' : (char)(33 + rand() % 220); }
        int n = s.size();
        switch (rand() % 6) {
        case 0: { call(OP_PUT, {x, y, n, 0, a}, s); for (int i = 0; i < n; i++) m.set(x + i, y, (u8)s[i], a); break; }
        case 1: { for (auto &c : s) { int q = rand() % 40; if (q < 3) c = "\r\b\t"[q]; } call(OP_WRITE, {0, 0, n, 0, a}, s); m.write(s, a); break; }
        case 2: call(OP_FILL, {x, y, w, h, a, 'k'}); m.rect(x, y, w, h, 'k', a); break;
        case 3: call(OP_BOX, {x, y, w, h, a}); if (w > 1 && h > 1) { m.rect(x + 1, y, w - 2, 1, 0xC4, a); m.rect(x + 1, y + h - 1, w - 2, 1, 0xC4, a);
            m.rect(x, y + 1, 1, h - 2, 0xB3, a); m.rect(x + w - 1, y + 1, 1, h - 2, 0xB3, a); m.set(x, y, 0xDA, a); m.set(x + w - 1, y, 0xBF, a); m.set(x, y + h - 1, 0xC0, a); m.set(x + w - 1, y + h - 1, 0xD9, a); } break;
        case 4: call(OP_SCROLL, {y, y + h, 0, 0, a}); m.scroll(y, y + h, a); break;
        case 5: { w++; int r = call(OP_WRAP, {x, y, n, 0, a, w, h}, s); assert(r == m.wrap(x, y, w, h, s, a)); break; }
        }
        assert(e.x == m.x && e.y == m.y);
        for (int i = 0; i < cols * rows; i++) { int o = rmap[i / cols] * cols + i % cols; assert((ch[o] | at[o] << 8) == m.g[i]); }
    }
    call(OP_PUT, {0, 0, 5, 1, -1}, "A\u2500\u00b0\u20acz"); u8 *c = ch + rmap[0] * cols;
    assert(c[0] == 'A' && c[1] == 0xC4 && c[2] == 0xF8 && c[3] == '?' && c[4] == 'z' && at[rmap[0] * cols] == 7);
    auto num = [&](int v, int w, int dec) { call(OP_NUM, {3, 2, v, w, 9, dec}); u8 *q = ch + rmap[2] * cols + 3; return std::string(q, q + w); };
    assert(num(0, 3, 0) == "  0" && num(-42, 4, 0) == " -42" && num(-42, 3, 0) == "-42" && num(-42, 2, 0) == "**");
    assert(num(96, 5, 1) == "  9.6" && num(5, 5, 2) == " 0.05" && num(-5, 5, 2) == "-0.05" && num(1234, 3, 0) == "***" && num(1234, 4, 1) == "****");
    assert(num(-2147483647 - 1, 11, 0) == "-2147483648" && num(123, 4, 1) == "12.3" && num(123, 3, 1) == "***");
    for (int k = 0; k < 20000; k++) { int v = rand() - RAND_MAX / 2, w = 1 + rand() % 12; v >>= rand() % 31; char b[32]; int n = snprintf(b, 32, "%*d", w, v); assert(num(v, w, 0) == (n > w ? std::string(w, '*') : std::string(b))); }
    call(OP_COLOR, {3, 0xFF8040}); assert(e.pal[3] == 0xF1F1F1F1);
    e.height = 12; e.font = A(font); call(OP_GLYPH, {65}, "abcdefghijkl"); assert(!memcmp(font + 65 * 16, "abcdefghijkl", 12));
    printf("%dx%d text functions ok\n", cols, rows);
}
int main(int n, char **) { if (n > 1) { texts(80, 60); texts(100, 75); } else { for (int H = 8; H <= 16; H++) { run(80, H, 480 / H, 2, 45 + 2 * (480 % H)); run(100, H, 600 / H, 2, 28 + 2 * (600 % H)); } } }
