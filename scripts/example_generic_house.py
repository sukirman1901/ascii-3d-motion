"""Generic example (no brand preset): snowy cabin diorama that assembles part by part.
Variation: hero=building (cabin) | camera=crane | beat=appear/assemble | palette=snow.
Shows how to build multi-part heroes, stagger pop+flash entrances, damped landings, a light-up beat,
and a seamless loop (parts leave in reverse order before the seam). Own code; technique family @dwcminh.ascii.

  python example_generic_house.py --scale 0.5 --seconds 2 --out smoke.mp4
  python example_generic_house.py --preview 3,7 --outdir DIR ;  --check --outdir DIR (loop seam only)
"""
import sys, os, math, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ascii3d as A
from ascii3d import sm, sm5, unit, C, WHITE

ap = argparse.ArgumentParser()
ap.add_argument("--scale", type=float, default=1.0); ap.add_argument("--fps", type=int, default=30)
ap.add_argument("--seconds", type=float, default=None); ap.add_argument("--out", default="")
ap.add_argument("--preview", default=""); ap.add_argument("--outdir", default="."); ap.add_argument("--check", action="store_true")
ap.add_argument("--palette", default="snow"); ap.add_argument("--camera", default="crane")
a = ap.parse_args()

T = 10.0
WALL, ROOF, CHIM, DOOR, WIN, CAP = range(6)
eng = A.Engine(T=T, fps=a.fps, scale=a.scale, focal=2000.0, cy=900.0, palette=a.palette, seed=11,
               seams={(WALL, ROOF), (WALL, DOOR), (WALL, WIN), (ROOF, CHIM), (ROOF, CAP)})
rng = eng.rng
step = 0.0075 / a.scale if a.scale < 1 else 0.0075

WOODI = np.array([0.78, 0.46, 0.30]); ROOFI = np.array([0.55, 0.22, 0.24]); DOORI = np.array([0.45, 0.25, 0.16])
LAMP = np.array([1.0, 0.80, 0.40]); SNOWI = np.array([0.92, 0.96, 1.0])
# (part id, sdf, bbox lo, bbox hi, ink, appear time)
PARTS = [
    (WALL, lambda p: A.sd_rbox(p, np.array([0, 0.36, 0]), [0.55, 0.36, 0.42], 0.03), (-.65, -.05, -.5), (.65, .8, .5), WOODI, 0.6),
    (DOOR, lambda p: A.sd_rbox(p, np.array([0, 0.24, 0.43]), [0.11, 0.22, 0.025], 0.01), (-.2, 0, .38), (.2, .5, .48), DOORI, 1.3),
    (WIN, lambda p: np.minimum(A.sd_box(p, np.array([-0.32, 0.42, 0.43]), [0.09, 0.09, 0.02]),
                               A.sd_box(p, np.array([0.32, 0.42, 0.43]), [0.09, 0.09, 0.02])), (-.45, .3, .38), (.45, .55, .48), LAMP * 0.5, 1.55),
    (ROOF, lambda p: A.sd_prism_roof(p, np.array([0, 0.70, 0]), 0.68, 0.52, 0.42), (-.75, .65, -.6), (.75, 1.15, .6), ROOFI, 1.9),
    (CHIM, lambda p: A.sd_box(p, np.array([0.30, 1.02, -0.12]), [0.08, 0.16, 0.08]), (.18, .8, -.25), (.42, 1.22, 0), np.array([0.6, 0.35, 0.3]), 2.4),
    (CAP, lambda p: A.smax(A.sd_prism_roof(p, np.array([0, 0.74, 0]), 0.70, 0.54, 0.43), -A.sd_prism_roof(p, np.array([0, 0.70, 0]), 0.70, 0.56, 0.42), 0.01),
     (-.8, .65, -.65), (.8, 1.2, .65), SNOWI, 2.9),
]
GEO = []
for pid, f, lo, hi, ink, t0 in PARTS:
    P, N = A.skin(f, lo, hi, step, rng)
    GEO.append((pid, P, N, ink, t0, P.mean(0)))
print("points", sum(len(g[1]) for g in GEO), file=sys.stderr)
LIGHT_ON, OUT0 = 4.2, 8.3                     # windows light up; parts leave (reverse order) from OUT0
eng.init_stars(1200); eng.init_motes(260, (-2.2, 0.05, -1.8), (2.2, 2.6, 1.8), 0.15)

