"""Charmtoons preset example - 'The Boring Plan' (v3b): 3D piggy bank fed 13 coins ($23 x 52 weeks = $1,196).
Reproduces the Charmtoons v3b piggy-bank piece on top of ascii3d.py.
Variation: hero=piggy bank (object) | camera=orbit (sway + log push) | beat=fill/collect | palette=night.
Technique family credited to @dwcminh.ascii; own code.

  python example_charmtoons_piggy.py --out piggy.mp4                    # full 12 s, 1080x1920, 30 fps
  python example_charmtoons_piggy.py --scale 0.5 --seconds 2 --out s.mp4  # smoke test
  python example_charmtoons_piggy.py --preview 6.0,9.8 --outdir DIR       # stills
  python example_charmtoons_piggy.py --check --outdir DIR                 # layout (all frames) + loop seam -> checks.json
"""
import sys, os, math, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ascii3d as A
from ascii3d import sm, sm5, unit, RX, RY, RZ, C, WHITE

ap = argparse.ArgumentParser()
ap.add_argument("--scale", type=float, default=1.0); ap.add_argument("--fps", type=int, default=30)
ap.add_argument("--seconds", type=float, default=None); ap.add_argument("--out", default="")
ap.add_argument("--preview", default=""); ap.add_argument("--outdir", default=".")
ap.add_argument("--check", action="store_true"); ap.add_argument("--check-every", type=int, default=1)
a = ap.parse_args()

T = 12.0
BODY, SNOUT, EAR, LEG, NOST, SLOT, TAIL, EYE, COIN0 = 0, 1, 2, 3, 4, 5, 6, 7, 10
eng = A.Engine(T=T, fps=a.fps, scale=a.scale, focal=2090.0, cy=822.0, palette="night", seed=5,
               seams={(BODY, SNOUT), (BODY, EAR), (BODY, LEG), (SNOUT, NOST), (BODY, TAIL)})
rng = eng.rng
def per(k, t, ph=0.0): return A.per(k, t, T, ph)

# ---------------- brand inks (Charmtoons) ----------------
PINK = np.array([1.00, 0.48, 0.64]); PINK_DEEP = np.array([0.86, 0.30, 0.46]); BLUSH = np.array([1.0, 0.36, 0.48])
RIMC = np.array(eng.pal["rim"]); EYE_INK = np.array([0.20, 0.06, 0.12])
GOLD = np.array([1.00, 0.74, 0.22]); GOLD_DEEP = np.array([0.72, 0.38, 0.06])
MINT = np.array([0.45, 1.0, 0.72])

# ---------------- hero: SDF piggy ----------------
EAR_C = [np.array([s * 0.25, 1.00, 0.30]) for s in (-1, 1)]
EAR_R = [RZ(s * 0.42) @ RX(-0.35) for s in (-1, 1)]
LEGS = [(sx, sz) for sx in (-0.27, 0.27) for sz in (-0.34, 0.36)]
NOSTRIL_C = [np.array([s * 0.062, 0.60, 0.835]) for s in (-1, 1)]
SLOT_C, SLOT_H = np.array([0.0, 1.07, 0.0]), np.array([0.17, 0.11, 0.024])
def comps(p):
    body = A.smin(A.sd_ell(p, np.array([0, 0.58, -0.02]), np.array([0.53, 0.46, 0.66])), A.sd_sph(p, np.array([0, 0.66, 0.36]), 0.40), 0.18)
    snout = A.sd_capz(p, np.array([0, 0.60, 0.74]), 0.175, 0.085, 0.045)
    ears = np.minimum(*[A.sd_ell((p - c) @ R, np.zeros(3), np.array([0.12, 0.15, 0.04])) for c, R in zip(EAR_C, EAR_R)])
    legs = np.min([A.sd_capsule(p, np.array([x, 0.10, z]), np.array([x, 0.32, z]), 0.10) for x, z in LEGS], 0)
    nos = np.minimum(A.sd_sph(p, NOSTRIL_C[0], 0.034), A.sd_sph(p, NOSTRIL_C[1], 0.034))
    slot = A.sd_box(p, SLOT_C, SLOT_H)
    return body, snout, ears, legs, nos, slot
def pig_sdf(p):
    body, snout, ears, legs, nos, slot = comps(p)
    d = A.smin(body, snout, 0.07); d = A.smin(d, ears, 0.05); d = A.smin(d, legs, 0.07)
    return A.smax(A.smax(d, -nos, 0.012), -slot, 0.012)

