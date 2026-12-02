"""ascii3d - a 3D shaded-ASCII motion engine (dwcminh-style look).

Technique family credited to @dwcminh.ascii (github.com/dwcminh/ascii-art). This is our own code: it
re-implements the general techniques (point clouds -> projection -> nearest point per cell -> lit
luminance -> glyph pools + stroke outlines -> per-cell colour -> trail + dual bloom). It contains no
scripts, models or artwork from that repo.

Pipeline per frame:
  hero geometry (SDF -> surface points + normals, built once)  ->  pose/deform at time t
  -> shade (key Lambert + fill + Blinn specular + rim)  -> project (pinhole)  -> z-buffer per cell
  -> glyph = luminance pool (sparse .:; .. dense $&8#@, slowly cycling) or silhouette stroke /|\\_-
  -> colour = material ink x light  -> floor + reflection, stars, motes, sparks, flares
  -> glyph atlas blit  -> trail (max with decayed previous)  -> + text overlay  -> tight+wide bloom + bg

All coordinates of the *design* are 1080x1920 px; `scale` < 1 renders the same piece smaller (smoke tests).
Usage: see example_charmtoons_piggy.py (brand preset) and example_generic_house.py (no preset).
"""
import math, subprocess, os, json
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

TAU = 2 * np.pi
MONO_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
PLEX = "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-%s.ttf"

# =====================================================================================  easing / timing
def sm(x):
    """smoothstep 3u^2-2u^3 (clamped). Zero slope at both ends -> use at every gate."""
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)
def sm5(x):
    """smootherstep 6u^5-15u^4+10u^3 (zero 1st and 2nd derivative at the ends)."""
    x = np.clip(x, 0, 1); return x * x * x * (x * (6 * x - 15) + 10)
def span(t, a, b): return sm((t - a) / (b - a))
def pulse(t, t0, rise, hold, fall):
    """in over `rise`, hold, out over `fall` (ADSR-like envelope)."""
    return sm((t - t0) / rise) * (1 - sm((t - t0 - rise - hold) / fall))
def flash(age, F=0.6):
    """white-hot flash for a newly appeared part: mix colour toward white by this amount."""
    return float(np.clip(1 - age / F, 0, 1)) ** 2 if age >= 0 else 0.0
def pop_scale(age, grow=0.2, F=0.6, over=0.3):
    """pop-swell: grows in `grow` s, overshoots by `over` while the flash cools."""
    return float(sm(age / grow)) * (1 + over * flash(age, F))
def stagger(i, t0, step):
    """start time of item i: stagger, don't chorus."""
    return t0 + i * step
def ease_spin(total, u, land=0.72, power=2.2):
    """eased angular velocity: remaining spin angle at progress u (0..1); spin stops at u=land, face-on."""
    return total * (1 - min(u / land, 1.0)) ** power
def ease_into_rate(t, rate, ramp=1.0):
    """position for 'ease into constant speed' (turntables): accelerates over `ramp` s then holds `rate`."""
    if t <= 0: return 0.0
    if t < ramp: return rate * 0.5 * t * t / ramp
    return rate * (t - 0.5 * ramp)
def log_lerp(a, b, u):
    """geometric interpolation (distance / lens): scale-free zoom."""
    return math.exp(math.log(a) + (math.log(b) - math.log(a)) * float(u))
def gleam(x, front, width):
    """Gaussian light band at `front` (sweep `front` over time)."""
    return np.exp(-((x - front) / width) ** 2)
def damped(a, amp, decay, omega, sin=False):
    """underdamped settle for an event of age a: amp*e^(-a*decay)*cos(a*omega) (0 before the event)."""
    if a < 0: return 0.0
    return amp * math.exp(-a * decay) * (math.sin(a * omega) if sin else math.cos(a * omega))
def squash_stretch(sq, breath=0.0, floor=0.6):
    """volume-preserving scale: squash sq>0 flattens y and widens x/z."""
    sy = 1.0 - sq + breath; sxz = 1.0 / math.sqrt(max(sy, floor))
    return np.array([sxz, sy, sxz])
def per(k, t, T, ph=0.0):
    """loop-locked oscillator: k must be a whole number of cycles per loop T."""
    return math.sin(TAU * k * t / T + ph)
def loop_cos(t, T, k=1):
    """0 at the loop seam, 1 at mid-loop; whole-number k keeps the loop seamless."""
    return (1 - math.cos(TAU * k * t / T)) / 2

# =====================================================================================  linear algebra
def unit(v):
    v = np.asarray(v, float); return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)
def rot_axis(a, ang):
    a = unit(a); x, y, z = a; c, s = math.cos(ang), math.sin(ang); C_ = 1 - c
    return np.array([[c + x*x*C_, x*y*C_ - z*s, x*z*C_ + y*s], [y*x*C_ + z*s, c + y*y*C_, y*z*C_ - x*s],
                     [z*x*C_ - y*s, z*y*C_ + x*s, c + z*z*C_]])
def RX(a): return rot_axis([1, 0, 0], a)
def RY(a): return rot_axis([0, 1, 0], a)
def RZ(a): return rot_axis([0, 0, 1], a)

# =====================================================================================  SDF primitives
def sd_sph(p, c, r): return np.linalg.norm(p - c, axis=-1) - r
def sd_ell(p, c, r):
    q = (p - c) / r; k0 = np.linalg.norm(q, axis=-1); k1 = np.linalg.norm(q / r, axis=-1)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-9)
def sd_box(p, c, hb):
    q = np.abs(p - c) - hb
    return np.linalg.norm(np.maximum(q, 0), axis=-1) + np.minimum(q.max(-1), 0)
