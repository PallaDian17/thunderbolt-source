# THUNDERBOLT

A Miniclip-style WW2 guided-missile arcade game in pygame. You ride a radio-guided missile
from a chase camera, steer it through flak, balloons, fjord walls, searchlights and
interceptors, and put it on the target. Points buy upgrades in three trees, and there are six
missiles to choose from, each with an ability of its own on the `E` key. 100 sorties across
10 theatres, from the Western Desert in 1942 to a V-2 launch tunnel in 1945.

**Play it in a browser:** https://palladian17.github.io/thunderbolt/ (on a laptop: it needs a keyboard).

## The enemy shoots back

The first five sorties are a clear run. From sortie 6 on, every level defends itself:

- **Rocket launchers** lock on while the missile is still far off (the HUD says `LOCK`), then fire a
  homing rocket (`MISSILE`, with a red diamond on it counting down the seconds). It cannot turn hard
  and goes blind in the last 140 m, so a hard break when the HUD says `BREAK` makes it miss. Flying
  straight on does not.
- **Machine-gun nests** fire bursts of tracer while the missile is within about 400 m (`GUNS`). Each
  round that hits costs a little; weaving spoils their aim.
- **Planes** come down the run-in firing, and pass just over or under the missile. In the last stretch
  they break clear of where the missile is heading, so a plane only hits a missile that turns into it.
- **Health**: the missile has 100 health, shown as the `HULL` bar under the fuel. A tracer round costs
  14, a flak burst 60, a rocket 70; flying into a wall, a ring, a balloon or a plane is still the end.
  Each tier of the Casing upgrade adds 50 health.

Later levels have more of each (`data/curves.py`). They are placed by `data/threat_gen.py` with their
own random seed, so the layout a level already had is unchanged, and never so that a rocket arrives
while the missile is threading a wall gap or a run of rings.

## Choose your missile

Press `M` at the briefing, in the hangar or at the debrief to open the armoury. Each missile is a
different starting point, and the upgrades you own fit whichever you carry. None is better at
everything. They unlock by clearing sorties, not for points, and the debrief says when one opens.

| Missile | For | Gains | Gives up | Unlocks |
|---|---|---|---|---|
| Mk II Thunderbolt | all-rounder | nothing in particular | nothing in particular | from the start |
| Mk I Bulldog | old and tough | 160 health, bigger blast, more fuel | slow, heavy on the stick, drifts in wind | from the start |
| Mk III Longbow | long range | 25 s of fuel, glides 1:6.5 | small warhead, 80 health | sortie 10 |
| Mk IV Hammer | heavy warhead | SAP charge, 26 m blast, 170 power | slow, short range, wide turns | sortie 20 |
| Mk V Swarm | cluster | six bomblets in a wide ring | each charge is small | sortie 30 |
| Mk VI Arrow | new generation | 150 m/s, sharp turns, steady in wind, target lock and radar built in | 70 health, light warhead, less fuel | sortie 50 |

The armoury shows a bar for each number with a tick where the Mk II stands, drawn from the same
upgrades, and a picture made from the missile's real 3D model. The missiles are defined in
`data/missiles.py`; the choice is kept in the save file. The Cluster upgrade adds two more bomblets
to whatever is carried, and a cluster is scored by whichever of its charges lands nearest the target.

The hangar does not sell an upgrade that would do nothing for the missile you carry, such as target
lock or radar on the Arrow, which has both, or a warhead tier past armour-piercing on the Hammer. It
shows `BUILT IN` or `NO MORE TO GAIN` in place of the price.

## Missile abilities

Each missile can do one thing of its own in flight. Press `E` (or `ENTER`) to use it. The panel under
the fuel gauge shows its name, a pip for each use left, and a bar that runs down while it is on. The
armoury and the briefing say which one the missile you carry has.

