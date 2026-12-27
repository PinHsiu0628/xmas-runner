// Where to run: the best way through everything seen, by dynamic programming over time x place x shield.
// Units: seconds, metres along the road, u across it (-1..1). All positions s are measured from Santa's place at time 0 of the plan.
#include <math.h>
#include <string.h>
#define NU 95                       // u = -.94 .. .94
#define DU .02f
#define UL (-.94f)
#define KM 264
#define NL 4                        // layers: no new shield, or the 1st / 2nd / 3rd shield ahead taken
typedef struct { float dt, vmax, body, soft, front, back, chit, csoft, cmove, cacc, umax, tpad, tgrow, ppad, cen, rsaw, rback, rfront, fast, ago, wrear, sure, tsure, trun, wrun, vtop, cfast; int K; } Par;
static float H[KM][NU];             // danger of being at u at step k (cost)
static float G[KM][NU];             // worth picked up there
static inline float cl(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static void add(int k, float a, float b, float w, const Par *P, float pad) {   // a..b is solid: full cost within the body's width, a slope beside it
  float in = P->body + pad, so = P->soft; int j0 = (int)ceilf((a - in - so - UL) / DU), j1 = (int)floorf((b + in + so - UL) / DU); if (j0 < 0) j0 = 0; if (j1 > NU - 1) j1 = NU - 1;
  for (int j = j0; j <= j1; j++) { float u = UL + j * DU, d = u < a ? a - u : u > b ? u - b : 0, c = d <= in ? P->chit : P->csoft * (1 - (d - in) / so) * (1 - (d - in) / so); c *= w; if (c > H[k][j]) H[k][j] = c; }
}
// solid: n x 4 (u0 u1 s0 s1). saw: n x 3 (u s vu). fire: n x 4 (u s angle-now w). pick: n x 4 (kind u s worth). path: K+1 values out. returns the cost; *hit = part of it that is collisions
float plan(const Par *P, float u0, const float *S, float shield, const float *solid, int ns, const float *saw, int nw, const float *fire, int nf, const float *pick, int np, const float *prev, float *path, float *hit) {
  int K = P->K > KM - 1 ? KM - 1 : P->K; memset(H, 0, sizeof H); memset(G, 0, sizeof G);
  float shk[NL - 1], shu[NL - 1]; int nsh = 0;
  float last = -P->ago;                                      // when he last skated; what he passed while skating still reaches as far back just after
  for (int k = 0; k <= K; k++) { float t = k * P->dt, s = S[k], v = (S[k < K ? k + 1 : k] - S[k < K ? k : k - 1]) / P->dt, pad = P->ppad * (t < .5f ? t / .5f : 1), tp = v * (P->tpad + P->tgrow * t); if (v > P->fast) last = t; int tail = t - last < .35f;
    for (int i = 0; i < ns; i++) { const float *o = solid + 4 * i; float a = o[2] + P->front + (v > P->fast ? P->rfront : 0), far = o[2] + P->back + (o[3] - o[2] - .8f) + (tail ? P->rback : 0), b = tail ? o[2] + (P->tsure * v > P->sure ? P->tsure * v : P->sure) + (o[3] - o[2] - .8f) : far;
      /* skating, an obstacle has caught him up to 2.9 m after its front, but behind the first 1.2 m only one time in four: when two rows leave no clean way between them, that is the better risk */
      if (s > a && s < b) add(k, o[0], o[1], 1, P, pad); else if (s > a - tp && s < b + tp) add(k, o[0], o[1], .5f * (s < a ? 1 - (a - s) / tp : 1 - (s - b) / tp), P, pad);
      if (!tail && s >= b && s < o[2] + P->trun * v) add(k, o[0], o[1], P->wrun, P, pad);      /* running at 31.5 m/s: 1 hit in 28 from 2.1 to 2.9 m behind the front, none at 23 m/s */
      if (tail && s >= b && s < far + tp) add(k, o[0], o[1], P->wrear * (s < far ? 1 : .5f * (1 - (s - far) / tp)), P, pad); }
    for (int i = 0; i < nw; i++) { const float *o = saw + 3 * i; float a = o[1] + P->front, b = o[1] + 1.7f; if (s > a - tp && s < b + tp) { float u = o[0] + o[2] * t; float e = u > .95f ? 1.9f - u : u < -.95f ? -1.9f - u : u; float w = s < a ? .5f * (1 - (a - s) / tp) : s > b ? .5f * (1 - (s - b) / tp) : 1; if (v > P->fast) add(k, e - .35f, e + .35f, P->rsaw * w, P, pad);      /* skating, a blade has caught him from .43 away about every third time; running, never beyond .22 */ add(k, e - .18f - .05f * t, e + .18f + .05f * t, w, P, pad); } }
    for (int i = 0; i < nf; i++) { const float *o = fire + 4 * i; float d = o[1] - s; if (d > 6.4f || d < -6.4f) continue; float th = o[2] + o[3] * t; if (fabsf(d) < 1.6f) add(k, o[0] - .07f, o[0] + .07f, 1, P, pad);
      float c = cosf(th), z = sinf(th); for (int sg = -1; sg <= 1; sg += 2) for (int q = 0; q <= 11; q++) { float R = .5f + q * .42f, fd = d + sg * R * z; if (fd > -1.1f && fd < 1.1f) { float x = o[0] + sg * R * c / 5.1f; float hw = .055f + .012f * R; add(k, x - hw, x + hw, 1, P, pad); } } }
  }
  for (int i = 0; i < np; i++) { const float *o = pick + 4 * i; int k = 0; while (k <= K && S[k] < o[2] + .6f) k++; if (k > K) continue; if (o[0] == 1) { if (nsh < NL - 1) { shk[nsh] = k; shu[nsh++] = o[1]; } }
    if (o[3] < 0) { for (int q = 0; q <= K; q++) if (S[q] > o[2] - 1.0f && S[q] < o[2] + 1.8f) for (int j = 0; j < NU; j++) { float d = fabsf(UL + j * DU - o[1]); if (d < .43f) G[q][j] += .3f * o[3] * (d < .37f ? 1 : (.43f - d) / .06f); } continue; }        // to be left lying: keep clear all the way past it
    for (int j = 0; j < NU; j++) { float d = fabsf(UL + j * DU - o[1]); G[k][j] += o[3] * (d < .26f ? 1 : d < .36f ? 1 - (d - .26f) / .10f : 0); } }
  // layer L > 0: shield L-1 was taken and holds from its moment on
  static float V[2][NL][NU]; static signed char mv[KM][NL][NU]; static unsigned char up[KM][NL][NU]; int J = (int)((P->vtop > P->vmax ? P->vtop : P->vmax) * P->dt / DU + .5f); if (J > 47) J = 47; if (J < 1) J = 1;
  float mc[100]; for (int d = -J; d <= J; d++) { float x = d * DU / P->dt; float y = fabsf(x) < P->vmax ? fabsf(x) : P->vmax; mc[d + J] = (P->cmove * y + P->cacc * y * y) * P->dt + (fabsf(x) > P->vmax + .8f ? P->cfast : 0); }      /* faster than vmax: he can (91 big moves in the App show no limit), but it leaves no time to correct, so it is kept for what would hit him otherwise */
  int cur = 0; for (int L = 0; L <= nsh; L++) for (int j = 0; j < NU; j++) V[0][L][j] = P->cen * fabsf(UL + j * DU);
  for (int k = K; k >= 0; k--) { int nx = 1 - cur;
    for (int L = 0; L <= nsh; L++) { float B[NU]; int M[NU]; const float *W = V[cur][L];
      if (k == K) for (int j = 0; j < NU; j++) { B[j] = W[j]; M[j] = 0; }
      else { float pd[NU + 96]; for (int j = 0; j < NU + 96; j++) pd[j] = 1e18f; memcpy(pd + 48, W, sizeof(float) * NU); for (int j = 0; j < NU; j++) { B[j] = W[j] + mc[J]; M[j] = 0; }
        int Jk = (S[k + 1] - S[k]) / P->dt > P->fast ? J : (int)(P->vmax * P->dt / DU + .5f); if (Jk > J) Jk = J;      /* running there is time enough without it */
        for (int d = -Jk; d <= Jk; d++) { const float *q = pd + 48 + d; float m = mc[d + J]; for (int j = 0; j < NU; j++) { float c = q[j] + m; int y = c < B[j]; B[j] = y ? c : B[j]; M[j] = y ? d : M[j]; } } }
      float t = k * P->dt, safe = shield - .25f; if (L > 0) { float e = shk[L - 1] * P->dt + 3.75f; if (k >= shk[L - 1] + .05f / P->dt && e > safe) safe = e; }
      for (int j = 0; j < NU; j++) { float u = UL + j * DU, c = t < safe ? .06f * H[k][j] : H[k][j]; if (fabsf(u) > P->umax) c += 40 * (fabsf(u) - P->umax) / .04f; if (prev) c += .15f * fabsf(u - prev[k]) * (t < 1);
        V[nx][L][j] = B[j] + c * P->dt * 23 - G[k][j]; mv[k][L][j] = M[j]; up[k][L][j] = 0; } }
    // taking shield L-1 at its moment moves from layer 0 into layer L
    for (int L = 1; L <= nsh; L++) if ((int)shk[L - 1] == k) for (int j = 0; j < NU; j++) if (fabsf(UL + j * DU - shu[L - 1]) < .27f) { float a = V[nx][L][j]; if (a < V[nx][0][j]) { V[nx][0][j] = a; up[k][0][j] = L; } }
    cur = nx; }
  int j = (int)((u0 - UL) / DU + .5f); if (j < 0) j = 0; if (j > NU - 1) j = NU - 1; float total = V[cur][0][j]; int L = 0; *hit = 0;
  for (int k = 0; k <= K; k++) { path[k] = UL + j * DU; if (L == 0 && up[k][0][j]) L = up[k][0][j]; float safe = shield - .25f; if (L > 0 && k >= shk[L - 1] + .05f / P->dt) { float e = shk[L - 1] * P->dt + 3.75f; if (e > safe) safe = e; } if (k * P->dt >= safe && H[k][j] >= .6f * P->chit) *hit += 1; if (k < K) j += mv[k][L][j]; }
  return total;
}
void danger(float *out) { memcpy(out, H, sizeof H); }
