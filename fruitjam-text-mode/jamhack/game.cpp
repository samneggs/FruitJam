// JamHack: Ember Halls: the rules, line of sight, torchlight and all drawing. Called from core 0.
// All state lives in Game, which Python allocates. No globals, no heap, no pointer tables.
#include <stdint.h>
typedef uint8_t u8;
typedef int8_t s8;
typedef uint16_t u16;
typedef uint32_t u32;
#ifdef HOST
typedef uint64_t adr;
#else
typedef uint32_t adr;
#endif
enum Op { OP_SIZE, OP_NEW, OP_ACT, OP_DRAW, OP_PANELS, OP_BOT };
enum Act { A_NONE, A_MOVE, A_REST, A_TORCH, A_POTION, A_SCROLL };
enum { MW = 74, MH = 30, CELLS = MW * MH, MAXMON = 40, MAXITEM = 40, MAXROOM = 12, LAST = 8 };
enum Tile { VOID, WALL, FLOOR, WATER, SHUT, OPEN, TORCH, STAIRS, PILLAR, CORR };
enum { BRICK1 = 128, BRICK2, WALLTOP, FLOOR1, FLOOR2, FLOOR3, CPILLAR, DOORSHUT, DOOROPEN, CSTAIRS, CWATER,
       CWATER2, CTORCH, CTORCH2, CTORCH3, CHERO, CRAT, CBAT, CBAT2, CSKEL, CPOTION, CSWORD, CGOLD, CKEY, CCHEST,
       CBONES, CHEART, CDRAKE, BAR = 161, SHADE = 169,
       CSLIME = 224, CGOBLIN, CSPIDER, CGHOST, COGRE, CIMP, CFOOD, CARMOR, CSCROLL, CAMULET, CTRAP };
enum { RAT, BAT, SLIME, GOBLIN, SPIDER, SKELETON, GHOST, OGRE, IMP, DRAKE, KINDS };
enum { GOLD, HEAL, STRANGE, TORCHES, FOOD, SWORD, ARMOR, SCROLL, CHEST, AMULET, BONES };
enum { EV_HURT = 1, EV_FIRE = 2, EV_LEVEL = 4, EV_STAIRS = 8, EV_BREATH = 16, EV_KILL = 32 };
// Bits of Game::sounds, in the order of SFX in ember.py
enum { X_STEP, X_DOOR, X_SWING, X_HIT, X_KILL, X_HURT, X_DODGE, X_CLANK, X_GOLD, X_PICKUP, X_BLADE, X_EAT, X_DRINK,
       X_TORCH, X_FIRE, X_BREATH, X_ROAR, X_LEVEL, X_STAIRS, X_TRAP, X_DEATH, X_WIN, X_INHALE, X_GHOST, X_CHEST, X_TORCHOUT };
enum { S_VIS = 1, S_KNOWN = 2, S_TRAP = 4, S_TRAPSEEN = 8 };

// Difficulty: percent of listed monster damage and health on floor 1, percent added per floor below it,
// roamers per 1000 turns, turns per point healed (less the hero's level)
#ifndef BITE
#define BITE 100
#define GROW 13
#endif
#define ROAM 12
#define HEALTURNS 20

struct Kind { u8 ch, color, hp, atk, def, xp, first, last, erratic, wake; };
static const Kind KIND[KINDS] = {
    {CRAT, 12, 4, 3, 0, 2, 1, 3, 15, 40},       {CBAT, 10, 4, 3, 2, 3, 1, 4, 55, 60},
    {CSLIME, 9, 10, 4, 0, 5, 1, 5, 0, 25},      {CGOBLIN, 9, 9, 5, 1, 7, 2, 6, 0, 45},
    {CSPIDER, 8, 8, 5, 2, 9, 3, 7, 10, 35},     {CSKEL, 12, 15, 6, 2, 13, 3, 8, 0, 30},
    {CGHOST, 11, 11, 6, 4, 16, 4, 8, 30, 50},   {COGRE, 13, 23, 8, 1, 25, 5, 8, 0, 25},
    {CIMP, 8, 15, 8, 3, 22, 6, 8, 15, 55},      {CDRAKE, 8, 80, 11, 3, 200, 9, 9, 0, 50}};

struct Mon { u8 x, y, kind, awake; int16_t hp; u8 wait, pad; };         // hp <= 0: free slot
struct Item { u8 x, y, kind, known; };                                  // x = 255: free slot
struct Room { u8 x, y, w, h; };                                         // interior

struct Game {
    adr chars, attrs, rowmap, spare;
    // io, read and written by Python (indexes IO_* in ember.py)
    int cols, ox, oy, tick, flicker, seed, dx, dy;                      // 0-7
    int hp, maxhp, level, xp, nextxp, depth, gold, attack;              // 8-15
    int armor, food, torches, burn, potions, scrolls, turns, state;     // 16-23  state 0 play 1 dead 2 won
    int events, kills, killer, insight, px, py, poison, score;          // 24-31
    int busy, sounds, hx, hy, hw, hh, herofx, hitmon, burst, pad;                           // screen area the map must not touch;
    // hero's flash (1 hurt, 2 level up), monster just struck + 1, extra light around the hero (fire; below 0: guttering)
                                                     // 32-39
    u32 rng;
    int nmsg, nroom, breath;
    Room room[MAXROOM];
    Mon mon[MAXMON];
    Item item[MAXITEM];
    u8 msg[8][100], msgcolor[8];
    u8 tile[CELLS], seen[CELLS], lit[CELLS], dist[CELLS];
    u16 queue[CELLS];
    u8 newch[CELLS], newat[CELLS];                                      // the map is composed here, then shown
};
typedef Game G;

template <class T> static inline T *ptr(adr a) { return (T *)(uintptr_t)a; }
static inline void snd(Game &g, int k) { g.sounds |= 1 << k; }
static inline int iabs(int a) { return a < 0 ? -a : a; }
static inline int imax(int a, int b) { return a > b ? a : b; }
static inline int imin(int a, int b) { return a < b ? a : b; }
static int rnd(G &g, int n) {                           // 0..n-1
    u32 r = g.rng;
    r ^= r << 13; r ^= r >> 17; r ^= r << 5;
    g.rng = r;
    return n > 0 ? (int)((r >> 8) % (u32)n) : 0;
}
static inline int range(G &g, int a, int b) { return a + rnd(g, b - a + 1); }
static inline bool chance(G &g, int pct) { return rnd(g, 100) < pct; }
static inline u32 hash(u32 x, u32 y) {
    u32 h = x * 374761393u + y * 668265263u;
    h = (h ^ (h >> 13)) * 1274126177u;
    return h ^ (h >> 16);
}