step = 0.0068 / min(1.0, a.scale) if a.scale < 1 else 0.0068       # fewer points when the grid is coarser
PIG_P, PIG_N = A.skin(pig_sdf, (-0.7, -0.02, -0.75), (0.7, 1.25, 0.92), step, rng)
_b, _s, _e, _l, _n, _sl = comps(PIG_P)
PIG_PART = np.argmin(np.stack([_b, _s, _e, _l]), 0)
PIG_PART[np.abs(_n) < 0.012] = NOST; PIG_PART[np.abs(_sl) < 0.014] = SLOT
PIG_RGB = np.tile(PINK, (len(PIG_P), 1)) * (0.94 + 0.10 * rng.random(len(PIG_P)))[:, None]
PIG_RGB[PIG_PART == SNOUT] = PINK_DEEP * 1.08 + 0.06
PIG_RGB[PIG_PART == NOST] = PINK_DEEP * 0.45
PIG_RGB[PIG_PART == SLOT] = np.array([0.25, 0.08, 0.12])
PIG_RGB[(PIG_PART == EAR) & (PIG_N[:, 2] > 0.35)] = PINK_DEEP * 1.1
for s in (-1, 1):
    w = np.exp(-(np.linalg.norm(PIG_P - np.array([s * 0.29, 0.58, 0.55]), axis=1) / 0.075) ** 2)[:, None]
    PIG_RGB = PIG_RGB * (1 - w) + BLUSH * w
PIG_DIM = np.where(PIG_PART == SLOT, 0.35, np.where(PIG_PART == NOST, 0.5, 1.0))
print("pig points", len(PIG_P), file=sys.stderr)

EYES = [A.surface_frame(pig_sdf, np.array([s * 0.19, 0.80, 0.62])) for s in (-1, 1)]
_ex, _ey = np.meshgrid(np.linspace(-1, 1, 15), np.linspace(-1, 1, 19)); _m = _ex ** 2 + _ey ** 2 <= 1
EYE_UV = np.stack([_ex[_m], _ey[_m]], 1); EYE_RX, EYE_RY = 0.045, 0.058

_s = np.linspace(0, 1, 70); _th = _s * A.TAU * 1.6
TAIL_P, TAIL_N = A.tube(np.stack([0.055 * np.sin(_th), 0.66 + 0.06 * _s + 0.055 * (1 - np.cos(_th)) * 0.6,
                                  -0.69 - 0.16 * _s - 0.03 * np.cos(_th)], 1), 0.022)
TAIL_BASE = np.array([0, 0.66, -0.68])

# ---------------- coins + timeline ----------------
COIN_P, COIN_N, COIN_K = A.make_coin(0.155, 0.040, "$")
NC = 13
TI = 1.15 + np.arange(NC) * 0.56 + np.r_[0.12, 0.06, np.zeros(NC - 2)]       # stagger, slightly uneven start
FLY, SLIDE, FINALE = 0.62, 0.20, 8.55
START = [np.array([1.30 + 0.15 * rng.random(), 0.95 + 0.15 * rng.random(), 0.2 + 0.4 * rng.random()]) * [1 if k % 2 else -1, 1, 1] for k in range(NC)]
SPIN = rng.uniform(0.8, 1.3, NC) * A.TAU * np.where(rng.random(NC) < .5, 1, -1)
eng.init_stars(1500); eng.init_motes(160, (-1.8, 0.1, -1.6), (1.8, 2.4, 1.4), 0.3)
CONF_V = unit(rng.normal(size=(60, 3)) * [1, 0.4, 1] + [0, 1.5, 0]) * rng.uniform(1.0, 2.0, (60, 1))
CONF_C = np.where((rng.random(60) < 0.5)[:, None], GOLD, PINK)
RESET = 10.6                                                                   # quiet return to the start state

