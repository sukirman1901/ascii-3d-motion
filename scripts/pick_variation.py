"""Pick (and log) a variation so consecutive pieces differ. Pools mirror references/variations.md.

  python pick_variation.py --history DIR/variation-history.json                    # propose (prints JSON, writes nothing)
  python pick_variation.py --history H --heroes "piggy bank,coin jar" --commit --slug ep04-jar
  python pick_variation.py --history H --force camera=crane --force palette=dusk --commit --slug x

Rules: the (hero, camera, beat) combo must not equal any of the last --avoid pieces (default 6); camera, beat and
palette also differ from the previous piece; hero family avoids repeating the last 2 when possible.
--commit appends the pick to the history file (do this once the piece is actually rendered).
"""
import json, os, sys, argparse, random, datetime

HEROES = {
    "animal": ["capybara", "cat loaf", "owl", "betta fish", "frog", "bunny", "turtle", "penguin"],
    "object": ["piggy bank", "coin jar", "wallet", "calculator", "teacup", "lantern", "alarm clock", "gift box", "snow globe"],
    "building": ["cabin", "lighthouse", "tiny shop", "greenhouse", "windmill", "bank vault"],
    "diorama": ["desk scene", "island", "kitchen counter", "garden bed", "train on a loop track", "terrarium"],
}
CAMERAS = ["orbit", "dolly", "crane", "log_zoom", "walk"]
BEATS = ["appear_assemble", "fill_collect", "spin_reveal", "explode_reassemble", "season_time_change"]
PALETTES = ["night", "dusk", "snow", "neon", "warm"]

def load(p):
    if p and os.path.exists(p):
        with open(p) as f: return json.load(f)
    return []

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--history", required=True); ap.add_argument("--avoid", type=int, default=6)
    ap.add_argument("--heroes", default="", help="comma list overriding the hero pool (e.g. from a brand preset)")
    ap.add_argument("--force", action="append", default=[], help="key=value, keys: hero, hero_family, camera, beat, palette")
    ap.add_argument("--seed", type=int, default=None); ap.add_argument("--commit", action="store_true"); ap.add_argument("--slug", default="")
    ap.add_argument("--preset", default="none"); ap.add_argument("--note", default="")
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    hist = load(a.history); recent = hist[-a.avoid:]; last = hist[-1] if hist else {}
    forced = dict(kv.split("=", 1) for kv in a.force)
    if a.heroes:
        pool = [("preset", h.strip()) for h in a.heroes.split(",") if h.strip()]
    else:
        pool = [(fam, h) for fam, hs in HEROES.items() for h in hs]
        fam_recent = [h.get("hero_family") for h in hist[-2:]]
        p2 = [x for x in pool if x[0] not in fam_recent]
        pool = p2 or pool
    combos_used = {(h.get("hero"), h.get("camera"), h.get("beat")) for h in recent}
    for _ in range(5000):
        fam, hero = rnd.choice(pool)
        cam = forced.get("camera") or rnd.choice([c for c in CAMERAS if c != last.get("camera")] or CAMERAS)
        beat = forced.get("beat") or rnd.choice([b for b in BEATS if b != last.get("beat")] or BEATS)
        pal = forced.get("palette") or rnd.choice([p for p in PALETTES if p != last.get("palette")] or PALETTES)
        hero = forced.get("hero", hero); fam = forced.get("hero_family", fam)
        if (hero, cam, beat) not in combos_used: break
    else:
        sys.exit("no unused combo left - widen pools or lower --avoid")
    pick = dict(date=datetime.date.today().isoformat(), slug=a.slug, preset=a.preset, hero_family=fam, hero=hero,
                camera=cam, beat=beat, palette=pal, note=a.note)
    print(json.dumps(pick, indent=2))
    if a.commit:
        hist.append(pick); os.makedirs(os.path.dirname(os.path.abspath(a.history)), exist_ok=True)
        with open(a.history, "w") as f: json.dump(hist, f, indent=2)
        print("logged ->", a.history, f"({len(hist)} pieces)", file=sys.stderr)

if __name__ == "__main__":
    main()