def sd_rbox(p, c, hb, r): return sd_box(p, c, np.asarray(hb) - r) - r
def sd_capz(p, c, r, h, rr):
    """rounded cylinder along z (radius r, half-length h, edge radius rr)."""
    q = p - c; dxy = np.sqrt(q[..., 0] ** 2 + q[..., 1] ** 2) - (r - rr); dz = np.abs(q[..., 2]) - (h - rr)
    return np.minimum(np.maximum(dxy, dz), 0) + np.sqrt(np.maximum(dxy, 0) ** 2 + np.maximum(dz, 0) ** 2) - rr
def sd_capy(p, c, r, h, rr):
    """rounded cylinder along y."""
    q = p - c; dxz = np.sqrt(q[..., 0] ** 2 + q[..., 2] ** 2) - (r - rr); dy = np.abs(q[..., 1]) - (h - rr)
    return np.minimum(np.maximum(dxz, dy), 0) + np.sqrt(np.maximum(dxz, 0) ** 2 + np.maximum(dy, 0) ** 2) - rr
def sd_capsule(p, a, b, r):
    pa = p - a; ba = np.asarray(b, float) - a; h = np.clip((pa @ ba) / (ba @ ba), 0, 1)
    return np.linalg.norm(pa - h[..., None] * ba, axis=-1) - r
def sd_torus_y(p, c, R, r):
    q = p - c; return np.sqrt((np.sqrt(q[..., 0] ** 2 + q[..., 2] ** 2) - R) ** 2 + q[..., 1] ** 2) - r
def sd_prism_roof(p, c, half_w, half_d, h):
    """gable roof along z: triangle cross-section (base 2*half_w at c.y, apex at c.y+h)."""
    q = p - c; k = h / half_w
    slope = (np.abs(q[..., 0]) * k + q[..., 1] - h) / math.sqrt(1 + k * k)
    return np.maximum(np.maximum(slope, -q[..., 1]), np.abs(q[..., 2]) - half_d)
def smin(a, b, k): h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1); return b + (a - b) * h - k * h * (1 - h)
def smax(a, b, k): return -smin(-a, -b, k)
def grad(f, p, e=1e-3): return np.stack([f(p + dd) - f(p - dd) for dd in np.eye(3) * e], -1) / (2 * e)

def skin(f, lo, hi, step, rng):
    """SDF -> dense, evenly spread surface point cloud with normals (coarse grid, jitter, Newton-project, dedupe)."""
    big = 3 * step
    g = np.stack(np.meshgrid(*[np.arange(a, b, big) for a, b in zip(lo, hi)], indexing="ij"), -1).reshape(-1, 3)
    g = g[np.abs(f(g)) < 1.5 * big]
    fine = np.stack(np.meshgrid(*[np.arange(3) - 1.0] * 3, indexing="ij"), -1).reshape(-1, 3) * step
    p = (g[:, None] + fine[None]).reshape(-1, 3) + rng.uniform(-0.5, 0.5, (len(g) * 27, 3)) * step
    p = p[np.abs(f(p)) < 0.8 * step]
    for _ in range(5):
        gg = grad(f, p); p = p - (f(p) / np.maximum((gg * gg).sum(-1), 1e-9))[:, None] * gg
    p = p[np.abs(f(p)) < 1e-3]
    _, keep = np.unique(np.floor(p / step).astype(np.int64), axis=0, return_index=True)
    p = p[keep]; return p, unit(grad(f, p))

def surface_frame(f, c0):
    """project c0 onto the SDF surface; return point, normal, up-tangent, right-tangent (for decals like eyes)."""
    p = np.asarray(c0, float).copy()[None]
    for _ in range(8):
        gg = grad(f, p); p = p - (f(p) / (gg * gg).sum(-1))[:, None] * gg
    n = unit(grad(f, p))[0]; p = p[0]
    up = unit(np.array([0, 1.0, 0]) - n * n[1]); rt = np.cross(up, n)
    return p, n, up, rt

def disc_points(R, spacing):
    """sunflower (golden-angle) disc sampling -> even points without grid artefacts."""
    n = int(math.pi * R * R / spacing ** 2); i = np.arange(n) + 0.5
    r = R * np.sqrt(i / n); a = i * math.pi * (3 - math.sqrt(5)); return r * np.cos(a), r * np.sin(a)

def tube(path, radius, nring=16, up=(0, 1, 0.3)):
    """points+normals of a tube swept along a polyline (tails, handles, stems, ribbons)."""
    tg = unit(np.gradient(path, axis=0)); a = unit(np.cross(tg, up)); b = np.cross(tg, a)
    ang = np.linspace(0, TAU, nring, endpoint=False)
    N = (np.cos(ang)[None, :, None] * a[:, None] + np.sin(ang)[None, :, None] * b[:, None])
    P = (path[:, None] + radius * N).reshape(-1, 3)
    return P, N.reshape(-1, 3)

def glyph_mask(ch, size=96, font=PLEX % "Bold", px=70, blur=1.0):
    im = Image.new("L", (size, size), 0)
    ImageDraw.Draw(im).text((size / 2, size / 2 + 2), ch, font=ImageFont.truetype(font, px), fill=255, anchor="mm")
    return np.asarray(im.filter(ImageFilter.GaussianBlur(blur)), np.float32) / 255.

