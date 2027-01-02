// Simulated annealing placer for the next board. Used by layout.py --place. Input and output are plain text on stdin and stdout.
//   P ref w h ox oy fixed x y rot x0 y0 x1 y1 margin    courtyard size and centre offset at 0 degrees, and the allowed area
//   N weight                                            starts a net
//   C part dx dy                                        a pad of the current net, by part index
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <random>
#include <string>
#include <vector>
using namespace std;
struct Part { string ref; double w, h, ox, oy, x, y, X0, Y0, X1, Y1, m; int fixed, r; vector<int> nets; double l, t, rr, b; };
struct Pin { int p; double dx, dy; };
struct Net { double w; vector<Pin> pins; double cost; };
vector<Part> P; vector<Net> N;
static void turn(int r, double dx, double dy, double &x, double &y) {
    switch (r & 3) { case 0: x = dx; y = dy; break; case 1: x = dy; y = -dx; break; case 2: x = -dx; y = -dy; break; default: x = -dy; y = dx; }
}
static void box(Part &p) {
    double cx, cy; turn(p.r, p.ox, p.oy, cx, cy);
    double w = (p.r & 1 ? p.h : p.w) / 2 + p.m, h = (p.r & 1 ? p.w : p.h) / 2 + p.m;
    p.l = p.x + cx - w; p.rr = p.x + cx + w; p.t = p.y + cy - h; p.b = p.y + cy + h;
}
static double wire(const Net &n) {
    double a = 1e9, b = -1e9, c = 1e9, d = -1e9;
    for (auto &q : n.pins) { double x, y; turn(P[q.p].r, q.dx, q.dy, x, y); x += P[q.p].x; y += P[q.p].y; a = min(a, x); b = max(b, x); c = min(c, y); d = max(d, y); }
    return n.w * (b - a + d - c);
}
static double clash(int i) {                       // overlap of part i with all others and with the edge of its area
    Part &p = P[i]; double s = 0;
    for (size_t j = 0; j < P.size(); j++) if ((int)j != i) {
        Part &q = P[j];
        double w = min(p.rr, q.rr) - max(p.l, q.l); if (w <= 0) continue;
        double h = min(p.b, q.b) - max(p.t, q.t); if (h <= 0) continue;
        s += w * h + 0.3 * min(w, h);
    }
    double e = max(0., p.X0 - p.l) + max(0., p.rr - p.X1) + max(0., p.Y0 - p.t) + max(0., p.b - p.Y1);
    return s + 4 * e;
}
int main(int argc, char **argv) {
    long moves = argc > 1 ? atol(argv[1]) : 20000000; unsigned seed = argc > 2 ? atoi(argv[2]) : 1;
    double warm = argc > 3 ? atof(argv[3]) : 0;      // how far into the cooling to start. Above 0 it keeps the given places and refines them
    string k;
    while (cin >> k) {
        if (k == "P") { Part p; cin >> p.ref >> p.w >> p.h >> p.ox >> p.oy >> p.fixed >> p.x >> p.y >> p.r >> p.X0 >> p.Y0 >> p.X1 >> p.Y1 >> p.m; P.push_back(p); }
        else if (k == "N") { Net n; cin >> n.w; N.push_back(n); }
        else if (k == "C") { Pin q; cin >> q.p >> q.dx >> q.dy; N.back().pins.push_back(q); }
    }
    for (size_t i = 0; i < N.size(); i++) for (auto &q : N[i].pins) { auto &v = P[q.p].nets; if (find(v.begin(), v.end(), (int)i) == v.end()) v.push_back(i); }
    mt19937 g(seed); uniform_real_distribution<double> U(0, 1);
    vector<int> mv; for (size_t i = 0; i < P.size(); i++) { if (!P[i].fixed) { mv.push_back(i); if (P[i].x < -900) { P[i].x = P[i].X0 + U(g) * (P[i].X1 - P[i].X0); P[i].y = P[i].Y0 + U(g) * (P[i].Y1 - P[i].Y0); } } box(P[i]); }
    for (auto &n : N) n.cost = wire(n);
    for (long s = 0; s < moves; s++) {
        double f = warm + (1 - warm) * s / moves, T = 30 * pow(0.0006, f), lam = 1.5 * pow(400, f), reach = 60 * pow(0.006, f) + 0.15;
        int i = mv[(size_t)(U(g) * mv.size()) % mv.size()], j = -1; Part a = P[i], b;
        double before = lam * clash(i);
        double u = U(g);
        if (u < 0.12) P[i].r = (P[i].r + 1 + (int)(U(g) * 3)) & 3;
        else if (u < 0.2) { j = mv[(size_t)(U(g) * mv.size()) % mv.size()]; if (j == i || fabs(P[j].w - P[i].w) > 2 || P[j].X0 != P[i].X0) continue; b = P[j]; before += lam * clash(j); swap(P[i].x, P[j].x); swap(P[i].y, P[j].y); }
        else { P[i].x += (U(g) * 2 - 1) * reach; P[i].y += (U(g) * 2 - 1) * reach; if (U(g) < 0.1) P[i].r = (P[i].r + 1) & 3; }
        box(P[i]); if (j >= 0) box(P[j]);
        double after = lam * clash(i) + (j >= 0 ? lam * clash(j) : 0), dw = 0;
        for (int n : P[i].nets) dw += wire(N[n]) - N[n].cost;
        if (j >= 0) for (int n : P[j].nets) if (find(P[i].nets.begin(), P[i].nets.end(), n) == P[i].nets.end()) dw += wire(N[n]) - N[n].cost;
        double d = after - before + dw;
        if (d <= 0 || U(g) < exp(-d / T)) { for (int n : P[i].nets) N[n].cost = wire(N[n]); if (j >= 0) for (int n : P[j].nets) N[n].cost = wire(N[n]); }
        else { P[i] = a; if (j >= 0) P[j] = b; }
    }
    double tot = 0, cl = 0; for (auto &n : N) tot += wire(n); for (int i : mv) cl += clash(i);
    fprintf(stderr, "seed %u wire %.0f overlap %.2f\n", seed, tot, cl);
    for (int i : mv) if (clash(i) > 1e-6) fprintf(stderr, "  overlap %s %.3f\n", P[i].ref.c_str(), clash(i));
    for (auto &p : P) printf("%s %.3f %.3f %d\n", p.ref.c_str(), p.x, p.y, p.r * 90);
}