def part_xform(i, t0, t):
    age = t - t0
    if age < 0: return None
    out = 1 - float(sm5((t - OUT0 - 0.14 * (len(GEO) - 1 - i)) / 0.45))
    k = A.pop_scale(age, 0.22, 0.6, 0.18) * out
    if k < 0.02: return None
    drop = 0.7 * (1 - float(sm(age / 0.35))) + A.damped(age - 0.35, 0.035, 6.0, 20.0, True)   # fall in, damped bounce
    return k, drop, A.flash(age, 0.6)

CAMS = dict(crane=lambda t: A.cam_crane(t, T, (0, 0.5, 0), 4.4, el_lo=0.08, el_hi=0.62, az0=-0.55, az_amp=0.2, lift=0.15),
            orbit=lambda t: A.cam_orbit(t, T, (0, 0.5, 0), 4.4, az0=-0.5, turns=1, az_amp=0.0, el=0.28),
            dolly=lambda t: A.cam_dolly(t, T, (0, 0.5, 0), 5.6, 3.6, az=-0.5, el=0.22),
            log_zoom=lambda t: A.cam_log_zoom(t, T, (0, 0.5, 0), 7.0, 3.4, az0=-0.5, turns=1),
            walk=lambda t: A.cam_walk(t, T, (0, 0.45, 0), 3.2, height=0.5, steps=20))

def frame(t):
    eye, B = CAMS[a.camera](t)
    Ps, Ls, Rs, Ts, flares = [], [], [], [], []
    lamp = float(sm((t - LIGHT_ON) / 0.4))
    for i, (pid, P, N, ink, t0, c) in enumerate(GEO):
        x = part_xform(i, t0, t)
        if x is None: continue
        k, drop, fl = x
        p = c + (P - c) * k + [0, drop, 0]
        lum, s_, r_ = eng.shade(p, N, eye, 0.10, 0.85, 0.28, 18, 0.25)
        rgb = np.tile(ink, (len(p), 1)) * (1 - 0.3 * r_[:, None]) + np.array(eng.pal["rim"]) * 0.3 * r_[:, None]
        if pid == WIN:
            g = A.gleam(p[:, 0], -0.6 + 1.2 * float(sm((t - LIGHT_ON) / 0.8)), 0.15)         # light sweeps across
            lum = lum * 0.4 + lamp * (0.9 + 0.3 * g) ; rgb = LAMP * (0.4 + 0.6 * lamp) + (WHITE - LAMP) * (0.5 * g * lamp)[:, None]
        rgb = rgb + (WHITE - rgb) * fl * 0.85                                                   # spawn flash
        Ps.append(p); Ls.append(lum + 0.3 * fl); Rs.append(rgb); Ts.append(np.full(len(p), pid))
    if 0 <= t - LIGHT_ON < 0.6:
        kf = 1 - (t - LIGHT_ON) / 0.6
        for xw in (-0.32, 0.32): flares.append(((xw, 0.42, 0.47), int(3 + 6 * kf), kf ** 1.3, LAMP))
    char, col, dep = eng.canvas()
    hit = eng.floor(char, col, eye, B, radius=3.6, style="snow" if a.palette == "snow" else "grid", shadow=(0.7, 0.6, 0.0, 0.6))
    eng.stars(char, col, B, t, hit)
    if Ps:
        Pa, La, Ra, Ta = map(np.concatenate, (Ps, Ls, Rs, Ts))
        eng.reflection(char, col, eye, B, Pa, La, Ra, Ta, t, hit, k=0.06)
        eng.solids(char, col, dep, eye, B, Pa, La, Ra, Ta, t)
    eng.motes(char, col, dep, eye, B, t, drift=0.12, bob=0.10)
    for q, reach, k, cc in flares: eng.flare(char, col, eye, B, q, reach, k, cc)
    return char, col

def render_t(t, trail):
    char, col = frame(t % T)
    return eng.post(trail, eng.render_cells(char, col))

if __name__ == "__main__":
    os.makedirs(a.outdir, exist_ok=True)
    if a.preview:
        for tp in [float(x) for x in a.preview.split(",")]: print(eng.still(render_t, tp, os.path.join(a.outdir, f"house_{tp:05.2f}.png")))
    if a.check:
        lp = A.loop_check(eng, render_t); A.write_json(os.path.join(a.outdir, "house_checks.json"), dict(loop=lp)); print("LOOP", lp)
    if a.out: print(eng.write_video(render_t, a.out, seconds=a.seconds))