// ---- messages ----
static const char KINDNAMES[] = "rat\0cave bat\0slime\0goblin\0spider\0skeleton\0ghost\0ogre\0fire imp\0ember drake";
static const char *nth(const char *s, int n) {
    while (n--) { while (*s) s++; s++; }
    return s;
}
struct Line {                                           // Line(g, color).s("text").n(5).end();
    G &g; u8 *p; int k;
    Line(G &g_, int color) : g(g_), p(g_.msg[g_.nmsg & 7]), k(0) { g.msgcolor[g.nmsg & 7] = color; }
    Line &s(const char *t) { while (*t && k < 96) p[k++] = *t++; return *this; }
    Line &name(int kind) { return s(nth(KINDNAMES, kind)); }
    Line &n(int v) {
        u8 b[12]; int i = 0;
        if (v < 0) { s("-"); v = -v; }
        do b[i++] = '0' + v % 10; while (v /= 10);
        while (i && k < 96) p[k++] = b[--i];
        return *this;
    }
    void end() { p[k] = 0; g.nmsg++; }
};

// ---- map helpers ----
static inline u8 &T(G &g, int x, int y) { return g.tile[y * MW + x]; }
static inline bool solid(u8 t) { return t == VOID || t == WALL || t == TORCH; }
static inline bool walkable(u8 t) { return t == FLOOR || t == OPEN || t == STAIRS; }
static inline int dist2(int dx, int dy) { return dx * dx / 2 + dy * dy; }   // cells are 2/3 as wide as tall

// Is the straight line between two cells open? The end cells don't count. Pillars stop light, not sight.
static bool clear(const G &g, int x0, int y0, int x1, int y1, bool light) {
    if (x0 == x1 && y0 == y1) return true;
    int dx = iabs(x1 - x0), dy = iabs(y1 - y0), sx = x1 > x0 ? 1 : -1, sy = y1 > y0 ? 1 : -1, err = dx - dy;
    for (;;) {
        int k = 2 * err;
        if (k > -dy) { err -= dy; x0 += sx; }
        if (k < dx) { err += dx; y0 += sy; }
        if (x0 == x1 && y0 == y1) return true;
        u8 c = g.tile[y0 * MW + x0];
        if (solid(c) || c == SHUT || (light && c == PILLAR)) return false;
    }
}
static int glow(int d2, int range2, int power) {
    if (d2 >= range2) return 0;
    int f = 256 - d2 * 256 / range2;
    return power * f / 256 * f / 256;
}
static inline int both(int a, int b) { return a + b - a * b / 240; }        // two lights, never saturating

static void lights(G &g) {                              // wall torches
    for (int i = 0; i < CELLS; i++) g.lit[i] = 0;
    for (int ty = 0; ty < MH - 1; ty++)
        for (int tx = 0; tx < MW; tx++) {
            if (T(g, tx, ty) != TORCH) continue;
            int sy = ty + 1;
            for (int y = imax(0, sy - 15); y < imin(MH, sy + 16); y++)
                for (int x = imax(0, tx - 21); x < imin(MW, tx + 22); x++) {
                    int v = glow(dist2(x - tx, y - sy), 230, 185);
                    if (v && !solid(T(g, x, y)) && clear(g, tx, sy, x, y, true)) g.lit[y * MW + x] = both(g.lit[y * MW + x], v);
                }
        }
}
static int hero_glow(const G &g, int x, int y) {
    int d = dist2(x - g.px, y - g.py);
    if (g.burn <= 0) return d <= 2 ? 34 : 0;            // no torch: he feels his way
    int p = g.burn < 25 ? 90 + g.burn * 4 : 190;        // it gutters before it dies
    if (g.burst < 0) p = imax(40, p + g.burst);
    return glow(d, g.burn < 25 ? 22 : 42, p);
}
static int fire_glow(const G &g, int x, int y) {        // a blaze around the hero, on top of every other light
    if (g.burst <= 0) return 0;
    int v = glow(dist2(x - g.px, y - g.py), 80 + g.burst * 3, g.burst * 2);
    return v && clear(g, g.px, g.py, x, y, true) ? v : 0;
}
static inline int light_at(const G &g, int x, int y, bool now) {
    int v = g.lit[y * MW + x];
    return now ? both(v, hero_glow(g, x, y)) + fire_glow(g, x, y) : v;
}
static void see(G &g) {
    for (int y = 0; y < MH; y++)
        for (int x = 0; x < MW; x++) {
            int i = y * MW + x;
            g.seen[i] &= ~S_VIS;
            if (solid(g.tile[i])) continue;
            if ((x == g.px && y == g.py) || (light_at(g, x, y, true) >= 12 && clear(g, g.px, g.py, x, y, false)))
                g.seen[i] |= S_VIS | S_KNOWN;
        }
    for (int y = 0; y < MH; y++)                        // walls show beside visible open cells
        for (int x = 0; x < MW; x++) {
            u8 c = T(g, x, y);
            if (c != WALL && c != TORCH) continue;
            for (int j = imax(0, y - 1); j <= imin(MH - 1, y + 1); j++)
                for (int i = imax(0, x - 1); i <= imin(MW - 1, x + 1); i++)
                    if (!solid(T(g, i, j)) && (g.seen[j * MW + i] & S_VIS)) g.seen[y * MW + x] |= S_VIS | S_KNOWN;
        }
    for (int i = 0; i < MAXITEM; i++) {
        Item &t = g.item[i];
        if (t.x < MW && (g.seen[t.y * MW + t.x] & S_VIS)) t.known = 1;
    }
}

// ---- creatures ----
static int mon_at(const G &g, int x, int y) {
    for (int i = 0; i < MAXMON; i++) {
        const Mon &m = g.mon[i];
        if (m.hp <= 0) continue;
        if (m.kind == DRAKE ? (x >= m.x && x < m.x + 3 && y >= m.y && y < m.y + 2) : (m.x == x && m.y == y)) return i;
    }
    return -1;
}
static int item_at(const G &g, int x, int y) {
    for (int i = 0; i < MAXITEM; i++) if (g.item[i].x == x && g.item[i].y == y) return i;
    return -1;
}
static bool mon_visible(const G &g, const Mon &m) {
    if (m.kind != DRAKE) return g.seen[m.y * MW + m.x] & S_VIS;
    for (int k = 0; k < 6; k++) if (g.seen[(m.y + k / 3) * MW + m.x + k % 3] & S_VIS) return true;
    return false;
}
// May something step from (x, y) by (dx, dy)? As in rogue6, no diagonals through doors or around corners.
static bool passable(const G &g, int x, int y, int dx, int dy) {
    int nx = x + dx, ny = y + dy;
    if (nx < 0 || ny < 0 || nx >= MW || ny >= MH) return false;
    u8 to = g.tile[ny * MW + nx];
    if (!walkable(to)) return false;
    if (dx && dy) {
        if (to == OPEN || g.tile[y * MW + x] == OPEN) return false;
        if (solid(g.tile[y * MW + nx]) || solid(g.tile[ny * MW + x])) return false;
    }
    return true;
}
static inline int dir_x(int d) { return (d == 0 || d == 4 || d == 5) ? 1 : (d == 1 || d == 6 || d == 7) ? -1 : 0; }
static inline int dir_y(int d) { return (d == 2 || d == 4 || d == 6) ? 1 : (d == 3 || d == 5 || d == 7) ? -1 : 0; }

