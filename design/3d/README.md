# 3D: the dealership floor

Source for the floor tour on the marketing site: a showroom built in Blender from scripts, rendered offline and played back on the page as a scroll-scrubbed image sequence.

## Rebuild

Needs Blender 5.2 as a Python module (`pip install bpy==5.2.5`, Python 3.13) or the Blender app (`blender -b -P <script> -- <args>`).

```bash
python design/3d/fetch_assets.py
python design/3d/floor/build_scene.py --assets design/3d/assets --save design/3d/floor/floor.blend --screen design/3d/screens/inbox.png
python design/3d/floor/render.py --blend design/3d/floor/floor.blend --camera "CAM desk" --out design/3d/renders/desk.png --samples 128
```

`--screen` is a 16:9 screenshot of the Ondra inbox, shown on every monitor.

## Two stories

`--story people` (the default, 2026-11-28): Ondra answers at a reception counter by the door (no body: its call screen,
`screens/ondra-call.png`, rendered into the monitor) and routes the work to people. Thin Ondra-blue lines on the floor
draw themselves ahead of the camera from reception to Daniel (sales), to Maria (service) and into your office, and a
ring lights up where each arrives. Other desks are empty with their screens on.

The people are licensed Renderpeople scans, kept off the repo in `~/Desktop/models` and passed with `--people`
(`load_scans` in `build_scene.py`). Posed scans load as they are; rigged, standing ones (Renderpeople "rigged", A-pose)
are seated by `floor/sit.py`: hips onto the cushion, shoes flat on the floor, hands on the keyboard, a slight lean to
the screen, then the pose is baked into the mesh. `people.example.json` shows the `people.json` that maps files to
seats. Today: Eric is Daniel (Sales, typing) and also the owner (reaching for the desk phone, `"pose": "phone"`), and
Carla is Maria (Service, typing). Never commit the scans or their textures.

`--story glass`: the earlier walk, a frosted-glass agent at every desk.

## What's in the scene

- **The agents** are frosted-glass human forms with a faint AI-blue rim (`floor/agent.py`). The body is the MakeHuman base mesh, rigged on its own joint helpers and posed seated at the keyboard. Gender-neutral and faceless on purpose: they are not people, and not robots.
- **Room:** polished concrete, walnut slat walls with warm uplights, a glass curtain wall onto the night city, sodium-amber pendants, linear ceiling lights.
- **Owner's office** at the end of the aisle: empty, with a red light on the desk phone. VIPs ring you, not the AI.
- **Cars:** stand-ins by default. With `--cars <folder of .blend files>` the four Blend Swap models above are loaded instead (`floor/cars.py`). Three of them are not cleared for commercial use; see `docs/DECISIONS.md` before publishing any frame.

## Licences

| Asset | Source | Licence |
|---|---|---|
| Textures, HDRI, plants, desk lamp | Poly Haven | CC0 |
| Human base mesh | MakeHuman (`makehuman/data/3dobjs/base.obj`) | CC0 |
| Daniel and Maria (Eric, Carla) | Renderpeople rigged scans (local files, not in the repo) | Renderpeople licence: render use only, never redistribute the files |
| 1968 Mustang GT Fastback | Blend Swap #82339 (local file) | CC0 |
| Audi A8 2010 | Blend Swap #13745 by 50Groszy (local file) | CC-BY-SA 3.0, but the author's readme says no commercial use. Not cleared |
| BMW M4 F82 | Blend Swap #81957 (local file) | CC-BY 3.0, marked Fan Art: no commercial use. Not cleared |
| Lamborghini Urus 2019 | Blend Swap #92440 (local file) | CC-BY-NC 3.0. Not cleared |
| Car Concept (stand-in) | Khronos glTF-Sample-Assets | CC-BY 4.0: credit "Car Concept by Eric Chadwick, Khronos Group, CC-BY 4.0" if it ships; logos excluded |

## Before launch

- **Cars:** four Blend Swap models are in use and shipped (see `docs/DECISIONS.md`, 2026-11-25, for the licence risk the founder accepted). If an author objects, swap in the Mustang or a licensed model (CGTrader, TurboSquid, BlenderKit) and re-render.
- **Final renders** are much faster on a GPU. CPU here takes about 3 minutes per 1280px frame at 96 samples. See `LAPTOP.md` for rendering on your own machine.

## After a re-render

Copying new frames into `apps/site/public/walk` and `walk-portrait`? Bump `WALK_VERSION` in `apps/site/lib/config.ts`
(today's date). The frames keep their names and browsers cache them for hours, so without it visitors keep seeing the
old walk.