| Missile | Ability | Uses | What it does |
|---|---|---|---|
| Mk II Thunderbolt | Flares | 2, 2.5 s each | rockets in the air turn away after the flares, and launchers lose their lock |
| Mk I Bulldog | Brace | 2, 3 s each | gunfire, flak and rocket hits do no damage; flying into something is still the end |
| Mk III Longbow | Wings out | 2, 6 s each | burns no fuel while the motor runs, and glides three times as flat after burnout |
| Mk IV Hammer | Delay fuse | once, stays set | on a ground hit: one warhead class better and half as much power again, in a blast 0.6 times as wide |
| Mk V Swarm | Stick | once, stays set | the bomblets fall in a row along the line of flight instead of a ring |
| Mk VI Arrow | Sprint | 2, 2.5 s each | 35% more speed and 25% sharper turning |

`SPACE` is still the air burst, and an air burst ignores the delay fuse. The key does nothing until the
motor has lit, so a use is never wasted in the fall from the rack. Fuel the wings save is not counted in
the score's fuel bonus. A missile that never uses its ability flies exactly as it did before there were any. The abilities are listed in `data/abilities.py`
and what they do is in `world/abilities.py`.

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Options: `--level N` jumps straight to sortie N, `--god` gives infinite fuel and health,
`--fps` shows a frame-time overlay, `--no-gpu` forces the 2D sprite renderer.

## Play in a browser

The same game, with the same 3D renderer, runs in a web page.

```bash
.venv/bin/python -m tools.build_web
```

```bash
.venv/bin/python -m http.server -d dist/web
```

Then open `http://localhost:8000`. The build writes `dist/web/` (the page, its start-up script and
`thunderbolt.zip`, which holds the game's Python source, shaders and assets) and
`dist/thunderbolt-web.zip`, the same folder zipped for a static host that takes an upload (`--out` and
`--zip` choose other places). The page
must be served over http(s); opening `index.html` straight from the disk does not work.

It is also online at https://palladian17.github.io/thunderbolt/ (GitHub Pages, from the public
repository `PallaDian17/thunderbolt`). `dist/web` is that repository's checkout, and a build leaves
its `.git`, `README.md` and `.nojekyll` alone. To update the live page after changing the game:

```bash
.venv/bin/python -m tools.build_web
```

```bash
git -C dist/web commit -am "chore: update the web build"
```

```bash
git -C dist/web -c credential.helper='!gh auth git-credential' push
```

The live page changes a minute or so after the push.

The game's source lives in a second, public repository, `PallaDian17/thunderbolt-source` (this
folder), under the MIT licence. `dist/` is ignored there, so the two never mix: commits here change the source, and only a
build and a push in `dist/web` change the live page.

How it works:

