// Classical vision on the ground plane. The App's camera never moves, so one fixed projection turns every
// picture into metres: D = metres ahead of Santa's feet, u = across the road (-1 left edge, +1 right edge).
#include <math.h>
#include <string.h>
#include <stdint.h>
#include <stdlib.h>
typedef uint8_t u8;
#define NU 131
#define U0 (-1.3f)
#define DU 0.02f
#define RES 0.25f
#define RING 1024
#define ND 260                    // rows used for the speed measurement
typedef struct { float x0, y0, x1, y1; } View;      // game picture inside the window: x = x0 + X*x1, y = y0 + Y*y1 (X, Y shares of a window with the usual bezel)

static inline void proj(float D, float u, float *x, float *y) {
  float Y = 20.7f / (D + 26.5f) - .045f, l = .5066f - .694f * Y, r = .5110f + .7256f * Y;
  *y = Y; *x = (l + r) / 2 + u * (r - l) / 2;
}
// mean of a small block of pixels
static inline int px(const u8 *im, int w, int h, float x, float y, int kx, int ky, float *c) {
  int xi = (int)x, yi = (int)y; if (xi < 0 || yi < 0 || xi >= w || yi >= h) return 0;
  int a = 0, b = 0, d = 0, n = 0;
  for (int j = 0; j < ky; j++) for (int i = 0; i < kx; i++) { int X = xi + i, Y = yi + j; if (X >= w || Y >= h) continue; const u8 *p = im + 3 * (Y * w + X); a += p[0]; b += p[1]; d += p[2]; n++; }
  c[0] = (float)a / n; c[1] = (float)b / n; c[2] = (float)d / n; return 1;
}
// strip for the speed: brightness with the slow part along the road taken out
#define NO 999.f                 // covered by something that does not move with the road
void strip(const u8 *im, int w, int h, const float *v, float *out, const float *box, int nbox) {
  static float L[ND][NU]; static u8 M[ND][NU];
  for (int r = 0; r < ND; r++) { float D = 1 + r * RES; for (int j = 0; j < NU; j++) { float x, y, c[3]; proj(D, U0 + j * DU, &x, &y); int k = (x > .885f && x < .965f && y > .485f && y < .815f) || (x > .80f && y > .405f && y < .485f); for (int b = 0; b < nbox; b++) k |= x > box[4 * b] && x < box[4 * b + 2] && y > box[4 * b + 1] && y < box[4 * b + 3]; M[r][j] = k;
      x = (v[0] + x * v[2]) * w; y = (v[1] + y * v[3]) * h; L[r][j] = px(im, w, h, x, y, 2, 2, c) ? (c[0] + c[1] + c[2]) / 3 : 0; } }
  const int k = 8;
  for (int j = 0; j < NU; j++) { float s = 0; int n = 0; for (int r = 0; r < k && r < ND; r++) { s += L[r][j]; n++; }
    for (int r = 0; r < ND; r++) { if (r + k < ND) { s += L[r + k][j]; n++; } if (r - k - 1 >= 0) { s -= L[r - k - 1][j]; n--; }
      float q = L[r][j] - s / n; out[r * NU + j] = M[r][j] ? NO : q > 40 ? 40 : q < -40 ? -40 : q; } }
}
// how far (metres) the road moved from strip a (older) to b: best shift in [lo, hi] rows; returns match 0..1 in *q
float shift(const float *a, const float *b, int lo, int hi, float santa_u, float *q) {
  static float S[400]; if (hi > 250) hi = 250; if (lo < -4) lo = -4; int best = lo; float bs = 1e30f, sum = 0; int cnt = 0;
  for (int k = lo; k <= hi; k++) { float e = 0, n = 0;
    for (int r = 24 > -k ? 24 : -k; r + (k > 0 ? k : 0) < ND - 40; r += 2) { const float *pa = a + (r + k) * NU, *pb = b + r * NU;   // rows nearer than 7 m hold Santa and the gauge
      for (int j = 6; j < 112; j++) { float d = pa[j] - pb[j]; int g = pa[j] < 900 && pb[j] < 900; d = d < 0 ? -d : d; e += g ? d > 14 ? 14 : d : 0; n += g; } }
    if (n < 1500) { S[k - lo] = 1e9f; continue; }
    S[k - lo] = (float)(e / n); sum += S[k - lo]; cnt++; if (S[k - lo] < bs) { bs = S[k - lo]; best = k; } }
  if (!cnt) { *q = 0; return 0; }
  *q = 1 - bs / (sum / cnt + 1e-6f); float o = 0; int i = best - lo;
  if (best > lo && best < hi && S[i + 1] < 1e8f && S[i - 1] < 1e8f) { float d = S[i - 1] - 2 * S[i] + S[i + 1]; if (d > 1e-6f) o = .5f * (S[i - 1] - S[i + 1]) / d; if (o > .5f) o = .5f; if (o < -.5f) o = -.5f; }
  return (best + o) * RES;
}