def make_coin(R=0.155, TH=0.040, emboss="$", face_spacing=0.0042, edge_spacing=0.0045):
    """medallion/coin lying in xz (normal +-y): faces with a raised embossed glyph + rim ring, reeded edge.
    Returns points, normals, per-point light gain K (emboss/rim catch more light)."""
    M = glyph_mask(emboss); S = M.shape[0] - 1
    P, N, K = [], [], []
    x, z = disc_points(R, face_spacing); rr = np.sqrt(x * x + z * z) / R
    u = np.clip(((x / R) * 0.60 + 0.5) * S, 0, S).astype(int); v = np.clip(((z / R) * 0.60 + 0.5) * S, 0, S).astype(int)
    ring = (rr > 0.84) & (rr < 0.93)
    for sgn in (1, -1):
        uu = u if sgn > 0 else S - u
        dl = M[v, uu] * (rr < 0.8)
        P.append(np.stack([x, np.full_like(x, sgn * TH / 2), z], 1))
        N.append(np.tile([0, sgn, 0], (len(x), 1)).astype(float))
        K.append(0.42 + 1.0 * dl + 0.6 * ring)
    na = int(TAU * R / edge_spacing); nh = 9
    a = np.repeat(np.linspace(0, TAU, na, endpoint=False), nh); y = np.tile(np.linspace(-TH / 2, TH / 2, nh), na)
    P.append(np.stack([R * np.cos(a), y, R * np.sin(a)], 1)); N.append(np.stack([np.cos(a), 0 * a, np.sin(a)], 1))
    K.append(0.7 + 0.25 * (np.sin(a * 80) > 0))
    return np.concatenate(P), np.concatenate(N), np.concatenate(K)

# =====================================================================================  palettes / moods
# bg / glow are 0-255 RGB; others 0-1 RGB. key = key-light direction (world). glow_yc in design px.
PALETTES = {
    "night": dict(bg=(7, 8, 17), glow=(46, 20, 26), star=(0.60, 0.74, 1.00), mote_a=(0.50, 0.90, 1.00), mote_b=(1.00, 0.74, 0.22),
                  rim=(0.72, 0.78, 1.00), floor=(0.80, 0.44, 0.22), key=(-0.50, 0.80, 0.65), fill=(0.9, 0.15, -0.2)),
    "dusk":  dict(bg=(16, 8, 20), glow=(78, 34, 22), star=(1.00, 0.72, 0.56), mote_a=(1.00, 0.62, 0.42), mote_b=(0.80, 0.55, 1.00),
                  rim=(1.00, 0.62, 0.50), floor=(0.78, 0.40, 0.30), key=(0.70, 0.45, 0.55), fill=(-0.8, 0.2, -0.3)),
    "snow":  dict(bg=(8, 12, 22), glow=(28, 40, 64), star=(0.86, 0.93, 1.00), mote_a=(0.95, 0.97, 1.00), mote_b=(0.70, 0.85, 1.00),
                  rim=(0.80, 0.90, 1.00), floor=(0.78, 0.86, 1.00), key=(-0.40, 0.85, 0.50), fill=(0.8, 0.1, -0.3)),
    "neon":  dict(bg=(5, 3, 14), glow=(44, 10, 64), star=(0.90, 0.45, 1.00), mote_a=(0.30, 1.00, 0.95), mote_b=(1.00, 0.30, 0.80),
                  rim=(0.30, 1.00, 0.95), floor=(0.35, 0.85, 1.00), key=(0.55, 0.70, 0.60), fill=(-0.9, 0.1, -0.2)),
    "warm":  dict(bg=(14, 9, 6), glow=(66, 34, 12), star=(1.00, 0.86, 0.60), mote_a=(1.00, 0.80, 0.40), mote_b=(1.00, 0.55, 0.25),
                  rim=(1.00, 0.80, 0.60), floor=(0.90, 0.55, 0.25), key=(-0.45, 0.80, 0.70), fill=(0.9, 0.2, -0.2)),
}
WHITE = np.array([1.0, 0.97, 0.93])

# =====================================================================================  glyphs
POOLS = [".,:;'", "i!l|+=r", "cvzxnuo<>", "aeskwpqdb", "$&%8#0", "@$B&#"]   # luminance: sparse -> dense
C = ord
def stroke_char(gx, gy):
    """silhouette stroke glyph from the outward edge direction."""
    ax, ay = np.abs(gx), np.abs(gy)
    c = np.where(ax > 2.2 * ay, C("|"), np.where(ay > 2.2 * ax, np.where(gy < 0, C("_"), C("-")),
                 np.where(gx * gy > 0, C("\\"), C("/"))))
    return np.where(ax + ay == 0, C("+"), c)

# =====================================================================================  cameras (all loop-locked)
def look_at(eye, target, up=(0, 1.0, 0)):
    eye = np.asarray(eye, float); fwd = unit(np.asarray(target, float) - eye)
    right = unit(np.cross(fwd, up)); up2 = np.cross(right, fwd)
    return eye, np.stack([right, up2, fwd])
def _sph(target, dist, az, el):
    return np.asarray(target, float) + dist * np.array([math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)])
def cam_orbit(t, T, target, dist, az0=0.0, turns=0, az_amp=0.22, el=0.30, el_amp=0.04, push=0.07):
    """orbit / sway: `turns` whole revolutions per loop (0 = gentle sway of az_amp) + small log push-in mid-loop."""
    az = az0 + TAU * turns * t / T + az_amp * per(1, t, T)
    d = math.exp(math.log(dist) - push * loop_cos(t, T))
    e = el + el_amp * per(1, t, T, 1.3)
    return look_at(_sph(target, d, az, e), target)