// Steps from (x, y) to everywhere, up to 254; 255 = unreachable. Shut doors cost one step and can be used if doors.
static void flood(G &g, int x, int y, bool doors, bool known) {
    for (int i = 0; i < CELLS; i++) g.dist[i] = 255;
    int head = 0, tail = 0;
    g.dist[y * MW + x] = 0;
    g.queue[tail++] = y * MW + x;
    while (head < tail) {
        int i = g.queue[head++], cx = i % MW, cy = i / MW, d = g.dist[i];
        if (d >= 254 || g.tile[i] == SHUT) { if (g.tile[i] != SHUT || d >= 254) continue; }
        for (int k = 0; k < 8; k++) {
            int dx = dir_x(k), dy = dir_y(k), nx = cx + dx, ny = cy + dy;
            if (nx < 0 || ny < 0 || nx >= MW || ny >= MH) continue;
            int j = ny * MW + nx;
            if (g.dist[j] != 255 || (known && !(g.seen[j] & S_KNOWN))) continue;
            bool door = doors && g.tile[j] == SHUT && !(dx && dy);
            if (g.tile[i] == SHUT && dx && dy) continue;
            if (!door && !passable(g, cx, cy, dx, dy)) continue;
            g.dist[j] = d + 1;
            g.queue[tail++] = j;
        }
    }
}

// ---- level building ----
static bool free_floor(G &g, int x, int y) {
    return T(g, x, y) == FLOOR && mon_at(g, x, y) < 0 && item_at(g, x, y) < 0 && !(g.seen[y * MW + x] & S_TRAP) && !(x == g.px && y == g.py);
}
static bool spot(G &g, int r, int &x, int &y) {         // a free cell in room r, or in any room if r < 0
    for (int k = 0; k < 200; k++) {
        const Room &q = g.room[r < 0 ? rnd(g, g.nroom) : r];
        x = q.x + rnd(g, q.w); y = q.y + rnd(g, q.h);
        if (free_floor(g, x, y)) return true;
    }
    return false;
}
static void put_item(G &g, int x, int y, int kind) {
    for (int i = 0; i < MAXITEM; i++) if (g.item[i].x == 255) { g.item[i] = {(u8)x, (u8)y, (u8)kind, 0}; return; }
}
static void add_item(G &g, int r, int kind) { int x, y; if (spot(g, r, x, y)) put_item(g, x, y, kind); }
static void put_mon(G &g, int x, int y, int kind) {
    for (int i = 0; i < MAXMON; i++) if (g.mon[i].hp <= 0) {
        int hp = KIND[kind].hp * (100 + GROW * (g.depth - 1)) / 100;
        g.mon[i] = {(u8)x, (u8)y, (u8)kind, 0, (int16_t)(kind == DRAKE ? hp : range(g, hp - hp / 4, hp + hp / 4)), 0, 0};
        return;
    }
}
static int pick_kind(G &g) {
    for (;;) {
        int k = rnd(g, DRAKE);
        if (KIND[k].first <= g.depth && KIND[k].last >= g.depth) return k;
        if (KIND[k].first == g.depth + 1 && chance(g, 15)) return k;        // now and then, something from below
    }
}
static void carve(G &g, int x, int y) { if (T(g, x, y) == VOID) T(g, x, y) = CORR; }
static void tunnel(G &g, int a, int b) {
    const Room &p = g.room[a], &q = g.room[b];
    int x = p.x + p.w / 2, y = p.y + p.h / 2, x1 = q.x + q.w / 2, y1 = q.y + q.h / 2;
    bool horizontal = chance(g, 50);
    for (int leg = 0; leg < 2; leg++, horizontal = !horizontal) {
        if (horizontal) while (x != x1) { x += x1 > x ? 1 : -1; carve(g, x, y); }
        else while (y != y1) { y += y1 > y ? 1 : -1; carve(g, x, y); }
    }
}
static void build(G &g) {
    for (int i = 0; i < CELLS; i++) g.tile[i] = VOID, g.seen[i] = 0;
    for (int i = 0; i < MAXMON; i++) g.mon[i].hp = 0;
    for (int i = 0; i < MAXITEM; i++) g.item[i].x = 255;
    const bool last = g.depth >= LAST;
    // Rooms on a 4 x 3 grid of 18 x 9 areas, some left out
    g.nroom = 0;
    for (int r = 0; r < 3; r++)
        for (int c = 0; c < 4; c++) {
            if (chance(g, 18) && !(r == 1 && c == 1)) continue;
            Room q;
            q.w = range(g, 6, 15); q.h = range(g, 3, 7);
            if (last && r == 1 && c == 1) q.w = 15, q.h = 7;
            q.x = 2 + c * 18 + rnd(g, 16 - q.w); q.y = 2 + r * 9 + rnd(g, 8 - q.h);
            g.room[g.nroom++] = q;
            for (int y = 0; y < q.h; y++) for (int x = 0; x < q.w; x++) T(g, q.x + x, q.y + y) = FLOOR;
        }
    for (int a = 1; a < g.nroom; a++) {                 // join each room to the nearest earlier one
        int best = 0, bd = 1 << 20;
        for (int b = 0; b < a; b++) {
            int d = iabs(g.room[a].x - g.room[b].x) / 2 + iabs(g.room[a].y - g.room[b].y);
            if (d < bd) bd = d, best = b;
        }
        tunnel(g, a, best);
    }
    for (int k = 0; k < 3; k++) { int a = rnd(g, g.nroom), b = rnd(g, g.nroom); if (a != b) tunnel(g, a, b); }
    // Doors where a corridor meets a room, with something solid on both sides
    for (int y = 1; y < MH - 1; y++)
        for (int x = 1; x < MW - 1; x++) {
            if (T(g, x, y) != CORR) continue;
            u8 n = T(g, x, y - 1), s = T(g, x, y + 1), w = T(g, x - 1, y), e = T(g, x + 1, y);
            bool ns = n != VOID && s != VOID && w == VOID && e == VOID && (n == FLOOR || s == FLOOR);
            bool we = w != VOID && e != VOID && n == VOID && s == VOID && (w == FLOOR || e == FLOOR);
            if ((ns || we) && chance(g, 65)) T(g, x, y) = chance(g, 60) ? SHUT : OPEN;
        }
    for (int i = 0; i < CELLS; i++) if (g.tile[i] == CORR) g.tile[i] = FLOOR;
    for (int y = 0; y < MH; y++)
        for (int x = 0; x < MW; x++) {
            if (T(g, x, y) != VOID) continue;
            for (int j = imax(0, y - 1); j <= imin(MH - 1, y + 1); j++)
                for (int i = imax(0, x - 1); i <= imin(MW - 1, x + 1); i++)
                    if (!solid(T(g, i, j))) T(g, x, y) = WALL;
        }
    // Furnish: pools and pillars never touch a room's outer ring, so nothing is cut off
    for (int r = 0; r < g.nroom; r++) {
        const Room &q = g.room[r];
        const bool hall = last && q.w == 15 && q.h == 7;
        if (!hall && q.w >= 9 && q.h >= 5 && chance(g, 25)) {
            int cx = 2 * q.x + q.w - 1, cy = 2 * q.y + q.h - 1, rx = q.w - 3, ry = q.h - 3;
            for (int y = q.y + 1; y < q.y + q.h - 1; y++)
                for (int x = q.x + 1; x < q.x + q.w - 1; x++) {
                    int dx = 2 * x - cx, dy = 2 * y - cy;
                    if (dx * dx * ry * ry + dy * dy * rx * rx <= rx * rx * ry * ry) T(g, x, y) = WATER;
                }
        } else if (q.w >= 9 && q.h >= 5 && (hall || chance(g, 45))) {
            int in = q.w / 4;
            T(g, q.x + in, q.y + 1) = T(g, q.x + q.w - 1 - in, q.y + 1) = PILLAR;
            T(g, q.x + in, q.y + q.h - 2) = T(g, q.x + q.w - 1 - in, q.y + q.h - 2) = PILLAR;
        }
        if (hall || chance(g, 88 - 8 * g.depth))        // fewer lit rooms the deeper you go
            for (int k = 0, n = 1 + q.w / 7; k < n; k++) {
                int x = q.x + (2 * k + 1) * q.w / (2 * n), y = q.y - 1;
                if (T(g, x, y) == WALL) T(g, x, y) = TORCH;
            }
    }
    // The hero in one room, the way down in the room furthest from it
    g.px = g.py = 0;
    int x = 0, y = 0, start = rnd(g, g.nroom), goal = 0;
    if (last) for (int r = 0; r < g.nroom; r++) if (g.room[r].w == 15 && g.room[r].h == 7) goal = r;
    if (last && start == goal) start = goal ? 0 : g.nroom - 1;
    while (!spot(g, start, x, y)) start = (start + 1) % g.nroom;
    g.px = x; g.py = y;
    if (!last) {
        flood(g, x, y, true, false);
        int bd = -1;
        for (int r = 0; r < g.nroom; r++) {
            if (r == start) continue;
            int d = g.dist[(g.room[r].y) * MW + g.room[r].x];
            if (d != 255 && d > bd) bd = d, goal = r;
        }
        if (spot(g, goal, x, y)) T(g, x, y) = STAIRS;
    } else {
        const Room &q = g.room[goal];
        put_mon(g, q.x + 6, q.y + 1, DRAKE);
        put_item(g, q.x + 7, q.y + 4, AMULET);
        for (int k = 0; k < 4; k++) add_item(g, goal, GOLD);
    }
    // Inhabitants, never in the first room
    for (int n = 4 + g.depth + rnd(g, 4); n > 0; n--) {
        int r = rnd(g, g.nroom);
        if (r == start || (last && r == goal)) continue;
        if (spot(g, r, x, y)) put_mon(g, x, y, pick_kind(g));
    }
    for (int n = range(g, 2, 4); n--;) add_item(g, -1, GOLD);
    for (int n = range(g, 1, 2); n--;) add_item(g, -1, TORCHES);
    add_item(g, -1, FOOD);
    add_item(g, -1, HEAL);
    if (chance(g, 45)) add_item(g, -1, HEAL);
    if (chance(g, 50)) add_item(g, -1, STRANGE);
    if (chance(g, 40)) add_item(g, -1, SCROLL);
    if (chance(g, 60)) add_item(g, -1, chance(g, 50) ? SWORD : ARMOR);
    if (chance(g, 45)) add_item(g, -1, CHEST);
    if (chance(g, 50)) add_item(g, -1, BONES);
    for (int n = rnd(g, g.depth / 2 + 2); n--;) if (spot(g, -1, x, y)) g.seen[y * MW + x] |= S_TRAP;
    g.breath = 0;
    lights(g);
    see(g);
}

