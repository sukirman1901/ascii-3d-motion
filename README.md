# ASCII 3D Motion

A 3D shaded-ASCII motion engine in the visual style of [@dwcminh.ascii](https://www.instagram.com/dwcminh.ascii/), plus optional brand presets (Charmtoons is the first one).

You build a simple 3D scene, light it, and the engine draws it as a living field of ASCII glyphs — with outlines, bloom, motion trails, eased cameras, and a seamless loop. A variation picker rotates the hero, camera move, beat, and palette so back-to-back pieces don't look the same.

This is our own code. We studied the *techniques*, not the repo.

## Quickstart

Python 3.10+, ffmpeg, and a virtualenv:

```bash
python3 -m venv venv
source venv/bin/activate
pip install pillow numpy opencv-python
```

Smoke-test the two examples (half resolution, two seconds):

```bash
python scripts/example_generic_house.py --scale 0.5 --seconds 2
python scripts/example_charmtoons_piggy.py --scale 0.5 --seconds 2
```

Use `--preview 3,7 --outdir out` for stills, or `--check` to run the loop / layout checks.

## Structure

- `scripts/ascii3d.py` — the engine (geometry, lighting, glyphs, cameras, layout and loop checks)
- `scripts/pick_variation.py` — picks a hero / camera / beat / palette and logs it
- `scripts/example_generic_house.py` — no brand; a snowy cabin assembling itself
- `scripts/example_charmtoons_piggy.py` — Charmtoons preset (piggy bank, safe-zone layout)
- `references/` — pipeline notes, the variation library, and brand presets
- `SKILL.md` — agent instructions for making a new piece

## Credits

Techniques learned from [@dwcminh.ascii](https://github.com/dwcminh/ascii-art), with permission. No code, models, or artwork were copied from that repository.

Author: [@heykirman_](https://github.com/sukirman1901)
