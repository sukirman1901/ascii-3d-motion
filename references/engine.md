# Engine: pipeline and math

The technique family is credited to **@dwcminh.ascii**. Everything here is our own implementation, in `scripts/ascii3d.py`.

## Frame pipeline
1. **Geometry, built once.** Each hero part is an SDF. `skin(f, lo, hi, step, rng)` lays a coarse grid near the surface (|f| < 1.5·3·step), adds a 27-point fine stencil with jitter, Newton-projects the points onto f = 0 (5 iterations), keeps |f| < 1e-3, dedupes one point per voxel of `step`, and takes normals from the SDF gradient. Defaults are step 0.0068 world units at 1080×1920 with 9×13 cells, which gives about 97k points for the piggy. Set step to roughly 1/s when `scale` is s < 1.
   - Decals: `surface_frame(f, c0)` returns point, normal, up and right. Use it for eyes, buttons and labels.
   - Tubes: `tube(path, r)` for tails, handles, stems and ribbons. Discs: `disc_points` (golden angle). Coins and medallions: `make_coin(R, TH, "$")`, with an embossed glyph and rim ring that catch extra light (gain K).
   - Assign part ids after skinning by evaluating each component SDF (argmin), plus thin-band masks (|d| < ε) for slots and nostrils.
2. **Pose at time t.** Scale with volume-preserving squash/stretch, then yaw/rotate, hop, rotate local parts about their own pivot (ears around the ear base), then deform. Transform normals by `(n / S) @ R.T`, then normalise.
3. **Shade each point.** `shade()` computes `L = base + diff·max(n·K,0) + fill·max(n·F,0) + spec·max(n·h,0)^power + rim·(1−|n·v|)²`, using two-sided normals. Typical values: skin 0.10/0.85/0.30/16/0.22, metal 0.36/0.55/0.6/30/0.2. Colour is ink × light: mix the cool rim colour in by rim·0.35 and push toward white by spec·0.35.
4. **Project.** Pinhole: `x_px = W/2 + X/Z·FOCAL`, `y_px = CY − Y/Z·FOCAL`, cell = px / (CW, CH). FOCAL ≈ 2000–2450 px for portrait. Choose CY to place the hero inside the layout group.
5. **Nearest point per cell.** Sort far to near and write cell indices, so the last (nearest) write wins. That gives `body`, `L`, `rgb`, `depth` and `part` per cell.
6. **Glyph choice.**
   - Inside: level = clip(int((L − 0.12)·5), 0, 5) chooses a pool: `.,:;'` → `i!l|+=r` → `cvzxnuo<>` → `aeskwpqdb` → `$&%8#0` → `@$B&#`. The glyph is `POOL[level, (HASH + int(t·rate) + HASH%13) % 12]`, so it slowly cycles at rate = 3 steps/s. **rate·T must be a whole number.**
   - Edges: a cell is an edge if a 4-neighbour is empty, belongs to another part more than 0.05 deeper, or is a declared seam pair. The stroke comes from the summed outward direction: `|` if |gx| > 2.2|gy|, `_` or `-` if |gy| > 2.2|gx|, otherwise `\` or `/`.
   - Edge brightness is max(0.72, L). Fill brightness is 0.36 + 0.62·L.
7. **Environment.** `floor()` casts a ray per cell to the plane y = 0 (style wood, grid or snow, with a warm light pool and a soft contact shadow). `stars()` uses a direction field with 0.45 parallax and twinkles a whole number of cycles per loop. `reflection()` mirrors y, takes every second point, wavers by `0.4·sin(0.8·row + 3 cycles/loop)`, and dims to 7.5%. `motes()` are loop-locked drifting dust, depth-tested. `spark()` uses `*` `+` `.` as it cools. `flare()` draws a four-point star with diagonals at half reach.
8. **Compositing.** Blit the glyph atlas (DejaVu Sans Mono 13 px in a 9×13 cell) × colour. Trail: `trail = max(trail·0.45, frame)`. Add text, then bloom: b1 = blur(downscale ¼, σ 2.2) and b2 = blur(downscale of b1 to ⅛, σ 3.0), giving `out = u + 0.6·b1 + 0.4·b2 + background` (dark vignette plus a soft warm glow behind the hero).
9. **Text** goes in a separate overlay in clean IBM Plex Mono, never as giant ASCII words. `Overlay.text`, `mono_number` (right-aligned fixed slots, so the number doesn't jitter) and `type_on` (per-letter smoothstep, 14 px rise, cooling from white) all record bboxes.

## Easing and motion math (all in `ascii3d.py`)
| Need | Function | Formula |
|---|---|---|
| Any gate | `sm(u)` | 3u² − 2u³ (clamped) |
| Softer gate, reset | `sm5(u)` | 6u⁵ − 15u⁴ + 10u³ |
| Window | `span(t,a,b)` / `pulse(t,t0,rise,hold,fall)` | sm((t−a)/(b−a)); in, hold, out |
| Entrance | `stagger(i,t0,step)` + `pop_scale(age)` + `flash(age)` | items ~0.3–0.6 s apart; scale = sm(age/0.2)·(1 + 0.3·flash); flash = (1 − age/0.6)² mixed toward white |
| Spin that lands | `ease_spin(total,u)` | remaining angle = total·(1 − min(u/0.72, 1))^2.2 (eased angular velocity) |
| Turntable start | `ease_into_rate(t,r)` | ½rt² for t < 1, then r(t − ½) |
| Zoom | `log_lerp(a,b,u)` | exp(lerp(ln a, ln b, u)): scale-free |
| Light band | `gleam(x,front,w)` | exp(−((x − front)/w)²); sweep `front` with sm |
| Mass and reaction | `damped(age,A,decay,ω)` | A·e^(−age·decay)·cos(age·ω); e.g. squash 0.11/5.5/17, ear flop 0.35/5/15 |
| Squash/stretch | `squash_stretch(sq, breath)` | sy = 1 − sq + breath, sxz = 1/√sy |
| Breath, sway | `per(k,t,T)` | sin(2πkt/T), **k whole** |
| Seam-safe swell | `loop_cos(t,T)` | (1 − cos 2πt/T)/2: 0 at the seam, 1 mid-loop |

Also useful: a quadratic Bézier arc for throws (P1 = midpoint + lift), anticipation (a small negative squash before a hop), follow-through (lag time along a body), and blink (`0.08 + 0.92·sm(|t − tb|/0.09)`).

## Cameras (`CAMERAS` dict, all loop-locked)
- `cam_orbit(t,T,target,dist,az0,turns,az_amp,el,el_amp,push)`: sway (turns = 0) or whole revolutions, plus a log push-in mid-loop. v3b used dist 4.15, az −0.30 ± 0.22, el 0.30 ± 0.04, push 0.07.
- `cam_dolly(...)`: far at the seam, near mid-loop, eased in log space.
- `cam_crane(...)`: elevation goes from el_lo to el_hi and back while the target lifts.
- `cam_log_zoom(...)`: wide to close in log space with whole turns.
- `cam_walk(...)`: closed walking path around the subject with head bob (whole steps and laps).
Keep the camera slow. The subject does the acting, and the camera only frames it.

## Seamless loop rules
- Everything is a function of continuous `t` in seconds, with `t % T`. There are no frame counters.
- Every periodic term completes whole cycles per loop: `per` k, camera turns, star K ∈ {1, 2, 3}, mote phases, glyph rate·T, reflection wobble.
- Events (coins, builds) must end and the state must ease back to the t = 0 state before T, for example by resetting with `sm5` over the last ~1 s or by having parts leave in reverse order.
- Pre-roll the trail from T − 6·dt so frame 0 carries the seam's afterimage (`write_video` does this).
- Check: `loop_check()` compares the diff of the last frame to the first frame against the median consecutive-frame diff. ok means ratio ≤ 1.5. Measured: v3b ratio 1.31; the generic house 0.12.

## Layout checker
`layout_check(samples, order, safe, min_gap)` takes per-frame named design-pixel bboxes and reports anything out of the safe zone, any pairwise overlap, the vertical gaps between consecutive `order` members (minimum and the time it happens), and the group centre against the safe-zone centre. The hero bbox comes from `eng.cell_bbox(mask)`, which is quantised to cells, so it can be up to one cell (9×13 px) larger than the ink.

## Performance (box, measured)
At 1080×1920 with about 97k hero points: roughly 6 s setup, then about 0.17 s per frame. A 12 s / 360-frame piece renders in about 1–1.5 min. A smoke test at half scale for 2 s takes about 4 s.