// ---- rules ----
static void hurt(G &g, int d, int killer) {
    g.hp -= d;
    g.events |= EV_HURT;
    if (g.hp <= 0 && !g.state) { g.hp = 0; g.state = 1; g.killer = killer; snd(g, X_DEATH); }
}
static void gain(G &g, int xp) {
    g.xp += xp;
    while (g.xp >= g.nextxp) {
        g.level++;
        g.nextxp = 9 * g.level * (g.level + 1);
        g.maxhp += 5; g.hp = imin(g.maxhp, g.hp + 8);
        if (g.level & 1) g.attack++;
        g.events |= EV_LEVEL; snd(g, X_LEVEL);
        Line(g, 13).s("You feel stronger. Welcome to level ").n(g.level).s("!").end();
    }
}
static void damage(G &g, int i, int d, bool fire) {
    Mon &m = g.mon[i];
    m.hp -= d; m.awake = 1;
    if (m.hp > 0) return;
    m.hp = 0;
    g.kills++;
    g.events |= EV_KILL; snd(g, X_KILL);
    Line(g, 13).s(fire ? "The flames consume the " : "You slay the ").name(m.kind).s(".").end();
    int x = m.x, y = m.y;
    if (m.kind != DRAKE && item_at(g, x, y) < 0) {
        int r = rnd(g, 100);
        if (r < 14) put_item(g, x, y, GOLD);
        else if (r < 20) put_item(g, x, y, HEAL);
        else if (r < 26) put_item(g, x, y, TORCHES);
        else if (r < 34 && m.kind == SKELETON) put_item(g, x, y, SWORD);
    }
    gain(g, KIND[m.kind].xp);
}
static void strike(G &g, int i) {
    Mon &m = g.mon[i];
    const Kind &k = KIND[m.kind];
    int hit = 82 + (g.attack - k.def) * 2;
    if (!m.awake) hit = 100;
    if (!chance(g, imin(97, hit))) { m.awake = 1; snd(g, X_SWING); Line(g, 14).s("You miss the ").name(m.kind).s(".").end(); return; }
    snd(g, X_HIT);
    int d = 1 + rnd(g, g.attack) + g.attack / 3;
    if (!m.awake) d = d * 2 + 1;                        // caught asleep
    g.hitmon = i + 1;
    Line(g, 15).s(m.awake ? "You hit the " : "You catch the ").name(m.kind).s(m.awake ? " for " : " asleep for ").n(d).s(".").end();
    damage(g, i, d, false);
}
static void bite(G &g, Mon &m) {
    const Kind &k = KIND[m.kind];
    if (!chance(g, 78 - g.armor * 2)) { snd(g, X_DODGE); Line(g, 14).s("The ").name(m.kind).s(" misses you.").end(); return; }
    int d = 1 + rnd(g, k.atk * (BITE + GROW * (g.depth - 1)) / 100) - rnd(g, g.armor / 2 + 1);
    if (d <= 0) { snd(g, X_CLANK); Line(g, 14).s("Your armor turns the ").name(m.kind).s("'s blow.").end(); return; }
    Line(g, 8).s("The ").name(m.kind).s(m.kind == GHOST ? " chills you for " : " hits you for ").n(d).s(".").end();
    snd(g, m.kind == GHOST ? X_GHOST : X_HURT);
    hurt(g, d, m.kind);
    if (m.kind == SPIDER && chance(g, 35)) { g.poison = imax(g.poison, 6); Line(g, 9).s("You are poisoned.").end(); }
    if (m.kind == GHOST && g.burn > 10) { g.burn -= g.burn / 3; Line(g, 11).s("Your torch gutters in the cold.").end(); }
}
static bool beside(const Mon &m, int x, int y) {
    int w = m.kind == DRAKE ? 2 : 0, h = m.kind == DRAKE ? 1 : 0;
    return x >= m.x - 1 && x <= m.x + w + 1 && y >= m.y - 1 && y <= m.y + h + 1;
}
static void monsters(G &g) {
    flood(g, g.px, g.py, false, false);
    for (int i = 0; i < MAXMON && !g.state; i++) {
        Mon &m = g.mon[i];
        if (m.hp <= 0) continue;
        const Kind &k = KIND[m.kind];
        bool vis = mon_visible(g, m);
        if (!m.awake) {                                 // your light and noise wake things you can see
            if (vis && chance(g, g.burn > 0 ? k.wake / 2 : k.wake / 5)) {
                m.awake = 1;
                if (m.kind == DRAKE) { snd(g, X_ROAR); Line(g, 8).s("The ember drake opens one burning eye.").end(); }
            }
            continue;
        }
        if (m.kind == DRAKE) {
            if (beside(m, g.px, g.py)) { bite(g, m); continue; }
            if (vis && dist2(g.px - m.x - 1, g.py - m.y) < 90) {
                if (++g.breath == 3) { snd(g, X_INHALE); Line(g, 5).s("The drake draws a long, hot breath...").end(); }
                else if (g.breath >= 4) {
                    g.breath = 0;
                    g.events |= EV_BREATH; snd(g, X_BREATH);
                    int d = range(g, 6, 13) - rnd(g, g.armor / 2 + 1);
                    // a pillar between you and the drake stops the fire
                    if (!clear(g, m.x + 1, m.y + 1, g.px, g.py, true)) Line(g, 13).s("Fire roars past the pillar you hide behind!").end();
                    else { Line(g, 8).s("Fire washes over you for ").n(imax(1, d)).s("!").end(); hurt(g, imax(1, d), DRAKE); }
                }
            } else if (g.breath) g.breath--;
            continue;
        }
        if (m.kind == SLIME && (m.wait ^= 1)) continue; // every other turn
        int here = g.dist[m.y * MW + m.x];
        bool wander = chance(g, k.erratic) || here > 24;
        if (here == 1 && !wander) { bite(g, m); continue; }
        int bx = 0, by = 0, best = wander ? 999 : here;
        int from = rnd(g, 8);
        for (int n = 0; n < 8; n++) {
            int d = (from + n) & 7, dx = dir_x(d), dy = dir_y(d);
            if (!passable(g, m.x, m.y, dx, dy)) continue;
            int x = m.x + dx, y = m.y + dy;
            if ((x == g.px && y == g.py) || mon_at(g, x, y) >= 0) continue;
            int v = g.dist[y * MW + x];
            if (wander) { bx = dx; by = dy; break; }
            if (v < best || (v == best && !bx && !by && chance(g, 40))) best = v, bx = dx, by = dy;
        }
        m.x += bx; m.y += by;
    }
}
static void take(G &g, int i) {
    Item &t = g.item[i];
    int kind = t.kind;
    if (kind == BONES) return;
    t.x = 255;
    snd(g, kind == GOLD ? X_GOLD : kind == FOOD ? X_EAT : kind == SWORD || kind == ARMOR ? X_BLADE : kind == CHEST ? X_CHEST
           : kind == STRANGE ? X_DRINK : kind == AMULET ? X_WIN : X_PICKUP);
    switch (kind) {
    case GOLD: { int n = range(g, 5, 12) + g.depth * rnd(g, 9); g.gold += n; Line(g, 13).s("You find ").n(n).s(" gold.").end(); break; }
    case HEAL: g.potions++; Line(g, 9).s("You pick up a healing potion.").end(); break;
    case TORCHES: g.torches++; Line(g, 13).s("You pick up a torch.").end(); break;
    case FOOD: g.food = imin(1500, g.food + 350); Line(g, 14).s("You eat. That's better.").end(); break;
    case SWORD: g.attack++; Line(g, 15).s("A keener blade! Attack is now ").n(g.attack).s(".").end(); break;
    case ARMOR: g.armor++; Line(g, 15).s("Better armor! Armor is now ").n(g.armor).s(".").end(); break;
    case SCROLL: g.scrolls++; Line(g, 5).s("You pick up a scroll of fire.").end(); break;
    case CHEST: {
        int n = 20 + g.depth * 8 + rnd(g, 20);
        g.gold += n; Line(g, 13).s("The chest holds ").n(n).s(" gold and something useful.").end();
        if (chance(g, 50)) g.potions++; else g.scrolls++;
        break;
    }
    case STRANGE:
        switch (rnd(g, 5)) {
        case 0: g.maxhp += 6; g.hp += 6; Line(g, 10).s("The strange potion makes your heart pound. Health up!").end(); break;
        case 1: g.attack++; Line(g, 10).s("The strange potion burns like courage. Attack up!").end(); break;
        case 2: g.poison = imax(g.poison, 8); Line(g, 10).s("The strange potion was a mistake. You feel sick.").end(); break;
        case 3: for (int c = 0; c < CELLS; c++) if (g.tile[c] != VOID) g.seen[c] |= S_KNOWN;
                Line(g, 10).s("The strange potion shows you every wall of this place.").end(); break;
        default: g.hp = imin(g.maxhp, g.hp + 15); Line(g, 10).s("The strange potion tastes of summer.").end();
        }
        break;
    case AMULET: g.state = 2; g.gold += 500; Line(g, 13).s("You lift the Amulet of Embers. The drake's fire goes out. YOU WIN!").end(); break;
    }
}
static bool hero_step(G &g, int dx, int dy) {           // true if it took a turn
    int nx = g.px + dx, ny = g.py + dy;
    if (nx < 0 || ny < 0 || nx >= MW || ny >= MH || (!dx && !dy)) return false;
    int m = mon_at(g, nx, ny);
    bool open = passable(g, g.px, g.py, dx, dy);
    if (m >= 0 && open) { strike(g, m); return true; }
    if (T(g, nx, ny) == SHUT && !(dx && dy)) { T(g, nx, ny) = OPEN; snd(g, X_DOOR); lights(g); Line(g, 14).s("The door groans open.").end(); return true; }
    if (!open) {                                        // slide along walls when pushed diagonally
        if (dx && dy) {
            if (passable(g, g.px, g.py, dx, 0)) return hero_step(g, dx, 0);
            if (passable(g, g.px, g.py, 0, dy)) return hero_step(g, 0, dy);
        }
        return false;
    }
    g.px = nx; g.py = ny;
    snd(g, X_STEP);
    int i = item_at(g, nx, ny);
    if (i >= 0) take(g, i);
    u8 &s = g.seen[ny * MW + nx];
    if (s & S_TRAP) {
        s = (s & ~S_TRAP) | S_TRAPSEEN;
        int d = range(g, 2, 4 + g.depth);
        snd(g, X_TRAP);
        Line(g, 8).s("A hidden trap! Spikes hit you for ").n(d).s(".").end();
        hurt(g, d, KINDS);
    }
    return true;
}
static void act(G &g, int what) {
    if (g.state) return;
    bool turn = false;
    switch (what) {
    case A_MOVE: turn = hero_step(g, g.dx, g.dy); break;
    case A_REST: turn = true; break;
    case A_TORCH:
        if (g.torches <= 0) Line(g, 14).s("You have no torches left.").end();
        else if (g.burn > 60) Line(g, 14).s("Your torch still burns well.").end();
        else { g.torches--; g.burn = 220; turn = true; snd(g, X_TORCH); Line(g, 13).s("You light a fresh torch.").end(); }
        break;
    case A_POTION:
        if (g.potions <= 0) Line(g, 14).s("You have no healing potions.").end();
        else { g.potions--; int h = 14 + g.level * 2; g.hp = imin(g.maxhp, g.hp + h); g.poison = 0; turn = true; snd(g, X_DRINK); Line(g, 9).s("You drink. Warmth spreads through you.").end(); }
        break;
    case A_SCROLL:
        if (g.scrolls <= 0) { Line(g, 14).s("You have no scrolls.").end(); break; }
        g.scrolls--; turn = true;
        g.events |= EV_FIRE; snd(g, X_FIRE);
        Line(g, 5).s("Fire leaps from the scroll!").end();
        for (int i = 0; i < MAXMON; i++) if (g.mon[i].hp > 0 && mon_visible(g, g.mon[i])) damage(g, i, range(g, 8, 16) + g.level, true);
        break;
    }
    if (!turn) return;
    g.turns++;
    if (g.state) return;
    if (T(g, g.px, g.py) == STAIRS) {
        g.depth++;
        g.events |= EV_STAIRS; snd(g, X_STAIRS);
        build(g);
        if (g.depth >= LAST) Line(g, 11).s("The air is hot. Something vast is sleeping here.").end();
        else { Line(g, 11).s("You climb down to depth ").n(g.depth).s(".").end(); }
        return;
    }
    if (g.burn > 0) {
        g.burn--;
        if (g.burn == 25) Line(g, 13).s("Your torch is burning low.").end();
        if (g.burn == 0) { snd(g, X_TORCHOUT); Line(g, 11).s("Your torch dies. The dark comes closer.").end(); }
    }
    if (g.food > 0) {
        g.food--;
        if (g.food == 200) Line(g, 13).s("You are hungry.").end();
        if (g.food == 0) Line(g, 8).s("You are starving!").end();
    } else if (g.turns % 4 == 0) hurt(g, 1, KINDS + 1);
    if (g.poison > 0) { g.poison--; hurt(g, 1, SPIDER); }
    else if (g.hp < g.maxhp && g.turns % imax(5, HEALTURNS - g.level) == 0) g.hp++;
    if (g.state) return;
    see(g);
    if (rnd(g, 1000) < ROAM) {                          // something comes looking for you, from out of sight
        int x, y;
        if (spot(g, -1, x, y) && !(g.seen[y * MW + x] & S_VIS)) {
            put_mon(g, x, y, pick_kind(g));
            int i = mon_at(g, x, y);
            if (i >= 0) g.mon[i].awake = 1;
        }
    }
    monsters(g);
    g.insight = 0;
    for (int i = 0; i < MAXMON; i++) if (g.mon[i].hp > 0 && mon_visible(g, g.mon[i])) g.insight++;
    g.score = g.gold + g.kills * 5 + (g.depth - 1) * 50;
}
static void fresh(G &g) {
    g.rng = (u32)g.seed * 2654435761u ^ 0x5bd1e995u;
    if (!g.rng) g.rng = 1;
    for (int i = 0; i < 8; i++) rnd(g, 2);
    g.hp = g.maxhp = 24; g.level = 1; g.xp = 0; g.nextxp = 18; g.depth = 1; g.gold = 0;
    g.attack = 4; g.armor = 1; g.food = 1200; g.torches = 2; g.burn = 220; g.potions = 1; g.scrolls = 0;
    g.herofx = g.hitmon = g.burst = 0;
    g.turns = g.state = g.events = g.sounds = g.kills = g.insight = g.poison = g.score = 0;
    g.killer = 0; g.nmsg = 0;
    for (int i = 0; i < 8; i++) g.msg[i][0] = 0;
    build(g);
    Line(g, 14).s("Eight floors down, a drake sleeps on the Amulet of Embers.").end();
    Line(g, 13).s("You light your torch and go in.").end();
}