typedef struct {
  float W[RING][NU], C[RING][NU], O[RING][NU], G[RING][NU], P[RING][NU], K[RING][NU], N[RING][NU];  // white, cyan, orange/red, gold, violet-yellow (battery), dark (blade)
  float R[RING][NU][3];                                              // mean colour (for looking at it)
  long tag[RING]; float base[400][3]; int nbase;
} Map;
int map_size(void) { return sizeof(Map); }
void map_clear(Map *m) { memset(m, 0, sizeof *m); for (int i = 0; i < RING; i++) m->tag[i] = -1; }
static inline float cl(float v, float a, float b) { return v < a ? a : v > b ? b : v; }

// One picture into the world map. s = where Santa's feet are (m), santa_u, box list = screen boxes (shares) to leave out.
void accum(Map *m, const u8 *im, int w, int h, const float *v, double s, float santa_u, const float *box, int nbox) {
  long w0 = (long)ceil((s - 5) / RES), w1 = (long)floor((s + 88) / RES);
  static float row[NU][3]; static u8 ok[NU]; static float tmp[NU];
  for (long wr = w0; wr <= w1; wr++) {
    float D = (float)(wr * RES - s) + RES / 2; int i = ((wr % RING) + RING) % RING;
    if (m->tag[i] != wr) { m->tag[i] = wr; size_t z = NU * sizeof(float); memset(m->W[i], 0, z); memset(m->C[i], 0, z); memset(m->O[i], 0, z); memset(m->G[i], 0, z); memset(m->P[i], 0, z); memset(m->K[i], 0, z); memset(m->N[i], 0, z); }
    int kx = D < 25 ? 3 : D < 50 ? 2 : 1, ky = D < 8 ? 4 : D < 25 ? 3 : D < 50 ? 2 : 1, n = 0;
    float sx, sy; proj(D, 0, &sx, &sy);
    for (int j = 0; j < NU; j++) { float u = U0 + j * DU, x, y; proj(D, u, &x, &y); ok[j] = 0;
      if (x < .022f || x > .978f || y > .985f) continue;
      if (x > .885f && x < .965f && y > .485f && y < .815f) continue;                       // skate gauge
      if (x > .845f && y < .455f) continue;                                               // goal, timers, +1
      if (x > .80f && x < .985f && y > .405f && y < .485f) continue;                       // "+1" by the gauge
      if (y < .205f && x > .43f && x < .57f) continue;                                    // metres
      if (y > .92f && x < .16f) continue;                                                 // back button
      if (D < 7.5f && D > -4.5f && fabsf(u - santa_u) < .30f) continue;                      // Santa himself (his head reaches up the picture)
      int skip = 0; for (int b = 0; b < nbox; b++) if (x > box[4 * b] && x < box[4 * b + 2] && y > box[4 * b + 1] && y < box[4 * b + 3]) skip = 1; if (skip) continue;
      ok[j] = px(im, w, h, (v[0] + x * v[2]) * w, (v[1] + y * v[3]) * h, kx, ky, row[j]); if (ok[j] && fabsf(u) < .9f) tmp[n++] = row[j][0] + row[j][1] + row[j][2]; }
    // the bare road's brightness at this distance: a low quantile of the row, slowly followed
    int di = (int)((D + 6) / RES); if (di < 0) di = 0; if (di > 399) di = 399; float *B = m->base[di];
    if (n > 20) { int hist[96] = {0}; for (int k = 0; k < n; k++) { int q = (int)(tmp[k] / 8); hist[q > 95 ? 95 : q]++; } int c = 0, q = 0; while (q < 95 && (c += hist[q]) < n * .3f) q++; float b = (q + .5f) * 8 / 3;
      if (B[0] == 0) B[0] = cl(b, 60, 135); else B[0] += .04f * cl(cl(b, 60, 140) - B[0], -6, 3); }
    float b0 = B[0] ? B[0] : 100, T = 20 + 22 * cl(1 - D / 90, 0, 1);
    for (int j = 0; j < NU; j++) { if (!ok[j]) continue; float r = row[j][0], g = row[j][1], b = row[j][2], L = (r + g + b) / 3, dl = L - b0;
      float cy = cl((b - r - 62) / 40, 0, 1) * cl((L - b0 - 4) / 20, 0, 1);               // light blue
      float gr = g > r + 25 && g > b + 8;                                                 // the green goal line
      float wh = gr ? 0 : cl(dl / T - .5f, 0, 1) * cl((b - r + 14) / 12, 0, 1) * (1 - cy);
      float og = cl((r - b - 45) / 40, 0, 1) * cl((r - 130) / 40, 0, 1);
      float go = r > 150 && g > .62f * r && r - b > 55 ? 1 : 0;
      float vi = (b > g + 38 && r > g - 12 && L > b0) || (r > 170 && g > 140 && b < 150 && r - b > 40) ? 1 : 0;     // violet rim or yellow flash
      float dk = cl((b0 - 14 - L) / 20, 0, 1);
      float a = 1 / (m->N[i][j] + 1), amin = D < 20 ? .22f : .14f; if (a < amin) a = amin; m->N[i][j] += 1;
#define UPD(M, e) m->M[i][j] += a * ((e) - m->M[i][j])
      UPD(W, wh); UPD(C, cy); UPD(O, og); UPD(G, go); UPD(P, vi); UPD(K, dk); for (int q = 0; q < 3; q++) m->R[i][j][q] += a * (row[j][q] - m->R[i][j][q]);
#undef UPD
    }
  }
}

