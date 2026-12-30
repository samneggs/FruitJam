// Plays many games with the built-in bot, checking the rules after every turn. sim first count
#include "game.cpp"
#include <algorithm>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vector>
#define CHECK(c) do { if (!(c)) { printf("FAILED %s  seed %d depth %d turn %d hero %d,%d\n", #c, g.seed, g.depth, g.turns, g.px, g.py); exit(1); } } while (0)
static Game g;
static u8 ch[4000], at[4000], rm[40];
int main(int n, char **v) {
    int first = n > 1 ? atoi(v[1]) : 1, count = n > 2 ? atoi(v[2]) : 200;
    for (int i = 0; i < 40; i++) rm[i] = i;
    int wins = 0, stuck = 0, killers[KINDS + 2] = {}, deaths[LAST + 1] = {}, levels = 0; long turns = 0; std::vector<int> depth, lv;
    for (int s = first; s < first + count; s++) {
        memset((void *)&g, 0xAA, sizeof g);
        g.chars = (adr)ch; g.attrs = (adr)at; g.rowmap = (adr)rm; g.cols = 100; g.ox = g.oy = 1; g.tick = 0; g.flicker = 3; g.hx = g.hy = g.hw = g.hh = 0; g.seed = s;
        entry(&g, OP_NEW, 0, 0);
        int d0 = 0;
        while (!g.state && g.turns < 12000) {
            if (g.depth != d0) {                        // a new level: everything must be reachable
                d0 = g.depth; levels++;
                CHECK(g.nroom >= 2);
                flood(g, g.px, g.py, true, false);
                bool goal = false;
                for (int i = 0; i < CELLS; i++) {
                    int x = i % MW, y = i / MW;
                    if (!solid(g.tile[i])) CHECK(x > 0 && y > 0 && x < MW - 1 && y < MH - 1);
                    if (walkable(g.tile[i])) CHECK(g.dist[i] != 255 || mon_at(g, x, y) >= 0);
                    if (g.tile[i] == STAIRS) goal = true;
                }
                for (auto &q : g.item) if (q.x != 255) { CHECK(g.dist[q.y * MW + q.x] != 255); if (q.kind == AMULET) goal = true; }
                CHECK(goal);
                for (auto &m : g.mon) if (m.hp > 0) CHECK(walkable(T(g, m.x, m.y)));
            }
            int before = g.turns;
            for (int k = 0; k < 40 && g.turns == before; k++) entry(&g, OP_ACT, 0, entry(&g, OP_BOT, 0, 0));
            if (g.turns == before) { entry(&g, OP_ACT, 0, A_REST); }
            CHECK(walkable(T(g, g.px, g.py)) && g.hp <= g.maxhp && g.food >= 0);
            for (int i = 0; i < MAXMON; i++) if (g.mon[i].hp > 0) { CHECK(mon_at(g, g.mon[i].x, g.mon[i].y) == i); CHECK(walkable(T(g, g.mon[i].x, g.mon[i].y)) ); }
            CHECK(mon_at(g, g.px, g.py) < 0);
            if (g.turns % 16 == 0) { entry(&g, OP_DRAW, 0, 0); entry(&g, OP_PANELS, 0, 0); }
        }
        turns += g.turns; depth.push_back(g.depth); lv.push_back(g.level);
        if (g.state == 2) wins++; else if (g.state == 1) { killers[g.killer]++; deaths[g.depth]++; } else stuck++;
    }
    std::sort(depth.begin(), depth.end()); std::sort(lv.begin(), lv.end());
    printf("games %d, levels %d, won %.1f%%, unfinished %d, median depth %d, level %d, average turns %ld\n  deaths by depth", count, levels, 100.0 * wins / count, stuck, depth[count / 2], lv[count / 2], turns / count);
    for (int i = 1; i <= LAST; i++) printf(" %d", deaths[i]);
    printf("\n  killers");
    for (int i = 0; i < KINDS; i++) printf(" %s:%d", nth(KINDNAMES, i), killers[i]);
    printf(" trap:%d hunger:%d\n", killers[KINDS], killers[KINDS + 1]);
}