// ---- a simple player, for the attract mode and for testing ----
static int bot(G &g) {
    int near = -1;
    for (int i = 0; i < MAXMON; i++) {
        const Mon &m = g.mon[i];
        if (m.hp <= 0 || !mon_visible(g, m) || !beside(m, g.px, g.py)) continue;
        if (near < 0 || m.hp < g.mon[near].hp) near = i;
    }
    if (g.hp * 5 < g.maxhp * 2 && g.potions && (g.insight || g.poison)) return A_POTION;
    if (g.scrolls && g.insight && (g.insight >= 3 || g.hp * 2 < g.maxhp || g.depth == LAST)) return A_SCROLL;
    if (g.burn <= 0 && g.torches) return A_TORCH;
    if (near >= 0) {
        for (int k = 0; k < 8; k++) {
            int x = g.px + dir_x(k), y = g.py + dir_y(k);
            if (mon_at(g, x, y) == near && passable(g, g.px, g.py, dir_x(k), dir_y(k))) { g.dx = dir_x(k); g.dy = dir_y(k); return A_MOVE; }
        }
    }
    if (!g.insight && g.hp * 4 < g.maxhp * 3 && g.food > 150) return A_REST;
    // Walk to the nearest visible monster, known item or unexplored edge; to the stairs when nothing is left
    flood(g, g.px, g.py, true, true);
    int best = 255, goal = -1, down = -1;
    for (int y = 1; y < MH - 1; y++)
        for (int x = 1; x < MW - 1; x++) {
            int i = y * MW + x, d = g.dist[i];
            if (g.tile[i] == STAIRS && (g.seen[i] & S_KNOWN) && d != 255) { down = i; continue; }
            if (d == 255 || d == 0 || d >= best || (g.seen[i] & S_TRAPSEEN)) continue;
            bool want = g.tile[i] == SHUT;
            for (int k = 0; !want && k < 4; k++) if (!(g.seen[i + dir_x(k) + dir_y(k) * MW] & S_KNOWN)) want = true;
            if (want) best = d, goal = i;
        }
    for (int i = 0; i < MAXITEM; i++) {
        const Item &t = g.item[i];
        if (t.x == 255 || !t.known || t.kind == BONES) continue;
        int d = g.dist[t.y * MW + t.x];
        if (d && d != 255 && d / 2 < best) best = d / 2, goal = t.y * MW + t.x;
    }
    if (goal < 0 || (g.food < 250 && down >= 0)) goal = down >= 0 ? down : goal;
    if (goal < 0) { int d = rnd(g, 8); g.dx = dir_x(d); g.dy = dir_y(d); return A_MOVE; }
    int x = goal % MW, y = goal / MW;                   // walk the flood back from the goal to the hero
    for (int guard = 0; guard < 300 && g.dist[y * MW + x] > 1; guard++) {
        int d = g.dist[y * MW + x], k;
        for (k = 0; k < 8; k++) {
            int px = x - dir_x(k), py = y - dir_y(k);
            if (px < 0 || py < 0 || px >= MW || py >= MH || g.dist[py * MW + px] != d - 1) continue;
            bool diag = dir_x(k) && dir_y(k);
            if (T(g, x, y) == SHUT || T(g, px, py) == SHUT ? !diag : passable(g, px, py, dir_x(k), dir_y(k))) { x = px; y = py; break; }
        }
        if (k == 8) break;
    }
    g.dx = x - g.px; g.dy = y - g.py;
    if (iabs(g.dx) > 1 || iabs(g.dy) > 1 || chance(g, 2)) { int d = rnd(g, 8); g.dx = dir_x(d); g.dy = dir_y(d); }
    return A_MOVE;
}

