# Variation library

Pick one item from each axis for every piece, using `scripts/pick_variation.py`, and log the pick in `variation-history.json` beside the outputs.

**Anti-monotony rules:**
- The hero + camera + beat combo must not equal any of the last 6 pieces.
- Camera, beat and palette must each differ from the previous piece.
- The hero family should not repeat the last 2 pieces when the pool allows it.
- A brand preset can narrow the hero pool (`--heroes`), but the camera, beat and palette pools stay open.

## 1. Hero (needs character)
| Family | Examples | Build hints |
|---|---|---|
| animal | capybara-like rodent, cat loaf, owl, betta fish, frog, bunny, turtle, penguin | smin ellipsoids for the body; eyes as surface decals with blink and squint; one acting part (ears, tail, fins) on damped springs |
| object | piggy bank, coin jar, wallet, calculator, teacup, lantern, alarm clock, gift box, snow globe | rounded boxes and cylinders; give it a face or a mechanism (lid, slot, buttons); embossed glyphs catch the light |
| building | cabin, lighthouse, tiny shop, greenhouse, windmill, bank vault | `sd_rbox` + `sd_prism_roof`; windows as glowing parts; a door seam; a snow cap or vines as a separate part |
| diorama | desk scene, island, kitchen counter, garden bed, train on a loop track, terrarium | several small heroes on a base; stagger their entrances; one focal object |

Avoid recreating @dwcminh.ascii's own pieces (capybara in a hot spring, snow globe cabin, betta fish, rose bouquet, heart curve, Eiffel tower, owl, universe, poolrooms). Use the same families only with clearly different subjects and staging.

## 2. Camera move
| Key | Feel | Use when |
|---|---|---|
| orbit | calm sway or whole turns plus a small push | character acting, product hero |
| dolly | breathes in toward the subject and back | a reveal of detail (face, number, emboss) |
| crane | rises to look down, then returns | assembly, dioramas, buildings |
| log_zoom | scale-free wide-to-close zoom with turns | "small thing, big result" stories |
| walk | first-person circling at eye height with bob | spaces, rooms, dioramas |

## 3. Scene beat (the story of the loop)
| Key | Timeline sketch (12 s) |
|---|---|
| appear_assemble | 0.5–4 s parts drop in, staggered with pop, flash and damped landing → 4–8 s light-up or acting → finale flare → parts leave in reverse order → seam |
| fill_collect | items fly in on Bézier arcs, spin landing face-on, each with a reaction (squash, wiggle) and a counter tick → finale hop and confetti → quiet `sm5` reset |
| spin_reveal | hero hidden or edge-on → ease into a turntable → gleam sweep reveals the detail (label, number) → ease out to face-on hold → reset |
| explode_reassemble | hero whole → anticipation squash → parts burst out on arcs with sparks → hang (slow drift) → return with damped settle |
| season_time_change | palette and light change across the loop (day → dusk → night → day); motes switch type (pollen → leaves → snow); windows and lamps light up |

## 4. Palette and mood (`ascii3d.PALETTES`)
| Key | Background and glow | Accent and rim | Floor |
|---|---|---|---|
| night | deep navy and a warm glow | cool blue rim, cyan and gold motes | wood |
| dusk | plum and orange glow | peach rim, coral and violet motes | wood |
| snow | blue-black and a cold glow | ice rim, white motes as snow | snow |
| neon | violet-black | cyan rim, cyan and magenta motes | grid |
| warm | brown-black and amber | cream rim, gold and amber motes | wood |

Hero inks come from the hero (brand or material). The palette sets light, background and ambience only.

## 5. Secondary dials (vary freely, no logging needed)
Trail 0.40 to 0.50, loop length 10 to 14 s, focal 2000 to 2450, number of items (7 to 15), finale type (hop with confetti, flare ring, gleam sweep, window light-up), star density, and mote count.