def savings(t): return float(np.sum(sm5((t - TI) / 0.25))) / NC * (1 - float(sm5((t - RESET) / 1.0)))
def pig_state(t):
    sq = wig = flop = wag = squint = hop = 0.0
    for ti in TI:                                                              # each coin: damped squash/wiggle/flop/wag
        ag = t - ti
        if 0 <= ag < 2.0:
            sq += A.damped(ag, 0.11, 5.5, 17); wig += A.damped(ag, 0.10, 4, 19, True)
            flop += A.damped(ag, 0.35, 5, 15, True); wag += A.damped(ag, 0.6, 3.5, 24, True)
            squint = max(squint, 1.0 - float(sm((ag - 0.25) / 0.2)))
    ag = t - FINALE                                                            # finale: anticipation dip, hop, settle
    if 0 <= ag < 3.0:
        hop = 0.10 * max(0.0, math.sin(min(ag, 0.55) / 0.55 * math.pi)) if ag < 0.55 else 0.0
        sq += (0.16 * math.exp(-(ag - 0.55) * 5) * math.cos((ag - 0.55) * 16) if ag >= 0.55 else -0.06 * math.sin(ag / 0.55 * math.pi))
        wig += A.damped(ag, 0.16, 2.2, 14, True); flop += A.damped(ag, 0.5, 2.5, 13, True); wag += A.damped(ag, 0.8, 2, 22, True)
        squint = max(squint, 1.0 - float(sm((ag - 1.6) / 0.3)))
    f = savings(t); reset = float(sm5((t - RESET) / 1.0))
    grow = 1.0 + 0.05 * f * (1 - reset); glow = f * (1 - reset)
    return A.squash_stretch(sq, 0.012 * per(4, t)) * grow, wig, hop, flop, wag, squint, grow, glow
BLINKS = (3.05, 6.95, 10.0)
def blink(t):
    v = 1.0
    for b in BLINKS: v = min(v, 0.08 + 0.92 * float(sm(abs(t - b) / 0.09)))
    return v
def coin_pose(i, t, slot_top, yaw):
    ag = t - TI[i]
    if ag < -FLY or ag > SLIDE + 0.02: return None
    if ag < 0:                                                                 # quadratic Bezier arc into the slot
        u = (ag + FLY) / FLY; P0, P2 = START[i], slot_top + [0, 0.18, 0]; P1 = (P0 + P2) / 2 + [0, 0.26, 0]
        pos = (1 - u) ** 2 * P0 + 2 * u * (1 - u) * P1 + u * u * P2
        R = RY(yaw + A.ease_spin(SPIN[i], u)) @ RX(math.pi / 2)
        return R, pos, float(sm((ag + FLY) / 0.12)), ag
    u = ag / SLIDE
    return RY(yaw) @ RX(math.pi / 2), slot_top + [0, 0.18 - 0.48 * u * u, 0], 1.0, ag

TARGET = np.array([0.0, 0.62, 0.05])
def camera(t): return A.cam_orbit(t, T, TARGET, 4.15, az0=-0.30, turns=0, az_amp=0.22, el=0.30, el_amp=0.04, push=0.07)