// ---- drawing ----
static inline int row_of(const G &g, int y) { return ptr<const u8>(g.rowmap)[y] * g.cols; }
static void cell(G &g, int x, int y, int ch, int at) {
    int o = row_of(g, y) + x;
    ptr<u8>(g.chars)[o] = ch; ptr<u8>(g.attrs)[o] = at;
}
// 0 black, 1-5 torchlit stone from dark to bright, 6-7 remembered, 13 flame yellow, 11 water
static void draw(G &g) {
    const u8 *t = g.tile;
    for (int y = 0; y < MH; y++) {
        u8 *ch = g.newch + y * MW, *at = g.newat + y * MW;
        for (int x = 0; x < MW; x++) {
            int i = y * MW + x, s = g.seen[i];
            u8 c = t[i];
            if (!(s & (S_VIS | S_KNOWN)) || c == VOID) { ch[x] = ' '; at[x] = 0; continue; }
            u32 r = hash(x + g.depth * 97, y);
            bool front = solid(c) && y + 1 < MH && !solid(t[i + MW]);
            int gl = ' ';
            switch (c) {
            case WALL: gl = front ? (r % 5 ? BRICK1 : BRICK2) : WALLTOP; break;
            case TORCH: gl = CTORCH; break;
            case FLOOR: { u32 k = r % 16; if (k < 10) gl = k < 6 ? FLOOR1 : k < 9 ? FLOOR2 : FLOOR3; break; }
            case WATER: gl = CWATER + (r & 1); break;
            case SHUT: gl = DOORSHUT; break;
            case OPEN: gl = DOOROPEN; break;
            case STAIRS: gl = CSTAIRS; break;
            case PILLAR: gl = CPILLAR; break;
            }
            ch[x] = gl;
            const bool now = s & S_VIS;
            const int need = now ? S_VIS : S_KNOWN;
            int v = 0;
            if (solid(c)) {                             // lit by the open cells we know beside it
                for (int j = imax(0, y - 1); j <= imin(MH - 1, y + 1); j++)
                    for (int k = imax(0, x - 1); k <= imin(MW - 1, x + 1); k++)
                        if (!solid(t[j * MW + k]) && (g.seen[j * MW + k] & need)) v = imax(v, light_at(g, k, j, now));
            } else v = light_at(g, x, y, now);
            if (!now && v < 24) { at[x] = (c == WALL && !front) || c == FLOOR ? 6 : 7; continue; }
            int flick = ((int)(hash(g.tick, r & 3) & 15) - 8) * g.flicker / 8;
            if (c == FLOOR) {                           // 16 steps: 4 colors, blended with dot patterns; fire adds 4 more
                int q = v ? (v + flick + (int)(r >> 8 & 15) - 8) / 15 : 0;
                q = q < 1 ? 1 : imin(q, g.burst > 0 ? 19 : 15);
                int lo = q >> 2;
                if (q & 3) ch[x] = SHADE + (q & 3) - 1;
                at[x] = (lo + 1) | lo << 4;
                continue;
            }
            if (v) v += (int)(r >> 8 & 31) - 16 + flick;
            int L = v < 28 ? 1 : v < 70 ? 2 : v < 118 ? 3 : v < 172 ? 4 : 5, dim = L > 2 ? L - 2 : 0;
            switch (c) {
            case WALL: at[x] = front ? L | dim << 4 : (L > 3 ? L - 2 : L > 1 ? L - 1 : 1); break;
            case TORCH: at[x] = 13 | 2 << 4; break;
            case WATER: at[x] = 11 | (L > 2 ? 7 : 6) << 4; break;
            case STAIRS: at[x] = 15 | (dim > 1 ? dim - 1 : 0) << 4; break;
            default: at[x] = L | (dim > 1 ? dim - 1 : 0) << 4;
            }
        }
    }
    auto thing = [&](int x, int y, int c, int color) {
        u8 &a = g.newat[y * MW + x];
        g.newch[y * MW + x] = c;
        a = color | (g.tile[y * MW + x] == FLOOR ? a & 0xF0 : 0);
    };
    static const u8 LOOK[11][2] = {{CGOLD, 13}, {CPOTION, 9}, {CPOTION, 10}, {CTORCH2, 13}, {CFOOD, 12}, {CSWORD, 15},
                                   {CARMOR, 11}, {CSCROLL, 12}, {CCHEST, 13}, {CAMULET, 10}, {CBONES, 12}};
    for (int i = 0; i < CELLS; i++) if (g.seen[i] & S_TRAPSEEN) thing(i % MW, i / MW, CTRAP, 8);
    for (int i = 0; i < MAXITEM; i++) {
        const Item &q = g.item[i];
        if (q.x == 255 || !q.known) continue;
        bool now = g.seen[q.y * MW + q.x] & S_VIS;
        thing(q.x, q.y, LOOK[q.kind][0], now ? LOOK[q.kind][1] : 14);
    }
    auto flash = [&](int x, int y, int at) { g.newat[y * MW + x] = at; };
    for (int i = 0; i < MAXMON; i++) {
        const Mon &m = g.mon[i];
        if (m.hp <= 0) continue;
        if (m.kind == DRAKE) {
            for (int k = 0; k < 6; k++)
                if (g.seen[(m.y + k / 3) * MW + m.x + k % 3] & S_VIS)
                {
                    thing(m.x + k % 3, m.y + k / 3, CDRAKE + k, k % 3 == 2 ? 5 : g.breath >= 3 ? 13 : 8);
                    if (g.hitmon == i + 1) flash(m.x + k % 3, m.y + k / 3, 0 | 15 << 4);
                }
        } else if (mon_visible(g, m)) {
            thing(m.x, m.y, KIND[m.kind].ch, KIND[m.kind].color);
            if (g.hitmon == i + 1) flash(m.x, m.y, 0 | 15 << 4);
        }
    }
    thing(g.px, g.py, g.state == 1 ? CBONES : CHERO, g.poison ? 9 : 15);
    if (g.herofx && g.state != 1) flash(g.px, g.py, g.herofx == 2 ? 0 | 13 << 4 : 15 | 8 << 4);
    for (int y = 0; y < MH; y++) {
        int o = row_of(g, g.oy + y) + g.ox, sy = g.oy + y;
        const bool covered = sy >= g.hy && sy < g.hy + g.hh;
        for (int x = 0; x < MW; x++) {
            int sx = g.ox + x;
            if (covered && sx >= g.hx && sx < g.hx + g.hw) continue;
            ptr<u8>(g.chars)[o + x] = g.newch[y * MW + x];
            ptr<u8>(g.attrs)[o + x] = g.newat[y * MW + x];
        }
    }
}
static int text(G &g, int x, int y, const char *s, int color, int width = 0) {
    int n = 0;
    for (; s[n] && x + n < g.cols - 1; n++) cell(g, x + n, y, (u8)s[n], color);
    for (int k = n; k < width; k++) cell(g, x + k, y, ' ', color);
    return n;
}
static void number(G &g, int right, int y, int v, int color, int width) {
    for (int k = 0; k < width; k++, v /= 10) cell(g, right - k, y, (v || !k) ? '0' + v % 10 : ' ', color);
}
static void bar(G &g, int x, int y, int w, int v, int top, int color) {
    int px = top > 0 ? v * w * 8 / top : 0;
    if (v > 0 && px == 0) px = 1;
    px = px < 0 ? 0 : px > w * 8 ? w * 8 : px;
    for (int k = 0; k < w; k++, px -= 8) cell(g, x + k, y, px >= 8 ? BAR + 7 : px > 0 ? BAR + px - 1 : ' ', color);
}
enum { SIDE = 78, LOGY = 33 };
static void panels(G &g) {
    const int R = 97;
    cell(g, SIDE, 2, CHEART, 8); text(g, SIDE + 2, 2, "Health", 14);
    number(g, R, 2, g.maxhp, 14, 3); cell(g, R - 3, 2, '/', 14); number(g, R - 4, 2, g.hp, g.hp * 3 < g.maxhp ? 8 : 15, 3);
    bar(g, SIDE, 3, 20, g.hp, g.maxhp, g.poison ? 9 : 8);
    cell(g, SIDE, 5, CTORCH, 13); text(g, SIDE + 2, 5, g.burn > 0 ? "Torch" : "Dark!", g.burn > 0 ? 14 : 8, 6);
    bar(g, SIDE, 6, 20, g.burn, 220, 13);
    cell(g, SIDE, 8, CFOOD, 12);
    text(g, SIDE + 2, 8, g.food <= 0 ? "Starving" : g.food <= 200 ? "Hungry" : "Fed", g.food <= 200 ? 8 : 14, 9);
    bar(g, SIDE, 9, 20, g.food, 1500, 12);
    text(g, SIDE, 11, "Depth", 14); number(g, R, 11, g.depth, 15, 3);
    text(g, SIDE, 12, "Level", 14); number(g, R, 12, g.level, 15, 3);
    text(g, SIDE, 13, "Attack", 14); number(g, R, 13, g.attack, 15, 3);
    text(g, SIDE, 14, "Armor", 14); number(g, R, 14, g.armor, 15, 3);
    text(g, SIDE, 15, "Gold", 14); number(g, R, 15, g.gold, 13, 6);
    text(g, SIDE, 17, "Pack", 13); text(g, SIDE + 13, 17, "button", 7);
    cell(g, SIDE, 18, CTORCH2, 13); text(g, SIDE + 2, 18, "Torches", 14); number(g, SIDE + 11, 18, g.torches, 15, 2); text(g, SIDE + 15, 18, "UP", 7);
    cell(g, SIDE, 19, CPOTION, 9); text(g, SIDE + 2, 19, "Healing", 14); number(g, SIDE + 11, 19, g.potions, 15, 2); text(g, SIDE + 15, 19, "LEFT", 7);
    cell(g, SIDE, 20, CSCROLL, 12); text(g, SIDE + 2, 20, "Fire", 14); number(g, SIDE + 11, 20, g.scrolls, 15, 2); text(g, SIDE + 15, 20, "DOWN", 7);
    text(g, SIDE + 2, 21, "Rest", 14); text(g, SIDE + 15, 21, "RIGHT", 7);
    text(g, SIDE, 23, "In sight", 13);
    int y = 24;
    for (int i = 0; i < MAXMON && y < 30; i++) {
        const Mon &m = g.mon[i];
        if (m.hp <= 0 || !mon_visible(g, m)) continue;
        cell(g, SIDE, y, KIND[m.kind].ch, KIND[m.kind].color);
        text(g, SIDE + 2, y, nth(KINDNAMES, m.kind), m.awake ? 14 : 7, 12);
        bar(g, SIDE + 14, y, 6, m.hp, imax(m.hp, KIND[m.kind].hp * (100 + GROW * (g.depth - 1)) / 100), 8);
        y++;
    }
    for (; y < 30; y++) for (int k = 0; k < 20; k++) cell(g, SIDE + k, y, ' ', 0);
    for (int k = 0; k < 6; k++) {                       // the last six messages, newest at the bottom
        int n = g.nmsg - 6 + k;
        text(g, 2, LOGY + k, n >= 0 ? (const char *)g.msg[n & 7] : "", n >= 0 ? g.msgcolor[n & 7] : 0, 96);
    }
}

extern "C" __attribute__((section(".first"), used)) int entry(Game *g, int op, u32 code, int arg) {
    (void)code;
    switch (op) {
    case OP_SIZE: return sizeof(Game);
    case OP_NEW: fresh(*g); return 0;
    case OP_ACT: act(*g, arg); return g->state;
    case OP_DRAW: draw(*g); return 0;
    case OP_PANELS: panels(*g); return 0;
    case OP_BOT: return bot(*g);
    }
    return -1;
}