def cam_dolly(t, T, target, d_far, d_near, az=-0.3, el=0.25, sway=0.06):
    """dolly push: far at the seam, eased (smootherstep, log space) to near at mid-loop, then back."""
    d = log_lerp(d_far, d_near, sm5(loop_cos(t, T)))
    return look_at(_sph(target, d, az + sway * per(1, t, T), el), target)
def cam_crane(t, T, target, dist, el_lo=0.05, el_hi=0.75, az0=-0.35, az_amp=0.18, lift=0.25):
    """crane: elevation rises (eased) and returns; target lifts a little so framing stays balanced."""
    u = sm5(loop_cos(t, T)); tg = np.asarray(target, float) + [0, lift * u, 0]
    return look_at(_sph(tg, dist, az0 + az_amp * per(1, t, T), el_lo + (el_hi - el_lo) * u), tg)
def cam_log_zoom(t, T, target, d_wide, d_close, az0=0.0, turns=1, el=0.28):
    """scale-free log zoom from wide to close (and back) while turning `turns` whole revolutions."""
    d = log_lerp(d_wide, d_close, sm5(loop_cos(t, T)))
    return look_at(_sph(target, d, az0 + TAU * turns * t / T, el), target)
def cam_walk(t, T, target, radius, height=0.45, steps=16, bob=0.012, laps=1):
    """first-person walk on a closed path around the subject; whole `steps` and `laps` per loop; head bob."""
    a = TAU * laps * t / T
    eye = np.asarray(target, float) + [radius * math.sin(a), height + bob * abs(math.sin(math.pi * steps * t / T)), radius * math.cos(a)]
    look = np.asarray(target, float) + [0.15 * math.sin(a + 0.6), 0, 0.15 * math.cos(a + 0.6)]
    return look_at(eye, look)
CAMERAS = dict(orbit=cam_orbit, dolly=cam_dolly, crane=cam_crane, log_zoom=cam_log_zoom, walk=cam_walk)