def frame(t):
    eye, B = camera(t)
    S, yaw, hop, flop, wag, squint, grow, glow = pig_state(t)
    Ry = RY(yaw)
    def pose(p): return (p * S) @ Ry.T + [0, hop, 0]
    def posen(n): return unit((n / S) @ Ry.T)
    P0 = PIG_P.copy()
    for k, s in enumerate((-1, 1)):
        m = (PIG_PART == EAR) & (np.sign(PIG_P[:, 0]) == s)
        P0[m] = EAR_C[k] + (PIG_P[m] - EAR_C[k]) @ RX(-flop).T
    p = pose(P0); n = posen(PIG_N)
    lum, s_, r_ = eng.shade(p, n, eye, 0.10, 0.85, 0.30, 16, 0.22)
    lum = lum * PIG_DIM + 0.14 * glow
    rgb = PIG_RGB * (1 - 0.35 * r_[:, None]) + RIMC * (0.35 * r_[:, None])
    rgb = rgb + (WHITE - rgb) * np.clip(s_ * 0.35 + 0.08 * glow, 0, 0.3)[:, None]
    Ps, Ls, Rs, Ts = [p], [lum], [rgb], [PIG_PART]
    Rt = RY(wag * 0.5) @ RZ(wag * 0.4)
    tp = pose(TAIL_BASE + (TAIL_P - TAIL_BASE) @ Rt.T); tn = posen(TAIL_N @ Rt.T)
    tl, _, _ = eng.shade(tp, tn, eye, 0.30, 0.6, 0.3, 16, 0.1)
    Ps.append(tp); Ls.append(tl + 0.14 * glow); Rs.append(np.tile(PINK, (len(tp), 1))); Ts.append(np.full(len(tp), TAIL))
    bl = blink(t); eye_screen = []
    for (ep, en, eu, er) in EYES:
        if squint < 0.5:
            q = pose(ep + en * 0.006 + EYE_UV[:, :1] * EYE_RX * er + EYE_UV[:, 1:] * EYE_RY * bl * eu)
            sparkle = (np.hypot(EYE_UV[:, 0] + 0.35, EYE_UV[:, 1] - 0.4) < 0.33) & (bl > 0.6)
            Ps.append(q); Ls.append(np.where(sparkle, 1.25, 0.18)); Rs.append(np.where(sparkle[:, None], WHITE, EYE_INK)); Ts.append(np.full(len(q), EYE))
        eye_screen.append(pose(ep[None] + en * 0.006)[0])
    slot_top = pose(np.array([[0, 1.07, 0.0]]))[0]
    flares, sparks, pops = [], [], []
    for i in range(NC):
        cp = coin_pose(i, t, slot_top, yaw)
        if cp is None: continue
        R, pos, pop, ag = cp
        q = (COIN_P * (0.3 + 0.7 * pop)) @ R.T + pos; qn = COIN_N @ R.T
        cl, cs, _ = eng.shade(q, qn, eye, 0.36, 0.55, 0.6, 30, 0.2); cl = cl * COIN_K
        crgb = GOLD_DEEP + (GOLD - GOLD_DEEP) * np.clip(cl, 0, 1)[:, None]
        hi = np.clip((COIN_K - 1.0) / 0.4, 0, 1)[:, None]
        crgb = crgb * (1 - hi * 0.6) + np.array([1.0, 0.93, 0.62]) * hi * 0.6
        crgb = crgb + (WHITE - crgb) * np.clip(cs * 0.4, 0, 0.25)[:, None]
        if ag < -FLY + 0.15: crgb = crgb + (WHITE - crgb) * (1 - (ag + FLY) / 0.15) ** 2 * 0.8       # spawn flash
        keep = q[:, 1] > slot_top[1] - 0.005 if ag >= 0 else np.ones(len(q), bool)
        Ps.append(q[keep]); Ls.append(cl[keep]); Rs.append(crgb[keep]); Ts.append(np.full(keep.sum(), COIN0 + i))
    for i in range(NC):
        ag = t - TI[i] - SLIDE * 0.6
        if 0 <= ag < 0.5:
            flares.append((slot_top + [0, 0.03, 0], int(2 + 8 * (1 - ag / 0.5)), (1 - ag / 0.5) ** 1.4, GOLD))
            for v in CONF_V[i * 4:(i * 4) + 4]: sparks.append((slot_top + v * 0.5 * ag + [0, -1.4 * ag * ag, 0], (1 - ag / 0.5) ** 2, GOLD))
            pops.append((slot_top, ag))
    ag = t - FINALE - 0.55
    if 0 <= ag < 1.3:
        for j, v in enumerate(CONF_V):
            sparks.append((pose(np.array([[0, 0.9, 0.1]]))[0] + v * ag * 0.9 + [0, -1.5 * ag * ag, 0], (1 - ag / 1.3) ** 1.5, CONF_C[j]))
        if ag < 0.7:
            for ang in (0.3, 2.0, 3.6, 5.1):
                flares.append((pose(np.array([[0.75 * math.cos(ang), 0.75 + 0.35 * math.sin(ang * 2), 0.75 * math.sin(ang)]]))[0],
                               int(4 + 9 * (1 - ag / .7)), (1 - ag / .7) ** 1.2, WHITE if ang < 2 else GOLD))
    Pa, La, Ra, Ta = map(np.concatenate, (Ps, Ls, Rs, Ts))
    char, col, dep = eng.canvas()
    hit = eng.floor(char, col, eye, B, radius=3.4, style="wood", shadow=(0.62, 0.85, 0.05, 0.75))
    eng.stars(char, col, B, t, hit)
    eng.reflection(char, col, eye, B, Pa, La, Ra, Ta, t, hit)
    so = eng.solids(char, col, dep, eye, B, Pa, La, Ra, Ta, t)
    ec = so["prt"] == EYE                                                      # eyes: solid dots with a white sparkle
    char[ec] = np.where(so["L"] > 1.0, C("o"), C("@"))[ec]
    col[ec] = (so["rgb"] * np.where(so["L"] > 1.0, 1.1, 0.9)[..., None])[ec]
    if squint >= 0.5:                                                          # happy squint arcs
        for ep in eye_screen:
            a_, b_, _ = eng.project(eye, B, ep[None]); cx, cy = int(a_[0]), int(b_[0])
            for dx_, dy_, chh in ((-3, 1, "/"), (-2, 0, "/"), (-1, -1, "-"), (0, -1, "-"), (1, -1, "-"), (2, 0, "\\"), (3, 1, "\\")):
                yy, xx = cy + dy_, cx + dx_
                if 0 <= yy < eng.ROWS and 0 <= xx < eng.COLS: char[yy, xx] = C(chh); col[yy, xx] = EYE_INK * 1.6
    eng.motes(char, col, dep, eye, B, t)
    for q, k, cc in sparks: eng.spark(char, col, eye, B, q, k, cc)
    for q, reach, k, cc in flares: eng.flare(char, col, eye, B, q, reach, k, cc)
    popups = []
    for st, ag in pops:
        a_, b_, _ = eng.project(eye, B, st[None]); popups.append((a_[0] * eng.CW / eng.s, b_[0] * eng.CH / eng.s, ag))
    hero = so["body"] & (so["prt"] >= 0) & (so["prt"] < COIN0)               # piggy only (coins are FX)
    return char, col, popups, eng.cell_bbox(hero)

