# Preset: Charmtoons

A US faceless budgeting brand. Accounts: IG and Threads **@charmtoons**; TikTok, YouTube and Pinterest **@charmtoonstudio**.
Reference implementation: `scripts/example_charmtoons_piggy.py`, "The Boring Plan" (approved trial v3b, bit-identical).

## Hard rules
- **VIDEO ONLY.** No carousels and no still-image posts.
- **Never post, schedule or edit anything** (Tebar or any platform) without the owner's explicit OK for that specific post. Deliver the MP4 and previews for review only.
- Numbers on screen must be arithmetically true, for example $23 × 52 = $1,196 and 13 coins × $92 = $1,196. Don't make financial claims beyond the simple math shown.

## Format
- 9:16, 1080×1920, 30 fps, H.264 yuv420p (crf 16), a seamless loop of about 10–12 s.
- Engine defaults: cells 9×13, trail 0.45, focal about 2090, hero centre at CY about 822. Re-tune CY and focal for each hero so the layout group fits.

## Layout: one vertically centred group inside the safe zone
- **Safe zone:** x 60–1020, y 220–1480 (this keeps clear of the Reels/TikTok top bar, right action rail and bottom caption).
- **Group, top to bottom:**
  1. **Counter block**: a small mint line `WEEK nn / 52 · $23 A WEEK` (IBM Plex Mono Medium 30) above a big number `$1,196` (Plex Mono SemiBold 100, right-aligned in fixed slots, with a gold `$`).
  2. **Hero** (the 3D ASCII object).
  3. **Hook block**: 2 short lines typed on per letter (Plex Mono SemiBold about 66). Use a human tone, plain and slightly wry. Example: `$23 a week.` / `Boring. It works.` (the last word or phrase in gold).
- Centre the group's vertical midpoint near the safe-zone centre (y 850). v3b measured 802–850.
- Keep a gap of at least about **80 px** between the counter and the hero, and between the hero and the hook, on **every** frame, including hops, squash and the closest camera point.
- **Bottom readout** (outside the group): small Plex Mono at x 60, y about 1672–1752. It shows the series title, **@charmtoons**, and a stats line (`coins n  saved $x  weeks n/52`).
- Small "+$92" pop-ups near the event are allowed. They are FX and not part of the group check.

## Verification, required before delivery
Run `example_*.py --check` (or the equivalent with `ascii3d.layout_check(order=("counter","hero","hook"), safe=(60,220,1020,1480), min_gap=80)`) over **all frames**. Report:
- out_of_safe = 0 and overlaps = 0, which are both required;
- the min gap for each pair with its time. Report any frame under 80 px plainly, for example "5 frames at 8.77–8.90 s are at 77 px", and don't call that a pass;
- the group centre range;
- the loop check ratio (must be ok).

Measured on v3b (2026-12-02, full res, 360 frames): out_of_safe 0, overlaps 0; hero→hook min 87 px (t 9.43); counter→hero min **77 px** for 5 frames during the finale hop (t 8.77–8.90), with every other frame ≥ 80. Group centre 802–850. Loop ratio 1.31 (ok). The hero box is cell-quantised (± up to 13 px).

## Brand look
- Hero pool (pass it with `--heroes`): piggy bank, coin jar, wallet, calculator, receipt printer, envelope stash, safe or vault, tiny house, grocery bag, coffee cup (the "latte factor"), alarm clock (bills due). Camera, beat and palette rotate freely via `pick_variation.py`.
- Inks: pink piggy `(1.00,0.48,0.64)`, gold `(1.00,0.74,0.22)` / deep gold `(0.72,0.38,0.06)`, mint `(0.45,1.0,0.72)` for counters, white `(1.0,0.97,0.93)`, readout grey-blue `(0.67,0.72,0.84)`.
- Story pattern: a small habit repeated (coins, weeks, days), a visible running total, a happy reaction from the hero, then the hook. Each event gets a reaction (squash, wiggle, ear flop, tail wag) and a tick on the counter.
- Copy: short, warm and honest. No hype, no "get rich", no emojis on screen. The hook lands after the finale, about 9–11 s in.
- History file: `<output_dir>/variation-history.json` (or the path passed to `--history`; seeded with v3b: piggy bank / orbit / fill_collect / night).

## Delivery note template
MP4 path, 1–2 preview PNGs, the variation pick, layout and loop numbers, anything not checked, "technique inspired by @dwcminh.ascii", and "nothing posted".