// Santa: his red coat, always at the same height of the picture. Returns x (share) and the red mass; near = where to expect him (<0: anywhere)
float santa_x(const u8 *im, int w, int h, const float *v, float near, float *mass) {
  static float H[512]; const int N = 216; memset(H, 0, sizeof H); int y0 = (int)((v[1] + .625f * v[3]) * h), y1 = (int)((v[1] + .705f * v[3]) * h);
  for (int k = 0; k < N; k++) { float X = (k + .5f) / N; int x = (int)((v[0] + X * v[2]) * w); if (x < 0 || x >= w) continue; int c = 0;
    for (int y = y0; y < y1; y++) { const u8 *q = im + 3 * (y * w + x); if (q[0] > 85 && q[0] > 1.5f * q[1] && q[0] > 1.35f * q[2] && q[1] < 130 && q[1] < q[2] + 12) c++; } H[k] = (float)c / (y1 - y0); }
  int hw = (int)(.055f * N); float best = -1; int bk = 0; float cum[513]; cum[0] = 0; for (int k = 0; k < N; k++) cum[k + 1] = cum[k] + H[k];
  for (int k = 0; k < N; k++) { int a = k - hw < 0 ? 0 : k - hw, b = k + hw + 1 > N ? N : k + hw + 1; float m = cum[b] - cum[a]; if (near >= 0) { float d = fabsf((k + .5f) / N - near); m *= d < .04f ? 1 : cl(1 - (d - .04f) * 4, .1f, 1); } if (m > best) { best = m; bk = k; } }
  float c = bk; for (int it = 0; it < 4; it++) { float s = 0, t = 0; for (int k = (int)c - hw - 3; k <= (int)c + hw + 3; k++) if (k >= 0 && k < N) { float d = fabsf(k - c) / (hw + 3), q = H[k] * (1 - d * d); if (q > 0) { s += q; t += q * k; } } if (s > 0) c = t / s; }
  *mass = best; return (c + .5f) / N;
}