# ---------------- overlay: counter (top) + hook (bottom) + readout ----------------
def overlay(t, popups):
    o = A.Overlay(eng); col = o.rgb
    gc = float(sm((t - 0.35) / 0.6)) * (1 - float(sm((t - 10.55) / 0.8)))
    f = savings(t) if t < 10.55 else 1.0
    val = int(round(1196 * f)); wk = int(round(52 * f))
    o.text((540, 233), f"WEEK {wk:02d} / 52    ·    $23 A WEEK", "Medium", 30, MINT, 0.85 * max(gc, 0.0), anchor="mm", name="counter")
    if gc > 0.004:
        o.mono_number("$" + f"{val:,}", 540, 337, "SemiBold", 100, 6, lambda i, ch: GOLD if ch == "$" else WHITE, gc, name="counter")
    gh = 1 - float(sm((t - 10.75) / 0.7))
    for txt, t0, y in (("$23 a week.", 8.95, 1376), ("Boring. It works.", 9.5, 1452)):
        o.type_on(txt, 540, y, "SemiBold", 66, t, t0, lambda i, ch, txt=txt: GOLD if (txt.startswith("Boring") and i >= 8) else WHITE, gh, name="hook")
    for x, y, ag in popups:
        k = (1 - float(sm((ag - 0.28) / 0.22))) * float(sm(ag / 0.08))
        o.text((x + 175, y + 20 - 60 * float(sm(ag / 0.5))), "+$92", "SemiBold", 40, GOLD, k, anchor="mm", name="popup")
    o.text((60, 1672), "THE BORING PLAN", "Medium", 24, WHITE, 0.45, name="readout")
    o.text((60, 1712), "@charmtoons", "Medium", 26, (0.67, 0.72, 0.84), 0.85, name="readout")
    n_in = int(np.sum(t >= TI + SLIDE)) if t < 10.55 else NC
    o.text((60, 1752), f"coins {n_in:>2}    saved ${val:,}    weeks {wk:>2}/52", "Regular", 24, (0.45, 0.5, 0.6), gc, name="readout")
    return o.array(), o.boxes

LAST = {}
def render_t(t, trail):
    t = t % T
    char, col, pops, hero_bb = frame(t)
    txt, boxes = overlay(t, pops)
    boxes = dict(boxes); boxes["hero"] = hero_bb; LAST["boxes"] = boxes
    return eng.post(trail, eng.render_cells(char, col), txt)

if __name__ == "__main__":
    os.makedirs(a.outdir, exist_ok=True)
    if a.preview:
        for tp in [float(x) for x in a.preview.split(",")]:
            print(eng.still(render_t, tp, os.path.join(a.outdir, f"prev_{tp:05.2f}.png")))
    if a.check:
        dt = 1 / eng.fps; samples = []; tr = None
        for k in range(6, 0, -1): tr, _ = render_t(T - k * dt, tr)
        for i in range(0, int(T * eng.fps), a.check_every):
            t = i * dt; render_t(t, None); samples.append((t, LAST["boxes"]))
        lay = A.layout_check(samples, order=("counter", "hero", "hook"), safe=(60, 220, 1020, 1480), min_gap=80)
        lp = A.loop_check(eng, render_t)
        A.write_json(os.path.join(a.outdir, "checks.json"), dict(scale=eng.s, layout=lay, loop=lp))
        print("LAYOUT", {k: lay[k] for k in ("ok", "frames", "min_gap", "group_center", "out_of_safe_count", "overlaps_count", "gap_violations_count")})
        print("LOOP", lp)
    if a.out:
        print(eng.write_video(render_t, a.out, seconds=a.seconds))