- The page loads Python itself: [Pyodide](https://pyodide.org) 314.0.8 with its builds of pygame
  and numpy, fetched from the jsDelivr CDN on first visit (a few megabytes, cached afterwards). So
  it needs a network connection the first time, and nothing is installed on the machine.
- The renderer's shaders are WebGPU's own language, so they run unchanged. `wgpu` itself does not
  work in a browser, so `gpu/webgpu_bridge.py` stands in for it: thin wrappers that pass each call
  the renderer makes to the browser's WebGPU. `gpu/api.py` picks `wgpu` or the stand-in.
- A browser calls the game once per frame instead of being held in a loop (`App.step`,
  `web_main.py`).
- Progress is kept in the browser's storage for that page address, separate from the desktop save.

It needs a browser with WebGPU (current Chrome, Edge, Safari and Firefox on most machines). Without
it the page falls back to the 2D view. Options go in the address: `?level=7`, `?god`, `?fps`, and
`?2d` to force the 2D view, combined as `?fps&level=7`.

Measured in Chromium on an M1 MacBook Air: a frame in flight takes about 10 ms of game code, which
holds the display's rate; building a level's world stalls for about 0.8 s. The world is drawn at
720 lines and the page scales it to the window (there is no frame pacer in the browser). Menu
screens run at about 30 frames a second, because full-screen 2D blends are slow in WebAssembly, and
a large explosion can drop a few frames for the same reason. It has not been tried in Safari or
Firefox.

## Rendering

The play view is drawn by a GPU renderer built on `wgpu` (WebGPU), which runs on Metal on macOS
and on Vulkan or DirectX 12 elsewhere, inside the normal pygame window. Game logic, scoring and
upgrades are unchanged; the GPU path only replaces how a frame is drawn:

- real 3D meshes for every vehicle, ship, building, tree and hazard (procedural low-poly models,
  one vertex atlas per theatre, crease-smoothed normals), instanced in a single draw per model
- a per-level landscape: a heightfield of hills, valleys, dunes, fjord walls and far mountains
  around the flight corridor, with animated water that mirrors the hills, trees, ships and sky
  (the world is drawn a second time through the camera's mirror image, at a third of the size)
- a land-use map built once per level (`gpu/landuse.py`) that says where roads, villages, forest
  and bare earth lie. The ground shader paints from it (field patchwork with furrows and hedges,
  roads, a street grid under the cities) and the scenery placer plants from it, so painted ground
  and 3D trees and houses always agree
- thousands of trees, houses, barns and city blocks per level, uploaded once and culled by
  distance each frame, with cheap far models beyond 420 m
- a look per campaign (`gpu/biome.py`): desert dunes and palm groves, Mediterranean terraces,
  Atlantic coast, Normandy bocage, fjords, the Ruhr at night, snowfields, Pacific islands, the
  Ardennes forest and Berlin
- sun and sky lighting with cascaded shadow maps (three cascades out to 1100 m), drifting cloud
  shadows, screen-space ambient occlusion and height-aware haze you can see a long way through
- a procedural sky: gradient, sun, drifting clouds, stars at night
- a standing rocket flame behind the missile: white-hot at the nozzle with shock diamonds, tapering through
  orange to a flickering red tip, longer on afterburner, and visible against bright sand and snow
- an explosion you watch from a distance: on impact the camera pulls back and up, and the blast runs
  from a white flash through a yellow fireball to red fire inside black smoke, then a rising smoke
  column over a ring of dust (spray and a water column at sea, a bare fireball in the air)
- wreckage that fits what was hit (`render/models_wreckage.py`): a burn mark under a ruin in the
  material of the building, a charred hulk for a vehicle, blackened tanks at a fuel dump, a listing
  ship, each with a fire that catches as the fireball clears
- buildings assembled from real parts (`render/building_parts.py`, `render/models_buildings.py`):
  rows of framed windows, doors and steps, footings, overhanging pitched roofs with wall-coloured
  gables, chimneys, lean-tos, loading docks, sandbags, crates and drums
- land under everything that needs it: on the sea theatres (Atlantic, fjords, Pacific) a depot, fuel
  dump, flak gun, searchlight or lone tree stands on its own islet (grey rock, dark fjord stone or a
  pale sandbar), while ships and U-boat pens sit in the water
- soft additive particles for flak and searchlight beams, and exhaust smoke that spreads and thins
- a twin-engined bomber for the drop (`render/models_bomber.py`): tapered wings, turning propellers,
  a glazed nose, twin fins and a rack under the belly that the missile hangs from. During the
  countdown the camera sits off the wing and below, with the whole bomber in view; on release the
  missile falls away, the bomber climbs off to the left and the camera swings round behind the
  missile as its motor lights (`scenes/release.py`). The 2D renderer keeps the chase view
- a 3D model for each of the six missiles (`render/models_missiles.py`), told apart from behind by
  their fins, wings, girth and colour, and a ring of smaller bursts when a cluster goes off
- the defences (`render/models_threats.py`): sandbagged machine-gun nests and wheeled rocket launchers
  that turn to face the missile, and rockets drawn as a dart behind a glowing motor with a smoke trail
- an HDR pipeline: bloom, ACES tone mapping, a colour grade per theatre, speed streaks at the
  screen edge, FXAA anti-aliasing, vignette and grain; the pygame HUD is composited on top at
  full window resolution

Performance: a Retina window has four times the pixels of its size in points, and the ground and
lighting shaders are paid per pixel. The world is therefore drawn at up to 900 lines and scaled up
to the window by the final pass, while the HUD stays at full window resolution. A frame pacer
(`gpu/pacing.py`) watches for frames that miss a screen refresh and steps down through 760, 640 and
540 lines until they stop, then wins the lines back after thirty clean seconds. A window too
small to show a step skips it. If even 540 lines
leaves the frames just as late, resolution is not the cause, so it returns to the full picture and
holds for ten minutes. On an M1 MacBook Air the GPU needs about 8 ms for a frame at 900 lines,
and about 1 ms more on levels with water for the mirror image.
On battery in Low Power Mode the same machine holds 60 frames a second for the first ten to
thirty seconds of play, then settles at roughly 54 at every resolution from 540 to 1080 lines,
which points at power management rather than the renderer; it has not been measured on mains
power. `--no-gpu` selects the old 2D renderer, and `--fps` shows
the frame rate.

- Replaying a sortie you have already beaten still banks a quarter of its points.

## Structure

```
thunderbolt/
  app.py          scene stack, fixed-timestep loop (run to the end, or one frame per call)
  web_main.py     browser entry: page-address options, saves kept in browser storage
  config.py       every tunable constant and the base missile stats
  scenes/         title, campaign map, level select, briefing, armoury, play, release view, debrief,
                  hangar, pause
  render/         projector (pure math), chase camera, mesh primitives and 3D models,
                  plus the 2D fallback (sky, ground, billboards, particles, effects)
  gpu/            wgpu renderer: device/surface setup, pipelines, WGSL shaders, render targets,
                  terrain, land-use map, scenery, biomes, lighting, shadow cascades, frame pacing;
                  api.py picks wgpu or, in a browser, webgpu_bridge.py and web_presenter.py
  world/          missile physics and health, abilities, targets, hazards, gunfire, rockets,
                  collision, scoring, level schema
  data/           campaigns and story, difficulty curves, generator, threat placement,
                  boss levels, upgrades, missile types, abilities
  ui/             HUD, widgets, text, stat bars, model pictures
assets/
  MANIFEST.json   every sprite the game wants, with its size
  sprites/        drop PNGs here (see below); missing ones use procedural placeholders
web/
  index.html      the page: two stacked canvases (HUD and 3D world) and a loading screen
  boot.js         loads Python, asks the browser for a GPU, calls the game once per frame
tools/
  pilot.py        bot pilot with human limits
  playtest.py     headless campaign play-test
  build_web.py    writes dist/web/ and dist/thunderbolt-web.zip
tests/            pytest, runs headless
```

Levels 1-9 of each campaign are generated deterministically (seed `1000 + level`) from the
campaign template and the curves in `data/curves.py`. Level 10 of each campaign is a
hand-authored boss in `data/bosses.py`.

## Tests

```bash
.venv/bin/python -m pytest
```

### Bot play-test

A bot pilot with human limits (reaction time, on/off keys, misjudged distances) can fly every
sortie headlessly, buying upgrades between sorties like a new player. It breaks away from rockets
when the HUD cue would tell a person to, and not before. It never uses a missile's ability, so every
level it wins can be won without one. Use it after changing
physics, hazards or level generation to check that every level is still beatable:

```bash
.venv/bin/python -m tools.playtest --levels 1-100 --attempts 4
```

```bash
.venv/bin/python -m tools.playtest --levels 71-80 --attempts 6 --kit tank=4,control=3,casing=2
```

`--missile KEY` (`standard`, `veteran`, `longbow`, `hammer`, `swarm`, `arrow`) flies the campaign with
that missile, taken up as soon as it unlocks:

```bash
.venv/bin/python -m tools.playtest --levels 1-100 --attempts 4 --missile arrow
```

## Sprites

The game ships with procedural placeholder art so it runs with no downloads. To use real
sprites, import PNGs into the manifest slots:

```bash
.venv/bin/python tools/import_sprites.py --list
.venv/bin/python tools/import_sprites.py truck ~/Downloads/kenney_tanks/PNG/Default/tank_green.png
```

Suggested CC0 sources from kenney.nl: Tanks, Pixel Shmup (planes, explosions), Ship Pack,
Topdown Shooter and Isometric Buildings (structures), Particle Pack, Kenney Fonts. Put a TTF at
`assets/fonts/thunderbolt.ttf` to replace the default font. Save data lives in
`~/.thunderbolt/save.json` (override the folder with `THUNDERBOLT_SAVE_DIR`).

## Licence

MIT. See [LICENSE](LICENSE). Play it at https://palladian17.github.io/thunderbolt/ (on a laptop: it needs a keyboard).