// ---------------------------------------------------------------- what stands on the road, from the map
#define MR 360
static float ex(const Map *m, const float A[RING][NU], long wr, int j) { int i = ((wr % RING) + RING) % RING; return m->tag[i] == wr ? A[i][j] : 0; }
// obstacles -> rows of 7: kind (0 solid, 1 rail), u0, u1, s0, s1, how light blue, how fiery its front is.  parts -> rows of 8: map (0 cyan 1 orange 2 gold 3 battery), u, half width, s0, s1, area, s of the middle, seen
int extract(const Map *m, double s, float *out, int maxo, float *parts, int maxp, int *npart) {
  static u8 B[MR][NU], Q[MR][NU], rail[MR]; static short st[MR * NU][2]; long w0 = (long)floor((s - 4) / RES); int no = 0;
  int nr = (int)(78 / RES); if (nr > MR) nr = MR;
  int jl = 13, jr = 117;                                             // |u| <= 1.04
  for (int r = 0; r < nr; r++) { int i = (((w0 + r) % RING) + RING) % RING, ok = m->tag[i] == w0 + r, c = 0, n = 0;
    for (int j = 0; j < NU; j++) { B[r][j] = ok && m->N[i][j] >= 2 && m->W[i][j] > .45f; if (ok && j >= 25 && j <= 105 && m->N[i][j] >= 1) { n++; c += m->W[i][j] > .3f; } }
    rail[r] = n > 30 && c > .82f * n; }
  for (int r = 0; r < nr; r++) if (rail[r]) { int e = r; while (e + 1 < nr && (rail[e + 1] || (e + 2 < nr && rail[e + 2]))) e++; float D = (float)((w0 + r) * RES - s); int thick = 0, cols = 0;   // walls side by side also span the road, but they are tall: a rail has bare road right behind it
      for (int j = 25; j <= 105; j++) { int c = 0; for (int q = e + 3; q <= e + 8 && q < nr; q++) c += ex(m, m->W, w0 + q, j) > .35f; cols++; thick += c >= 3; }
      if ((e - r + 1) * RES < 2.0f + .035f * D && thick < .5f * cols && no < maxo) { float *o = out + 7 * no++; o[0] = 1; o[1] = -1; o[2] = 1; o[3] = (float)((w0 + r) * RES - s); o[4] = (float)((w0 + e + 1) * RES - s);
        for (int q = r - 2 < 0 ? 0 : r - 2; q <= e + 2 && q < nr; q++) memset(B[q], 0, NU); }
      r = e; }
  // the lane marks: thin things on the middle line
  for (int r = 0; r < nr; r++) { int l = 0, q = 0; for (int j = 57; j <= 60; j++) l += B[r][j]; for (int j = 70; j <= 73; j++) q += B[r][j]; if (l < 3 && q < 3) for (int j = 60; j <= 70; j++) B[r][j] = 0; else if (l < 3) { for (int j = 60; j <= 63; j++) B[r][j] = 0; } else if (q < 3) for (int j = 67; j <= 70; j++) B[r][j] = 0; }
  // posts and spikes of one row belong together: close gaps he could not use
  memset(Q, 0, sizeof Q);
  for (int r = 0; r < nr; r++) { u8 v[NU]; for (int j = 0; j < NU; j++) { v[j] = 0; for (int q = r - 2; q <= r + 2; q++) if (q >= 0 && q < nr) v[j] |= B[q][j]; }
    int last = -99; for (int j = 0; j < NU; j++) if (v[j]) { if (j - last <= 11 && last >= 0) for (int k = last; k < j; k++) v[k] = 1; last = j; }
    for (int j = 0; j < NU;) { if (!v[j]) { j++; continue; } int e = j; while (e < NU && v[e]) e++; int a = j < jl ? jl : j, b = e > jr + 1 ? jr + 1 : e;
      if (b - a >= 9) memset(Q[r] + a, 1, b - a); j = e; } }
  // the snow at the road's edge is no obstacle: runs that hug an edge and stay narrow
  for (int r = 0; r < nr; r++) { int e = jl; while (e <= jr && Q[r][e]) e++; if (e - jl < 14) memset(Q[r] + jl, 0, e - jl); e = jr; while (e >= jl && Q[r][e]) e--; if (jr - e < 14) memset(Q[r] + e + 1, 0, jr - e); }
  // front edges, column by column; neighbours with the same front make one piece
  static short F[NU][12], F0[NU][12], G[NU][12]; int nf[NU];
  for (int j = 0; j < NU; j++) { nf[j] = 0; if (j < jl || j > jr) continue; for (int r = 0; r < nr;) { if (!Q[r][j]) { r++; continue; } int e = r; while (e < nr && (Q[e][j] || (e + 1 < nr && Q[e + 1][j]))) e++;
        if (e - r >= 2 && nf[j] < 12) { F0[j][nf[j]] = F[j][nf[j]] = r; G[j][nf[j]++] = e; } r = e; } }
  for (int j = jl; j <= jr; j++) for (int k = 0; k < nf[j]; k++) { if (F[j][k] < 0) continue; int f0 = F[j][k], g = G[j][k], e = j, fmin = f0, last = f0; F[j][k] = -1; int gs = g, n = 1;
      for (int q = j + 1; q <= jr; q++) { int hit = -1; for (int z = 0; z < nf[q]; z++) if (F[q][z] >= 0 && abs(F[q][z] - last) <= 4 && abs(F[q][z] - f0) <= 10) hit = z; if (hit < 0) break; last = F[q][hit]; if (last < fmin) fmin = last; gs += G[q][hit]; n++; F[q][hit] = -1; e = q; }
      if (n < 5 || no >= maxo) continue; g = gs / n; float a = (float)((w0 + fmin + 2) * RES - s), b = (float)((w0 + g - 2) * RES - s), D = a > 0 ? a : 0, sm = 3.0f + .075f * D; // how much of the length is only its height seen from above
      float *o = out + 7 * no++; o[0] = 0; o[1] = U0 + j * DU; o[2] = U0 + e * DU; o[3] = a; o[4] = b - sm > a + .8f ? b - sm : a + .8f; if (b - sm > a + 2.2f) o[4] = a + .8f;
      // where a column is longer than one thing's height explains, a second one stands behind it with its foot hidden
      { int q0 = -1; float es = 0; int en = 0; for (int q = j; q <= e + 1; q++) { float end = 0; if (q <= e) for (int z = 0; z < nf[q]; z++) if (F0[q][z] >= fmin - 1 && F0[q][z] <= fmin + 12) end = (float)((w0 + G[q][z] - 2) * RES - s); float back = (end - 3.0f) / 1.075f; int far = q <= e && back > a + 1.9f && back < a + 12;
          if (far) { if (q0 < 0) { q0 = q; es = 0; en = 0; } es += back; en++; } else if (q0 >= 0) { if (en >= 7 && no < maxo) { float *z = out + 7 * no++; z[0] = 2; z[1] = U0 + q0 * DU; z[2] = U0 + (q - 1) * DU; z[3] = es / en; z[4] = z[3] + .8f; z[5] = z[6] = 0; } q0 = -1; } } }
      float cy = 0, og = 0; for (int q = j; q <= e; q++) { float c1 = 0, c2 = 0; for (int r = fmin - 2; r <= fmin + 10; r++) { float z = ex(m, m->C, w0 + r, q), y1 = ex(m, m->O, w0 + r, q), y2 = ex(m, m->G, w0 + r, q), y3 = ex(m, m->P, w0 + r, q); if (z > c1) c1 = z; y1 = y1 > y2 ? y1 : y2; y1 = y1 > y3 ? y1 : y3; if (y1 > c2) c2 = y1; } cy += c1 > .4f; og += c2 > .4f; } o[5] = cy / n; o[6] = og / n; }
  // coloured things
  int np = 0; const float(*M[4])[NU] = {m->C, m->O, m->G, m->P};
  for (int c = 0; c < 4; c++) { float th = c == 0 ? .4f : c == 1 ? .45f : .35f; memset(B, 0, sizeof B);
    for (int r = 0; r < nr; r++) for (int j = 10; j <= 120; j++) B[r][j] = ex(m, M[c], w0 + r, j) > th;
    for (int r = 0; r < nr; r++) for (int j = 10; j <= 120; j++) if (B[r][j]) { int sp = 0, n = 0, a = j, b = j, r0 = r, r1 = r; double su = 0, sr = 0, seen = 0, rb = 0; st[sp][0] = r; st[sp++][1] = j; B[r][j] = 0;
          while (sp) { int y = st[--sp][0], x = st[sp][1]; n++; su += x; sr += y; seen += ex(m, m->N, w0 + y, x); { const float *cc = m->R[(((w0 + y) % RING) + RING) % RING][x]; rb += cc[0] - cc[2]; } if (x < a) a = x; if (x > b) b = x; if (y < r0) r0 = y; if (y > r1) r1 = y;
            for (int dy = -3; dy <= 3; dy++) for (int dx = -2; dx <= 2; dx++) { int Y = y + dy, X = x + dx; if (Y >= 0 && Y < nr && X >= 10 && X <= 120 && B[Y][X]) { B[Y][X] = 0; st[sp][0] = Y; st[sp++][1] = X; } } }
          if (n >= 6 && np < maxp) { float *o = parts + 9 * np++; o[8] = (float)(rb / n); o[0] = c; o[1] = U0 + (float)(su / n) * DU; o[2] = (b - a + 1) * DU / 2; o[3] = (float)((w0 + r0) * RES - s); o[4] = (float)((w0 + r1 + 1) * RES - s); o[5] = n; o[6] = (float)((w0 + sr / n) * RES - s); o[7] = (float)(seen / n); } } }
  *npart = np; return no;
}

