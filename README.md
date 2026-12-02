# Pokémon FireRed Vita

> [!IMPORTANT]
> **Build your own VPK directly in the browser — no toolchain or setup required:**
> **[Launch the Web VPK Builder → https://hctrrb.github.io/pokefirered-vita/](https://hctrrb.github.io/pokefirered-vita/)**
>
> Supports **English (`BPRE`)** and **Spanish (`BPRS`)** dumps of **your own Pokémon FireRed cartridge**. Everything runs **100% locally in your browser** (WebAssembly) — your ROM never leaves your device.

> **Early Alpha (v0.1) — work in progress.** This port is in active development and hardware testing.
> Expect bugs, visual glitches, and unfinished edge cases. Please report every issue you run into!

Unofficial native PS Vita port of Pokémon FireRed (v1.1 / `REVISION=1`), built from the
[pret/pokefirered](https://github.com/pret/pokefirered) decompilation. It is not an emulator:
the game's C code is compiled directly for the Vita's ARM CPU, while a multicore platform layer
emulates the GBA hardware, drives a 3D voxel + HD-2D renderer with vitaGL, and presents a native
960×544 16:9 touch interface.

On top of the decompilation, the project combines the Kanto gameplay patches and 3D world/room
generators of [Pokemon-FireRed-3DS](https://github.com/NachoGonzalez2001/Pokemon-FireRed-3DS) with
the multicore Vita engine, 5-target HD-2D pipeline, native 16:9 Stitch UI, and `PORT_EXTERNAL_ASSETS`
Web VPK Builder architecture from [pokeemerald-vita-3ds](https://github.com/HctrRB/pokeemerald-vita-3ds)
(originally built on [Emerald 3DS](https://github.com/ZallaxDev/emerald-3ds) and
[pokeemerald-multiplatform](https://github.com/gradenGnostic/pokeemerald-multiplatform), with an
optional **HD-2D** visual mode inspired by
[Bravely Emerald](https://github.com/marcoscodas/bravely-emerald)):

- a 3D Kanto & Sevii voxel overworld and walkable 3D interior rooms built live from the game's
  maps, with sun, shadows, day/night cycle, lit windows, Kanto street lamps, weather, water
  reflections, and an optional **HD-2D** post-processing mode (`OFF` / `ON`, where `ON` is the full
  5-target HIGH pipeline);
- 3D battles on a stage picked from the map around the player, with **48 Mega Evolutions**
  (including *Legends: Z-A* forms), Physical/Special move split, and Renewed Trainer Teams;
- a complete native 960×544 16:9 touch interface over the 3D world replacing the GBA menus, boxes,
  9-habitat Pokédex, 4-region Kanto/Sevii maps, Mart, and battle HUD, with six menu themes (authentic
  FireRed **GBA** skin as default, plus **RED**, **EMERALD**, **CRYSTAL**, **TROPICAL**, and **ROYAL**);
- HGSS follower Pokémon (419 sprites), visible wild Pokémon in the overworld (260 wild species, full
  386 National Dex completable solo), Kanto/Sevii 3D Fly, and optional QoL extras.

The full list is under [Features](#features).

> **AI-assisted project.** The code, build scripts, and documentation were written with AI coding
> assistants (Claude Code by Anthropic and Gemini) under the supervision of HctrRB, who sets the
> direction, reviews the changes, and tests the builds on a real PS Vita.

> **Legal notice.** Pokémon and Pokémon FireRed are © Nintendo, Creatures Inc., and GAME FREAK inc.
> This project is not affiliated with or endorsed by them. This repository does not contain the
> game's graphics, sounds, or binary data, nor any ROM: you build your own VPK from a dump of
> **your own cartridge** either directly in the browser with the
> [Web VPK Builder](https://hctrrb.github.io/pokefirered-vita/) (100% client-side, nothing uploaded)
> or from source on Windows ([docs/guides/BUILD_YOUR_OWN.md](docs/guides/BUILD_YOUR_OWN.md)). Like every
> decompilation, the tree still holds the game's code and text in decompiled form. A built VPK
> contains Nintendo's data: **do not distribute builds**.

## Screenshots

### Visual modes: 3D HD-2D · 3D Voxel · Classic 2D

| 3D HD-2D | 3D Voxel | Classic 2D |
|---|---|---|
| ![3D HD-2D](web/assets/web/captures/01-mode-3d-hd2d.jpg) | ![3D Voxel](web/assets/web/captures/02-mode-3d-normal.jpg) | ![Classic 2D](web/assets/web/captures/03-mode-2d-classic.jpg) |

### Day/Night & 3D Battles

| Pewter City at Night | 3D Wild Battle (Night) |
|---|---|
| ![Pewter City at Night](web/assets/web/captures/04-world-pewter-night.jpg) | ![3D Wild Battle](web/assets/web/captures/05-world-3d-battle.jpg) |

### Native 960×544 touch UI

| START Hub & Party | Bag & Pockets |
|---|---|
| ![START Hub](web/assets/web/captures/06-ui-hub-pewter.jpg) | ![Bag](web/assets/web/captures/07-ui-bag-pockets.jpg) |

## Features

### 3D world & HD-2D

- Kanto & Sevii voxel overworld built live from the game's 640-metatile / 7-palette maps, plus 3D
  interior rooms (`voxel_room.c`) with walkable furniture and tabletop Poké Balls in Oak's Lab.
- Day/night cycle with lit windows, Kanto street lamps and cave lanterns, weather, water
  reflections, 3D buildings, trees, and 30 or 60 FPS (`OPTIONS > GRAPHICS`), plus classic 16:9 2D
  mode.
- **HD-2D mode** (`OPTIONS > GRAPHICS`, `OFF` / `ON`, where `ON` runs the full 5-target HIGH
  pipeline, independent of framerate): tilt-shift depth of field (half-res packed composite + `16×9`
  vertex vignette grid), bloom and light emitters, split-tone colour grading, point lights, dynamic
  sun/moon light shafts, forest fireflies, foliage sway, 16×16 Sobel tile relief, soft contact
  shadows, HD-2D rain, and adjustable camera angle (including 25°).
- 3D battles on a half-res (`480×272`) stage picked from the surrounding map, plus interactive Kanto
  & Sevii 3D Fly.
- Visible wild Pokémon in the overworld (260 wild species, configurable density and encounter rate)
  with extended sprite palettes, plus 419 HGSS follower Pokémon.

### Native 960×544 16:9 interface

Drawn natively at 960×544 over the 3D world. Every screen works with buttons and touch (first tap
selects, a second tap on the selection confirms):

- **START Hub & menus**: 9-habitat Kanto / National Pokédex (list, entry, cry, size, area, and
  post-catch Dex card), Party & 3-page Summary (stats, IV/EV, moves, reorder, field moves),
  5-pocket Bag + TM Case + Berry Pouch + Berry Crush picker, 4-region Kanto / Sevii Town & Fly Map,
  Kanto Trainer Card (badges, front/back, stickers), Nuzlocke tracker, 6-tab Options, and Save.
- **PCs & shops**: Bill's PC 14-box storage (withdraw, deposit, move Pokémon/items, summary,
  release, marks, jump to box, wallpapers, box names, `SELECT` quick cursor), Player's PC (item
  storage, mailbox, mail reader on FireRed stationery), and Poké Mart (buy/sell).
- **Scripts & scenes**: Naming keyboard (player, rival, Pokémon, boxes), Easy Chat, Choose-a-Pokémon
  (tutors, Day Care, minigames), Forget Move & Two Island Move Maniac, plus overworld dialogue
  mirrors, YES/NO, choice lists, money/coins boxes, zone signs, and Oak's Lab starter preview card.
- **Battle**: Native 960×544 HUD with health plates, party balls, Physical/Special/Status move split
  icons, **Mega Evolution** Key Stone (`SELECT`), targets, Battle Party, Battle Bag, level-up stats,
  and Safari Zone plate.
- **Menu themes** (`OPTIONS > GENERAL > MENU COLOR`): `GBA` (FireRed default), `RED`, `EMERALD`,
  `CRYSTAL`, `TROPICAL`, and `ROYAL`.

### Languages

- **English** (default) and **Spanish** (*Pokémon Edición Rojo Fuego*). One build = one language:
  a Spanish build takes the whole game text, the text-bearing graphics and the Easy Chat order from
  **your own** Spanish cartridge, and translates the native interface. No game text is stored in
  this repository. How to build it: [docs/guides/BUILD_YOUR_OWN.md](docs/guides/BUILD_YOUR_OWN.md#spanish-version);
  adding another language: [docs/guides/ADDING_A_LANGUAGE.md](docs/guides/ADDING_A_LANGUAGE.md).

### Extras & multicore architecture

- Physical/Special move split, 48 Mega Evolutions, complete 386 National Dex solo (Lv. 40 trade
  evolutions), Renewed Trainer Teams, reusable TMs, field HM shortcuts, EXP Share & EXP on catch,
  shiny odds / encounter rate sliders, 3 save slots, and button remapping.
- Strict Core 0 / Core 1 / Core 2 separation (`AgbMain` isolated on Core 1, Core 2 parallel GBA PPU
  with NEON + chunk/I/O workers, Core 0 presentation + 5-target HD-2D), verified at build time by
  `tools/core_boundary/check_core_boundary.py`.
- Externalized game-data split (`PORT_EXTERNAL_ASSETS`): copyrightable ROM assets live in
  `fireredvita.pak` reconstructed locally from your own cartridge, while `eboot.bin` stays clean for
  the browser-based Web VPK Builder (`EN` + `ES`).

## Status

> **Early Alpha (v0.1) — active hardware testing.** Expect bugs, visual quirks, and screens or
> transitions that still need verification on real PS Vita hardware. If you find an issue, please
> [open an issue](../../issues/new/choose) with the bug report template: what you did, what
> happened, and the log files from `ux0:data/FRVITA/`.

- **What is live in v0.1 (Early Alpha):**
  - Clean-room **Web VPK Builder** (`EN` `BPRE` + `ES` `BPRS`) verified by `release_audit.py --strict`
    and byte-for-byte parity tests against native VPKs.
  - Complete Stage 2 native 960×544 16:9 UI suite (`src/platform/ui/`), 6 themes (`GBA` FireRed
    default), Mega Evolution battle HUD, Help System (`L`/`R`), Quest Log playback, Fame Checker,
    Teachy TV, Bill's PC, and Player's PC.
  - 5-target **HD-2D** (`OFF` / `ON`, `ON = HIGH`) post-processing pipeline with banded shaft LUTs
    and bloom, packed half-resolution composite, `16×9` vignette grid, and half-res 3D battles.
- **Hardware validation in progress:** Full end-to-end playthrough testing on real PS Vita hardware
  across Kanto, Sevii Islands, 3D rooms, battles, and UI flows is actively underway.
- **Vita3K note:** Vita3K shows a black screen with vitaGL in this port; test on real PS Vita
  hardware.
- **Clocks:** The port sets CPU 444 MHz and GPU 222 MHz at boot (`VitaPlatform_Init`). Disable
  external overclock plugins that conflict with clock management.

## Repository layout

```text
web/, builder/                       browser Web VPK Builder (Pyodide WASM + pure-Python packer)
build_all.bat/.ps1/.sh               one step from your dump to FireRedVita.vpk
CMakeLists.txt, build_vita.ps1/.sh   Vita dual-link build (pokefirered_image + NOLOAD eboot.bin + fireredvita.pak)
make_tools.mk, *_rules.mk, vita/     host tools, asset rules, NOLOAD linker script, neutral LiveArea art
src/, include/, asm/, data/,         pokefirered decompilation (game code and text data;
constants/                           graphics/, sound/ and data binaries come from fetch_assets)
fetch_assets.sh/.ps1, tools/assets/  game files download (checks your ROM, then the manifest)
src/platform/                        GBA hardware emulation, parallel scanline PPU, widescreen
src/platform/voxel/                  3D Kanto/Sevii voxel world, 3D rooms, and 5-target HD-2D shaders
src/platform/ui/                     native 960x544 16:9 touch UI (screens, battle HUD, themes)
src/platform/vita/                   Vita-specific layer (GameFrame, VitaPak/Assets, controls, extras, saves)
assets/                              port data packed into the VPK (voxel models, stripped/full UI atlas)
tools/                               pret host tools, UI atlas & locale builders (tools/ui2, tools/locales),
                                     external pak/recipe & web payload tools (tools/vita_pak),
                                     build checks (tools/core_boundary, tools/doc_check)
docs/                                documentation: guides (docs/guides) and reference (docs/reference)
```

## Build your own VPK

No prebuilt VPKs are distributed: you make your own from your Pokémon FireRed cartridge using either
method below.

### Option A — Web VPK Builder (recommended, no install required)

1. Open **[https://hctrrb.github.io/pokefirered-vita/](https://hctrrb.github.io/pokefirered-vita/)** in
   a modern desktop or mobile browser.
2. Drop a clean 16 MB dump of your own **English (`BPRE`)** or **Spanish (`BPRS`)** Pokémon FireRed
   cartridge (`.gba` or `.zip`). Everything runs locally in your browser via WebAssembly — nothing is
   uploaded.
3. Wait for Pyodide to build `pokefirered.vpk` (with optional HGSS followers) and install it on your
   PS Vita via VitaShell (*Enable unsafe homebrew* on in HENkaku settings).

### Option B — Build from source (Windows)

Full guide, with every command and common errors:
[docs/guides/BUILD_YOUR_OWN.md](docs/guides/BUILD_YOUR_OWN.md) (en español:
[docs/guides/BUILD_YOUR_OWN.es.md](docs/guides/BUILD_YOUR_OWN.es.md)).

You need a Windows 10/11 PC, your Pokémon FireRed dump (`.gba`, 16 MB), and a PS Vita with HENkaku
or Ensō. Nothing else has to be installed by hand:

1. **Get the repository** (`git clone`, or *Code > Download ZIP*) into a folder with no spaces or
   accents in its path and not synced by OneDrive, e.g. `C:\FireRed\pokefirered-vita`.
2. **Double-click `build_all.bat`** in that folder and choose your `.gba` in the window it opens
   (or run `powershell.exe -ExecutionPolicy Bypass -File .\build_all.ps1 -Rom <file>`). It installs
   what is missing ([MSYS2](https://www.msys2.org) in `C:\msys64`, its packages,
   [VitaSDK](https://vitasdk.org) with vitaGL and SDL2), checks your dump, downloads the game files
   from [pret/pokefirered](https://github.com/pret/pokefirered) verified against
   [tools/assets/manifest.txt](tools/assets/manifest.txt) (nothing is copied from the ROM), builds
   the host tools, converts assets, generates `assets/ui2/ui_atlas.bin`, and packages
   `FireRedVita.vpk`.
3. **Install `FireRedVita.vpk`** with VitaShell (*Enable unsafe homebrew* on in HENkaku settings).
   The game appears as **FireRed Vita** (title ID `PKFR00001`); saves and settings live in
   `ux0:data/FRVITA/`.

Do not share the VPK or the downloaded files: they contain Nintendo's game data.

## Controls

| Button | Action |
|---|---|
| Cross / Circle | A / B |
| D-pad or left stick | Move |
| L / R | L / R (Help System in field / tabs in UI) |
| START | Open or close the touch menu (field) |
| SELECT | Registered item (field) / Mega Evolution (battle) |
| Triangle | Fast forward |
| Square | Options |
| Touch | Menus, PC, Map, Battle action deck |

Buttons can be remapped in Options. Settings and saves live in `ux0:data/FRVITA/`
(see [docs/reference/RUNTIME_FILES.md](docs/reference/RUNTIME_FILES.md)).

## Documentation

| Document | Covers |
|---|---|
| [docs/guides/BUILD_YOUR_OWN.md](docs/guides/BUILD_YOUR_OWN.md) ([español](docs/guides/BUILD_YOUR_OWN.es.md)) | Make your own VPK from your cartridge, step by step |
| [docs/guides/BUILD.md](docs/guides/BUILD.md) | Toolchain, build steps, CMake options, build-time checks, installing |
| [docs/guides/ADDING_A_LANGUAGE.md](docs/guides/ADDING_A_LANGUAGE.md) | Languages: interface catalog, game text from an official ROM, layout patches |
| [docs/guides/DEBUGGING.md](docs/guides/DEBUGGING.md) | Logs, per-frame telemetry, thread violations, crash dumps |
| [docs/README.md](docs/README.md) | Index of the technical documentation |
| [docs/reference/ARCHITECTURE.md](docs/reference/ARCHITECTURE.md) | Game side and platform side, boot, frame loop, FireRed specifics |
| [docs/reference/THREADS.md](docs/reference/THREADS.md) | Cores, pacing, `GameFrame`, data ownership |
| [docs/reference/RENDERING.md](docs/reference/RENDERING.md) | Presentation paths, voxel passes, GBA overlay, GPU rules |
| [docs/reference/VITA_UI.md](docs/reference/VITA_UI.md) | Native 960×544 16:9 touch user interface |
| [docs/reference/VOXEL_ENGINE.md](docs/reference/VOXEL_ENGINE.md) | Kanto/Sevii 3D voxel overworld, 3D rooms, and HD-2D pipeline |
| [docs/reference/SCENES_16_9.md](docs/reference/SCENES_16_9.md) | How GBA scenes fill 16:9 and Group A 816×544 scenes |
| [docs/reference/ASSETS.md](docs/reference/ASSETS.md) | Where every data file comes from, `PORT_EXTERNAL_ASSETS`, and how `fireredvita.pak` is built |
| [docs/reference/RUNTIME_FILES.md](docs/reference/RUNTIME_FILES.md) | Files the game reads and writes on the memory card |
| [docs/reference/WEB_BUILDER.md](docs/reference/WEB_BUILDER.md) | Clean `FireRedVita-WebPayload.zip`, ROM recipes, and Pyodide browser VPK builder |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Code standards and workflow |
| [NOTICE.md](NOTICE.md) | Licences of the ported code and full third-party credits |

## Credits

- **pret** and contributors: the [pokefirered](https://github.com/pret/pokefirered) decompilation
  and its host tools (`preproc`, `gbagfx`, `aif2pcm`, `mid2agb`, `mapjson`, `jsonproc`, `scaninc`,
  `ramscrgen`, `rsfont`, `wav2agb`, `bin2c`, `gbafix`).
- **NachoGonzalez2001**: [Pokemon-FireRed-3DS](https://github.com/NachoGonzalez2001/Pokemon-FireRed-3DS),
  the source of the FireRed gameplay hooks and patches (Mega Evolution, Physical/Special move split,
  renewed & visible wild Pokémon, QoL extras), Mega Evolution item/FX data, and Kanto 3D voxel
  room/world generators.
- **Zallax** and the **Emerald 3DS** contributors:
  [Emerald 3DS](https://github.com/ZallaxDev/emerald-3ds) and
  [pokeemerald-3Ds-dualscreen](https://github.com/ZallaxDev/pokeemerald-3Ds-dualscreen), the 3D
  voxel overworld, lighting, 3D battles, 3D Fly, day/night, followers, and UI layout foundations.
- **marcoscodas**: [Bravely Emerald](https://github.com/marcoscodas/bravely-emerald), visual
  design and shader reference for the HD-2D post-processing mode, point lights, light shafts,
  foliage sway, tile relief, 25° camera tilt, and 3D Pokécenter heal balls.
- **gradenGnostic** and contributors:
  [pokeemerald-multiplatform](https://github.com/gradenGnostic/pokeemerald-multiplatform), the SDL2
  GBA hardware emulation layer, fast scanline PPU, and original voxel renderer foundation.
- **MinZe25**: [pokeemerald-rogue-vita](https://github.com/MinZe25/pokeemerald-rogue-vita),
  reference for low-level PS Vita techniques (boot-snapshot reset, link padding, DC-blocking audio
  filter, and renderer optimizations).
- **PokéCommunity DS-Style 64×64 sprite contributors**:
  [Gen VI DS-Style 64×64 Resource](https://www.pokecommunity.com/threads/gen-vi-ds-style-64x64-pokemon-sprite-resource.314422/)
  (Chaos Rush, MrDollSteak, Spherical Ice, leparagon, Cynda, Sky High, aXl, Bozster, Zerudez,
  MilanesaCosmic, Quanyails, Wobblebuns, BlackWhiteRobin, The Cynical Poet, Criminon, Fridave,
  HeXeR, Layell) and
  [Gen VII+ DS-Style 64×64 Repository](https://www.pokecommunity.com/threads/ds-style-gen-vii-and-beyond-pok%C3%A9mon-sprite-repository-in-64x64.368703/)
  (Axel_CodeInfinity, Lykeron, leParagon, Red7246, Alxndre~, Cesare_Cbass) for the fan-made Mega
  Evolution battle sprites.
- **pret/pokeheartgold** and **abcboy101** (**Poké Corpus**): follower Pokémon overworld sprite
  and message groundwork.
- **Rinnegatamante** ([vitaGL](https://github.com/Rinnegatamante/vitaGL)), the **VitaSDK**,
  **SDL**, and **Vita3K** teams, and **Niels Lohmann** (`nlohmann/json`).
- **HctrRB**: [pokeemerald-vita-3ds](https://github.com/HctrRB/pokeemerald-vita-3ds) and
  `pokefirered-vita` project lead, PS Vita multicore/HD-2D/UI architecture, supervision, and hardware
  testing.

## Legal

- **Intellectual Property:** Pokémon, Pokémon FireRed, Poké Ball, Kanto, Sevii Islands, and all
  related names, characters, sprites, artwork, music, sound effects, and text are trademarks and
  copyrights of **Nintendo Co., Ltd.**, **Creatures Inc.**, and **GAME FREAK inc.** All rights
  belong to their respective owners. This is a strictly non-commercial, fan-made educational and
  preservation project with no affiliation with, sponsorship by, or endorsement from Nintendo,
  Creatures Inc., or GAME FREAK inc.
- **No Copyrighted Game Media or ROMs Distributed:** This repository does not include any ROM,
  BIOS, or Nintendo game graphics, audio, or binary data. `fetch_assets` validates a dump of the
  user's own legitimately owned Pokémon FireRed cartridge locally and downloads the upstream
  decompilation media files from `pret/pokefirered` verified against
  [tools/assets/manifest.txt](tools/assets/manifest.txt); those files remain the property of their
  respective rights holders. The decompiled source and script text in this repository originate
  from the public `pret/pokefirered` decompilation.
- **No Binary Distribution:** Compiled builds (`.vpk`, `eboot.bin`, `pokefirered` ELF) bundle
  game code and assets derived from the user's build step. Do not upload, distribute, mirror, or
  sell compiled builds. Use this project solely with a legitimately owned copy of Pokémon FireRed.
- **Code Licensing:** Code licences differ by origin: **MIT** ([LICENSE](LICENSE)) for the
  original PS Vita platform code, multicore `GameFrame` framework, HD-2D shaders, native 16:9 UI,
  `pokeemerald-multiplatform` layer, and `Pokemon-FireRed-3DS` port code; **CC BY-NC-SA 4.0**
  (non-commercial, attribution, share-alike) for files derived from `Emerald 3DS` v0.5.0+. Upstream
  decompilation code and third-party libraries retain their own terms; see [NOTICE.md](NOTICE.md)
  for the complete breakdown.
- **Disclaimer & Takedown:** This software is provided *"as is"*, without warranty of any kind,
  express or implied. Rights holders may request modifications or removal at any time by opening an
  issue on this repository.