# =====================================================================================  engine
class Engine:
    def __init__(self, T=12.0, fps=30, W=1080, H=1920, cw=9, ch=13, scale=1.0, focal=2090.0, cy=822.0,
                 trail=0.45, palette="night", seed=5, glyph_rate=3.0, glow_yc=860.0, glow_r=(520.0, 640.0),
                 font=MONO_FONT, seams=()):
        s = self.s = float(scale)
        self.T, self.fps, self.trail, self.glyph_rate = float(T), int(fps), float(trail), float(glyph_rate)
        if abs(self.glyph_rate * self.T - round(self.glyph_rate * self.T)) > 1e-6:
            print("[ascii3d] warning: glyph_rate*T is not whole -> glyph cycling will jump at the loop seam")
        self.DW, self.DH = W, H
        self.W, self.H = int(round(W * s)), int(round(H * s))
        self.CW, self.CH = max(3, int(round(cw * s))), max(4, int(round(ch * s)))
        self.COLS, self.ROWS = self.W // self.CW, math.ceil(self.H / self.CH)
        self.FOCAL, self.CY = focal * s, cy * s
        self.pal = dict(PALETTES[palette]) if isinstance(palette, str) else dict(palette)
        self.KEY, self.FILL = unit(self.pal["key"]), unit(self.pal["fill"])
        self.rng = np.random.default_rng(seed)
        # glyph atlas (ASCII 32..126, one cell each)
        f = ImageFont.truetype(font, max(5, int(round(13 * s * cw / 9))))
        self.ATLAS = np.zeros((128, self.CH, self.CW), np.float32)
        base = int(round(self.CH * 10 / 13))
        for code in range(32, 127):
            im = Image.new("L", (self.CW, self.CH), 0); d = ImageDraw.Draw(im)
            d.text(((self.CW - d.textlength(chr(code), font=f)) / 2, base), chr(code), font=f, fill=255, anchor="ls")
            self.ATLAS[code] = np.asarray(im, np.float32) / 255.
        self.POOL = np.array([[C(p[k % len(p)]) for k in range(12)] for p in POOLS])
        self.HASH = self.rng.integers(0, 9973, (self.ROWS, self.COLS))
        self.rr, self.cc = np.mgrid[0:self.ROWS, 0:self.COLS]
        self.set_seams(seams)
        yy, xx = np.mgrid[0:self.H, 0:self.W]
        bg = (np.array(self.pal["bg"]) / 255.)[None, None] * (1 - 0.45 * ((yy / self.H - 0.45) ** 2 * 2 + ((xx - self.W / 2) / self.W) ** 2))[..., None]
        bg = bg + (np.array(self.pal["glow"]) / 255.)[None, None] * np.exp(-(((xx - self.W / 2) / (glow_r[0] * s)) ** 2 + ((yy - glow_yc * s) / (glow_r[1] * s)) ** 2))[..., None]
        self.BG = bg.astype(np.float32)
        self.stars_ready = self.motes_ready = False

    # ------------------------------------------------------------- setup of ambient layers (consume self.rng)
    def init_stars(self, n=1500):
        r = self.rng
        self.STAR_DIR = unit(r.normal(size=(n, 3)) * [1, 0.7, 1]); self.STAR_DIR[:, 1] = np.abs(self.STAR_DIR[:, 1]) * 0.9 + 0.03
        self.STAR_S = r.random(n); self.STAR_PH = r.random(n) * TAU; self.STAR_K = r.integers(1, 4, n)   # whole twinkle cycles/loop
        self.stars_ready = True
    def init_motes(self, n=160, lo=(-1.8, 0.1, -1.6), hi=(1.8, 2.4, 1.4), frac_b=0.3):
        r = self.rng
        self.MOTE0 = r.uniform(lo, hi, (n, 3)); self.MOTE_PH = r.random((n, 3)) * TAU; self.MOTE_B = r.random(n) < frac_b
        self.motes_ready = True
    def set_seams(self, pairs):
        """part-id pairs whose shared border is drawn as an inner stroke (e.g. body|snout)."""
        self.seam_ok = np.zeros((64, 64), bool)
        for a_, b_ in pairs: self.seam_ok[a_, b_] = True

    # ------------------------------------------------------------- geometry helpers
    def canvas(self):
        return np.zeros((self.ROWS, self.COLS), int), np.zeros((self.ROWS, self.COLS, 3)), np.full((self.ROWS, self.COLS), np.inf)
    def project(self, eye, B, p):
        c = (p - eye) @ B.T; z = c[..., 2]; zz = np.maximum(z, 0.05)
        return (self.W / 2 + c[..., 0] / zz * self.FOCAL) / self.CW, (self.CY - c[..., 1] / zz * self.FOCAL) / self.CH, z
    def shade(self, p, n, eye, base, diff, spec, power=24, rim=0.25, fill=0.16):
        """key Lambert + fill + Blinn specular + rim -> (luminance, specular term, rim term). Two-sided normals."""
        v = unit(eye - p); nv = (n * v).sum(-1)
        n = n * np.where(nv < 0, -1.0, 1.0)[:, None]; nv = np.abs(nv)
        s = np.clip((n * unit(self.KEY[None] + v)).sum(-1), 0, 1) ** power
        r = (1 - nv) ** 2
        return base + diff * np.clip(n @ self.KEY, 0, 1) + fill * np.clip(n @ self.FILL, 0, 1) + spec * s + rim * r, s, r

    # ------------------------------------------------------------- splat: nearest point per cell + outlines
    def bodies(self, sx, sy, z, lum, rgb, part, outline=True):
        R_, C_ = self.ROWS, self.COLS
        ok = np.flatnonzero((sx >= 0) & (sx < C_) & (sy >= 0) & (sy < R_) & (z > 0.1))
        o = ok[np.argsort(-z[ok])]                                  # far -> near, last write (nearest) wins
        gi = np.full((R_, C_), -1); gi[sy[o].astype(int), sx[o].astype(int)] = o
        body = gi >= 0; g = np.maximum(gi, 0)
        prt = np.where(body, part[g], -1); dep = np.where(body, z[g], np.inf)
        L = np.where(body, lum[g], 0.0); col = np.where(body[..., None], rgb[g], 0.0)
        edge = np.zeros_like(body); gx = np.zeros((R_, C_)); gy = np.zeros((R_, C_))
        if outline:
            pp = np.pad(prt, 1, constant_values=-1); pd = np.pad(dep, 1, constant_values=np.inf)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == dy == 0: continue
                    nb = pp[1 + dy:R_ + 1 + dy, 1 + dx:C_ + 1 + dx]; nz = pd[1 + dy:R_ + 1 + dy, 1 + dx:C_ + 1 + dx]
                    seam = body & (nb >= 0) & self.seam_ok[np.clip(np.minimum(prt, nb), 0, 63), np.clip(np.maximum(prt, nb), 0, 63)] & (prt > nb)
                    out = body & ((nb < 0) | ((nb != prt) & (nz > dep + 0.05)) | seam)
                    gx += dx * out; gy += dy * out
                    if dx == 0 or dy == 0: edge |= out
        return body, L, col, dep, edge, gx, gy, prt
    def fill_chars(self, L, t, body):
        """luminance -> pool level; hashed per cell; cycles glyph_rate steps/s (whole number per loop)."""
        lev = np.clip(((L - 0.12) * 5.0).astype(int), 0, len(POOLS) - 1)
        return np.where(body, self.POOL[lev, (self.HASH + (t * self.glyph_rate + self.HASH % 13).astype(int)) % 12], 0)
    def solids(self, char, col, dep, eye, B, P, L, RGB, parts, t):
        """main lit pass. Writes strokes on silhouettes and luminance glyphs inside. Returns dict for post-edits."""
        sx, sy, z = self.project(eye, B, P)
        body, Lc, rgb, dz, edge, gx, gy, prt = self.bodies(sx, sy, z, L, RGB, parts)
        fc = self.fill_chars(Lc, t, body)
        ch2 = np.where(edge, stroke_char(gx, gy), fc)
        bright = np.where(edge, np.clip(np.maximum(0.72, Lc), 0, 1.0), np.clip(0.36 + 0.62 * Lc, 0.36, 1.0))
        char[body] = ch2[body]; col[body] = (rgb * bright[..., None])[body]; dep[body] = dz[body]
        return dict(body=body, L=Lc, rgb=rgb, prt=prt, edge=edge, dep=dz)

    # ------------------------------------------------------------- environment layers
    def floor(self, char, col, eye, B, radius=3.4, style="wood", ink=None, shadow=(0.62, 0.85, 0.05, 0.75), t=0.0):
        """ground plane y=0 seen through every cell: returns `hit` (cells looking down). style: wood|grid|snow|none."""
        ink = np.array(self.pal["floor"] if ink is None else ink)
        px = (self.cc + 0.5) * self.CW; py = (self.rr + 0.5) * self.CH
        dirs = unit(((px - self.W / 2) / self.FOCAL)[..., None] * B[0] + (-(py - self.CY) / self.FOCAL)[..., None] * B[1] + B[2])
        hit = dirs[..., 1] < -1e-4
        if style == "none": return hit
        ht = -eye[1] / np.where(hit, dirs[..., 1], -1e-4)
        hx = eye[0] + dirs[..., 0] * ht; hz = eye[2] + dirs[..., 2] * ht; d0 = np.sqrt(hx ** 2 + hz ** 2)
        area = hit & (d0 < radius)
        if style == "wood":
            grain = 0.5 + 0.5 * np.sin(hz * 30 + 2.0 * np.sin(hx * 2.7) + np.sin(hz * 4.3))
            tch = np.where(grain > 0.66, C("="), np.where(grain > 0.33, C("-"), C("_")))
        elif style == "grid":
            gxl = np.abs((hx * 4) - np.round(hx * 4)); gzl = np.abs((hz * 4) - np.round(hz * 4))
            grain = np.clip(1 - np.minimum(gxl, gzl) * 6, 0, 1)
            tch = np.where(gxl < gzl, C("|"), C("-")); area &= grain > 0.2
        else:  # snow: soft drifts, sparse glints
            grain = 0.5 + 0.5 * np.sin(hx * 5.1 + 1.7 * np.sin(hz * 3.3)) * np.sin(hz * 4.4 + hx)
            tch = np.where(grain > 0.8, C("*"), np.where(grain > 0.45, C("~"), C(".")))
        tl = np.where(area, (0.06 + 0.05 * grain) * np.exp(-(d0 / 2.0) ** 2) + 0.24 * np.exp(-(d0 / 0.9) ** 2), 0)
        if shadow:
            rx, rz, cz, k = shadow
            tl = tl * (1 - k * np.exp(-((hx / rx) ** 2 + ((hz - cz) / rz) ** 2) * 2.2) * area)
        m = area & (tl > 0.04); char[m] = tch[m]; col[m] = (ink * tl[..., None] * 1.5)[m]
        return hit
    def stars(self, char, col, B, t, hit, parallax=0.45):
        if not self.stars_ready: self.init_stars()
        sc = self.STAR_DIR @ B.T; ok = sc[:, 2] > 0.05
        sx_ = (self.W / 2 + sc[ok, 0] / sc[ok, 2] * self.FOCAL * parallax) / self.CW
        sy_ = (self.CY - sc[ok, 1] / sc[ok, 2] * self.FOCAL * parallax) / self.CH
        tw = 0.5 + 0.5 * np.sin(TAU * self.STAR_K[ok] * t / self.T + self.STAR_PH[ok]); sz = self.STAR_S[ok] ** 3 * tw
        ix, iy = sx_.astype(int), sy_.astype(int); inb = (ix >= 0) & (ix < self.COLS) & (iy >= 0) & (iy < self.ROWS)
        ix, iy, sz = ix[inb], iy[inb], sz[inb]; free = (char[iy, ix] == 0) & (~hit[iy, ix])
        char[iy[free], ix[free]] = np.array([C("."), C("."), C("+"), C("*")])[np.clip((sz[free] * 4.2).astype(int), 0, 3)]
        col[iy[free], ix[free]] = np.array(self.pal["star"])[None] * (0.10 + 0.5 * sz[free])[:, None]
    def reflection(self, char, col, eye, B, P, L, RGB, parts, t, hit, k=0.075, wobble=0.4, every=2):
        """mirrored (y -> -y), dimmed, wavering copy of the scene on the floor."""
        mm = slice(None, None, every)
        rsx, rsy, rz = self.project(eye, B, P[mm] * [1, -1, 1])
        rsx = rsx + wobble * np.sin(0.8 * rsy + TAU * 3 * t / self.T)
        rbody, rL, rcol, _, _, _, _, _ = self.bodies(rsx, rsy, rz, L[mm], RGB[mm], parts[mm], outline=False)
        rm = rbody & hit; rc = self.fill_chars(rL * 0.7, t, rbody)
        char[rm] = rc[rm]; col[rm] = (rcol * k)[rm]
    def motes(self, char, col, dep, eye, B, t, drift=0.09, bob=0.06):
        """loop-locked floating dust/snow/pollen, depth-tested against solids."""
        if not self.motes_ready: self.init_motes()
        n = len(self.MOTE0); T = self.T
        mo = self.MOTE0 + drift * np.sin(TAU * t / T + self.MOTE_PH) + np.c_[np.zeros(n), bob * np.sin(TAU * 2 * t / T + self.MOTE_PH[:, 1]), np.zeros(n)]
        a_, b_, z_ = self.project(eye, B, mo); ii, jj = a_.astype(int), b_.astype(int)
        o2 = (ii >= 0) & (ii < self.COLS) & (jj >= 0) & (jj < self.ROWS)
        ii, jj, z_, gm = ii[o2], jj[o2], z_[o2], self.MOTE_B[o2]
        tw = 0.5 + 0.5 * np.sin(TAU * 2 * t / T + self.MOTE_PH[o2, 0] * 3); vis = z_ < dep[jj, ii]
        char[jj[vis], ii[vis]] = np.where(tw[vis] > 0.8, C("+"), C("."))
        col[jj[vis], ii[vis]] = np.where(gm[vis][:, None], np.array(self.pal["mote_b"]), np.array(self.pal["mote_a"])) * (0.14 + 0.36 * tw[vis])[:, None]
    def spark(self, char, col, eye, B, q, k, rgb):
        """one spark: * hot, + warm, . cooling."""
        a_, b_, _ = self.project(eye, B, np.asarray(q)[None]); i_, j_ = int(a_[0]), int(b_[0])
        if 0 <= i_ < self.COLS and 0 <= j_ < self.ROWS:
            char[j_, i_] = C("*" if k > 0.5 else ("+" if k > 0.2 else "."))
            col[j_, i_] = (np.asarray(rgb) + (WHITE - rgb) * k * 0.6) * (0.4 + 0.9 * k)
    def flare(self, char, col, eye, B, q, reach, k, rgb):
        """four-point star flare (diagonals at half reach) centred on world point q."""
        a_, b_, _ = self.project(eye, B, np.asarray(q)[None]); cy, cx = int(b_[0]), int(a_[0])
        rgb = np.asarray(rgb)
        for d in range(1, reach + 1):
            fade = (1 - d / (reach + 1)) * k
            arms = [(0, 1, "-"), (0, -1, "-"), (1, 0, "|"), (-1, 0, "|")]
            if d <= reach // 2: arms += [(1, 1, "\\"), (-1, -1, "\\"), (1, -1, "/"), (-1, 1, "/")]
            for dy, dx, ch in arms:
                yy, xx = cy + dy * d, cx + dx * d * (2 if dy == 0 else 1)
                kk = fade * (0.7 if dx and dy else 1.0)
                if 0 <= yy < self.ROWS and 0 <= xx < self.COLS and col[yy, xx].max() < kk:
                    char[yy, xx] = C(ch); col[yy, xx] = rgb * kk
        if 0 <= cy < self.ROWS and 0 <= cx < self.COLS: char[cy, cx] = C("*"); col[cy, cx] = WHITE * 1.2 * k

    # ------------------------------------------------------------- compositing
    def render_cells(self, char, col):
        A = self.ATLAS[np.clip(char, 0, 127)]
        rgb = A[..., None] * np.clip(col, 0, 1.6)[:, :, None, None, :].astype(np.float32)
        return rgb.transpose(0, 2, 1, 3, 4).reshape(self.ROWS * self.CH, self.COLS * self.CW, 3)[:self.H, :self.W]
    def post(self, trail, img, txt=None):
        """persistence trail (max with decayed previous) + text + tight & wide bloom + background."""
        trail = img if trail is None else np.maximum(trail * self.trail, img)
        u = np.clip(trail + (0 if txt is None else txt), 0, 1.5).astype(np.float32)
        W, H = self.W, self.H
        b1 = cv2.GaussianBlur(cv2.resize(u, (W // 4, H // 4), interpolation=cv2.INTER_AREA), (0, 0), 2.2)
        b2 = cv2.GaussianBlur(cv2.resize(b1, (W // 8, H // 8), interpolation=cv2.INTER_AREA), (0, 0), 3.0)
        return trail, np.clip(u + 0.6 * cv2.resize(b1, (W, H)) + 0.4 * cv2.resize(b2, (W, H)) + self.BG, 0, 1)
    def cell_bbox(self, mask):
        """design-px bbox (x0,y0,x1,y1) of True cells, or None."""
        if not mask.any(): return None
        r = np.flatnonzero(mask.any(1)); c = np.flatnonzero(mask.any(0))
        s = self.s
        return (c[0] * self.CW / s, r[0] * self.CH / s, (c[-1] + 1) * self.CW / s, (r[-1] + 1) * self.CH / s)

    # ------------------------------------------------------------- output
    def write_video(self, render_t, out, seconds=None, preroll=6, crf=16, progress=30):
        """render_t(t, trail) -> (trail, rgb float HxWx3). Pre-roll from the end so the trail at t=0 matches the seam."""
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        dt = 1 / self.fps
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{self.W}x{self.H}",
                               "-r", str(self.fps), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
                               "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        tr = None
        for k in range(preroll, 0, -1): tr, _ = render_t(self.T - k * dt, tr)
        n = int(round((self.T if seconds is None else seconds) * self.fps))
        for i in range(n):
            tr, o = render_t(i * dt, tr)
            ff.stdin.write((o * 255 + 0.5).astype(np.uint8).tobytes())
            if progress and i % progress == 0: print(i, "/", n, flush=True)
        ff.stdin.close(); ff.wait()
        if ff.returncode: raise RuntimeError("ffmpeg failed")
        return out
    def still(self, render_t, t, path, warm=4):
        """single frame with a short warm-up so trails look like the video."""
        dt = 1 / self.fps; tr = None
        for k in range(warm, -1, -1): tr, o = render_t(t - k * dt, tr)
        cv2.imwrite(path, (o[..., ::-1] * 255).astype(np.uint8)); return path

# =====================================================================================  text overlay
class Overlay:
    """Draws clean HUD/hook text in design px and records each element's bbox (design px) for layout checks."""
    _fonts = {}
    def __init__(self, eng, family=PLEX):
        self.e = eng; self.s = eng.s; self.family = family
        self.im = Image.new("RGB", (eng.W, eng.H), 0); self.d = ImageDraw.Draw(self.im); self.boxes = {}
    def font(self, weight, px):
        key = (self.family, weight, int(round(px * self.s)))
        if key not in self._fonts: self._fonts[key] = ImageFont.truetype(self.family % weight, max(4, key[2]))
        return self._fonts[key]
    @staticmethod
    def rgb(c, k): return tuple(int(255 * min(1, max(0.0, ch * k))) for ch in c)
    def _add(self, name, bb):
        if name is None or bb is None: return
        bb = tuple(v / self.s for v in bb)
        o = self.boxes.get(name)
        self.boxes[name] = bb if o is None else (min(o[0], bb[0]), min(o[1], bb[1]), max(o[2], bb[2]), max(o[3], bb[3]))
    def text(self, xy, s, weight, px, color, k=1.0, anchor="la", name=None, vis=0.02):
        f = self.font(weight, px); x, y = xy[0] * self.s, xy[1] * self.s
        self.d.text((x, y), s, font=f, fill=self.rgb(color, k), anchor=anchor)
        if k > vis: self._add(name, self.d.textbbox((x, y), s, font=f, anchor=anchor))
    def mono_number(self, s, cx, baseline, weight, px, slots, color_fn, k=1.0, name=None):
        """right-aligned in fixed monospaced slots so the number grows without jitter."""
        f = self.font(weight, px); adv = f.getlength("0"); x0 = cx * self.s - adv * slots / 2 + adv * (slots - len(s))
        for i, ch in enumerate(s):
            xy = (x0 + i * adv, baseline * self.s)
            self.d.text(xy, ch, font=f, fill=self.rgb(color_fn(i, ch), k), anchor="ls")
            if k > 0.02: self._add(name, self.d.textbbox(xy, ch, font=f, anchor="ls"))
    def type_on(self, s, cx, baseline, weight, px, t, t0, color_fn, k=1.0, step=0.035, dur=0.28, rise=14, name=None):
        """per-letter typewriter: each letter eases in (smoothstep), rises `rise` px and cools from white."""
        f = self.font(weight, px); adv = f.getlength("0"); x0 = cx * self.s - adv * len(s) / 2
        for i, ch in enumerate(s):
            pr = float(sm((t - t0 - step * i) / dur))
            if pr <= 0 or k <= 0: continue
            cc = np.asarray(color_fn(i, ch)); fl = (1 - pr) ** 2
            xy = (x0 + i * adv, (baseline + rise * (1 - pr)) * self.s)
            self.d.text(xy, ch, font=f, fill=tuple(int(255 * min(1, (cc[j] + (1 - cc[j]) * fl) * pr * k)) for j in range(3)), anchor="ls")
            if pr * k > 0.02 and ch != " ": self._add(name, self.d.textbbox(xy, ch, font=f, anchor="ls"))
    def array(self): return np.asarray(self.im, np.float32) / 255.

# =====================================================================================  checks
def _overlap(a, b): return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
def layout_check(samples, order=("counter", "hero", "hook"), safe=(60, 220, 1020, 1480), min_gap=80, also=()):
    """samples: list of (t, {name: bbox}) in design px. Checks every frame:
       - every box in `order` (+ `also`) inside the safe zone,
       - no two boxes overlap,
       - vertical gap between consecutive visible members of `order` >= min_gap,
       - reports the group's vertical centre vs the safe-zone centre."""
    rep = dict(frames=len(samples), out_of_safe=[], overlaps=[], gap_violations=[], min_gap={}, group_center=None, ok=True)
    centers = []
    for t, bx in samples:
        names = [n for n in list(order) + list(also) if bx.get(n)]
        for n in names:
            b = bx[n]
            if b[0] < safe[0] or b[1] < safe[1] or b[2] > safe[2] or b[3] > safe[3]:
                rep["out_of_safe"].append((round(t, 3), n, tuple(round(v) for v in b)))
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                if _overlap(bx[names[i]], bx[names[j]]): rep["overlaps"].append((round(t, 3), names[i], names[j]))
        vis = [n for n in order if bx.get(n)]
        for a, b in zip(vis, vis[1:]):
            g = bx[b][1] - bx[a][3]; key = f"{a}->{b}"
            if key not in rep["min_gap"] or g < rep["min_gap"][key][0]: rep["min_gap"][key] = (round(float(g), 1), round(float(t), 3))
            if g < min_gap: rep["gap_violations"].append((round(float(t), 3), key, round(float(g), 1)))
        if all(bx.get(n) for n in order):
            centers.append((min(bx[n][1] for n in order) + max(bx[n][3] for n in order)) / 2)
    if centers: rep["group_center"] = (int(round(min(centers))), int(round(max(centers))), (safe[1] + safe[3]) / 2)
    rep["ok"] = not (rep["out_of_safe"] or rep["overlaps"] or rep["gap_violations"])
    for k in ("out_of_safe", "overlaps", "gap_violations"):
        rep[k + "_count"] = len(rep[k]); rep[k] = rep[k][:12]
    return rep

def frame_diff(a, b): return float(np.mean(np.abs(a.astype(np.float32) - b.astype(np.float32))))
def loop_check(eng, render_t, probes=(0.25, 0.5, 0.75), preroll=6):
    """Seam test: render ... T-2dt, T-dt then wrap to t=0 continuously (trail carried over).
    seam = diff(last frame, first frame); ref = median diff of consecutive frames elsewhere.
    ratio <= ~1.5 reads as seamless (glyph cycling makes every frame differ a little)."""
    dt = 1 / eng.fps; T = eng.T; tr = None
    for k in range(preroll, 1, -1): tr, _ = render_t(T - k * dt, tr)
    tr, last = render_t(T - dt, tr); tr, first = render_t(T, tr)        # render_t wraps t % T -> t = 0
    seam = frame_diff(last, first); refs = []
    for p in probes:
        tr = None; t0 = p * T
        for k in range(preroll, 0, -1): tr, _ = render_t(t0 - k * dt, tr)
        tr, a = render_t(t0, tr); tr, b = render_t(t0 + dt, tr); refs.append(frame_diff(a, b))
    ref = float(np.median(refs))
    return dict(seam=round(seam, 5), ref=round(ref, 5), ratio=round(seam / max(ref, 1e-9), 2), ok=seam <= 1.5 * ref + 1e-4,
                whole_cycles_note="check every per()/loop_cos k, camera turns, star K, glyph_rate*T are whole numbers")

def write_json(path, obj):
    with open(path, "w") as f: json.dump(obj, f, indent=2, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