// A saw on its rail: how unlike the road each place just above the rail is. Returns its u, *q = how clear.
float blade(const u8 *im, int w, int h, const float *v, float D, float base, float *q) {
  float S[NU]; float H = .055f * (D + 26.5f); 
  for (int j = 0; j < NU; j++) { S[j] = 0; float u = U0 + j * DU; if (fabsf(u) > 1.08f) continue; int n = 0; for (int k = 0; k < 8; k++) { float x, y, c[3]; proj(D + .9f + H * (k + .5f) / 8, u, &x, &y); if (x > .885f && x < .965f && y > .485f && y < .815f) continue; if (px(im, w, h, (v[0] + x * v[2]) * w, (v[1] + y * v[3]) * h, 2, 2, c)) { float L = (c[0] + c[1] + c[2]) / 3, br = c[2] - c[0]; n++; S[j] += L > 25 && br > -28 ? cl((18 + .17f * D - br) / 14, 0, 1) : 0; } } if (n) S[j] /= n; }
  float best = 0, tot = 0; int bj = 0; for (int j = 9; j < NU - 9; j++) { float a = 0; for (int k = -8; k <= 8; k++) a += S[j + k]; if (a > best) { best = a; bj = j; } } for (int j = 0; j < NU; j++) tot += S[j];
  float c = bj, s = 0, t = 0; for (int k = -12; k <= 12; k++) { int j = bj + k; if (j < 0 || j >= NU) continue; s += S[j]; t += S[j] * j; } if (s > 0) c = t / s; *q = best / 17; return U0 + c * DU;
}
// The fire of a burner at (u, D): for each of 36 directions on the ground plane (0..170 deg from "across"), how much fire lies along both jets. J = height shift (m) of the jets
void fire(const u8 *im, int w, int h, const float *v, float D, float uc, float *S) {
  for (int a = 0; a < 36; a++) { float th = a * 5 * 3.14159265f / 180, sum = 0; int n = 0; for (int sg = -1; sg <= 1; sg += 2) for (int k = 1; k <= 8; k++) { float R = .7f + k * .5f, u = uc + sg * R * cosf(th) / 5.1f, d = D + sg * R * sinf(th), x, y, c[3]; float dl = d + 2.0f * (d + 26.5f) / 22.f; proj(dl, u, &x, &y); n++;
        if (px(im, w, h, (v[0] + x * v[2]) * w, (v[1] + y * v[3]) * h, 2, 2, c)) sum += cl((c[0] - c[2] - 40) / 60, 0, 1) * (c[0] > 150); } S[a] = sum / n; }
}
void base_at(const Map *m, float D, float *b) { int di = (int)((D + 6) / RES); if (di < 0) di = 0; if (di > 399) di = 399; *b = m->base[di][0]; }
