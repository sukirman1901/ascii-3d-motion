---
name: ASCII 3D Motion
description: Make dwcminh-style 3D shaded-ASCII motion videos (point-cloud heroes, glyph shading, trails, bloom, eased cameras, seamless loops), with a rotating variation library so pieces don't repeat, optionally with a brand preset such as Charmtoons.
---

# ASCII 3D Motion

Turns a 3D scene into a living field of shaded ASCII letters, in the visual family of **@dwcminh.ascii** (github.com/dwcminh/ascii-art). There are two layers:

1. **Engine (generic).** `scripts/ascii3d.py` takes SDF heroes, turns them into point clouds with normals, then lights them, projects them, and draws glyphs, strokes, colour, trails and bloom. It also has the loop-locked cameras, easing helpers, a layout checker and a loop checker. It holds no brand rules.
2. **Brand preset (optional).** Each preset in `references/presets/<brand>.md` adds the format, text blocks, layout rules and brand don'ts. With no preset you get a pure ASCII art piece.

Read `references/engine.md` (pipeline and math) and `references/variations.md` (variation library) before building a new piece. Read the preset file whenever a brand is named.

## Credit and use
- Credit the technique family to **@dwcminh.ascii** in every delivery note and in the caption when a piece is published. The author gave the owner written permission (Instagram DM) to study the work.
- Use the **techniques only**. Never copy, port or redistribute their scripts, models, scenes or rendered frames, and never recreate one of their pieces (capybara, snow globe, betta, rose, heart, Eiffel, owl, universe, poolrooms). Our heroes and timelines are our own.

## Workflow
1. **Preset.** If the user names a brand, load `references/presets/<brand>.md` and follow it. If they don't, use no preset (no text, or a tiny caption at most).
2. **Pick the variation, and log it.** Run
   `python scripts/pick_variation.py --history <output_dir>/variation-history.json [--heroes "..."] [--force key=value] --preset <name>`.
   The pick must not repeat the hero+camera+beat combo of any of the last 6 pieces, and camera, beat and palette must differ from the previous piece. Respect any choice the user already made with `--force`. Commit the pick with `--commit --slug <name>` once the piece is rendered.
3. **Hero geometry.** Build the hero from SDF primitives (`sd_ell`, `sd_rbox`, `sd_capz/capy`, `sd_capsule`, `sd_torus_y`, `sd_prism_roof`, `smin`/`smax`), then call `skin()` to get points and normals. Give every part its own id and set `seams` for the inner strokes. Give it character: eyes as surface decals (`surface_frame`), tubes for tails and handles, and part inks set per point (blush, inner ear, emboss).
4. **Timeline.** Write named windows (`T_*` in seconds): build, main beat, acting, finale, then a quiet reset. Drive every gate with `sm`/`sm5`/`span`/`pulse`. Use `stagger` + `pop_scale` + `flash` for entrances, `damped` for landings and reactions, `ease_spin` for spins that land face-on, and `log_lerp` for zooms. Keep a 1–2% live layer running at all times (glyph cycling, twinkle, motes, breath).
5. **Render.** Start from `scripts/example_generic_house.py` (no preset) or `scripts/example_charmtoons_piggy.py` (preset). Make a smoke test first (`--scale 0.5 --seconds 2`), then stills (`--preview`), then the full render. Use a Python venv with numpy, opencv-python (or opencv-python-headless), pillow, and ffmpeg.
6. **Layout check.** When there is text, collect every element's bbox on every frame (`Overlay` records them, and `cell_bbox` gives the hero box), then run `layout_check`. Required result: 0 boxes outside the safe zone, 0 overlaps, gaps ≥ the preset minimum. Report the min gaps, and if any frame misses, say so with the timestamps. Never round a miss up to a pass.
7. **Loop check.** `loop_check` must report `ok` (seam diff ≤ 1.5× the normal frame-to-frame diff). Every oscillator, camera turn, star twinkle and the glyph rate must complete whole cycles per loop, and the state at T must equal the state at 0.
8. **Self-critique against the reference family** before delivering. Check that the hero reads as 3D with lit volume, rim and specular. Check that you can read the silhouette from strokes alone. Check that the colour comes from material and light, not flat tints. Check that motion eases at every gate, that entrances pop and flash, that something is always alive, and that the text stays small and clean (never giant ASCII words). Also make sure the hero is still readable on a phone. Fix the weakest item, or name it in the delivery note.
9. **Deliver.** Send the MP4, one or two preview PNGs, the variation pick, and the check results (layout and loop numbers). **Post nothing anywhere**, whether to Tebar, a social account or a scheduler, without the owner's explicit OK for that specific post.

## Quality checklist
- [ ] Variation picked and logged, with no combo repeated from the last 6 pieces
- [ ] Hero has character (a face, acting, or a clear story object) and reads at phone size
- [ ] Luminance pools + silhouette strokes + per-cell material×light colour
- [ ] Trail of about 0.45 (0.40 for graphic or crisp heroes, 0 for glass) plus tight and wide bloom
- [ ] Easing everywhere; entrances use stagger, pop and flash; reactions are damped
- [ ] Camera is loop-locked (whole turns and cycles) and moves slowly
- [ ] `loop_check.ok == True`, and the result is reported
- [ ] With text: `layout_check` shows 0 outside the safe zone, 0 overlaps, and min gaps listed
- [ ] Text in clean mono type (IBM Plex Mono) with a human tone
- [ ] Unverified claims labelled as unverified (for example, motion not checked frame by frame)
- [ ] Nothing posted; credit to @dwcminh.ascii in the delivery note

## Files
- `scripts/ascii3d.py`: the engine (easing, SDFs, skin, coin, cameras, palettes, Engine renderer, Overlay text, layout_check, loop_check, video writer).
- `scripts/pick_variation.py`: the variation picker with its history log.
- `scripts/example_charmtoons_piggy.py`: the Charmtoons "The Boring Plan" piggy bank. Bit-identical to the approved v3b render.
- `scripts/example_generic_house.py`: a snowy cabin that assembles itself, with no preset. Shows multi-part build-up, light-up and the reverse exit for the loop.
- `references/engine.md`, `references/variations.md`, `references/presets/charmtoons.md`.
