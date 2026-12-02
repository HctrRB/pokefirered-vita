# Web VPK Builder and externalized game data

Type: reference · Audience: developers · Status: current
Verified against: `main` (`0.1-test-release`, `PORT_EXTERNAL_ASSETS` + `release_audit.py --strict` + `test_web.py`)

How the port separates copyrighted game data from `eboot.bin` (`PORT_EXTERNAL_ASSETS`) so players
can build their own `pokefirered.vpk` directly in a browser without installing VitaSDK, vitaGL or
Python.

## Overview

The architecture splits the VPK into two parts:

1. **Clean engine payload (`FireRedVita-WebPayload.zip` + `web-manifest.json`):** compiled Vita
   runtime (`eboot.bin`), relocation tables (`.rel`), external asset index (`asset_index.bin`),
   stripped UI atlas (`ui_atlas_clean.bin`), LiveArea art, pure-Python builder package
   (`builder/pokefirered_vita_builder/`), and ROM-rebuilding recipes (`fireredvita.recipe`). Holds
   zero copyrighted ROM, art or audio bytes, enforced by `tools/vita_pak/release_audit.py`.
2. **ROM-reconstructed game data (`fireredvita.pak`, `voxel/`, `ui2/ui_atlas.bin`,
   `followers/followers.pak`):** rebuilt locally in the player's browser (or Python CLI) from a
   legitimately owned Pokémon FireRed `.gba` dump. The ROM never leaves the user's device.

## 1. Externalized game data (`PORT_EXTERNAL_ASSETS`)

When `PORT_EXTERNAL_ASSETS` is enabled in `CMakeLists.txt`, game data is kept out of `eboot.bin`:

- **Dual-link build:** `CMakeLists.txt` links a full-data reference ELF (`pokefirered_image`)
  alongside the shipping `pokefirered` ELF (linked with `vita/vita.lds.in`, where `.vita_gamedata`,
  scripts and songs are NOLOAD/BSS reservations).
- **Bundle extraction (`tools/vita_pak/`):**
  - `gen_gamedata_bundle.py`, `gen_script_bundle.py`, `gen_sound_bundle.py` extract the three
    data payloads and their ASLR relocation tables (`gamedata/gamedata.rel`, `scripts/scripts.rel`,
    `sound/songs.rel`).
  - `gen_map_data.py` extracts wait-free map layouts (`maps/layouts.bin`).
  - `gen_asset_table.py` builds `assets/asset_index.bin` mapping externalized `INCBIN` stubs to
    packed asset paths (filtering inactive `FIRERED`/`LEAFGREEN`/`REVISION` preprocessor branches).
  - `staging.py` and `pak.py` compute the 32-bit FNV-1a ABI digest (`engine/abi.bin`) and pack all
    game payloads and `data/` / `graphics/` files into `fireredvita.pak` (`VITA_PAK_MAGIC`).
- **Boot order (`MainThread_Boot` in `src/platform/vita/vita_main.c`):**
  `VitaPlatform_Init` -> `VitaData_Init` -> `VitaBundles_Init` -> `VitaMaps_Init` ->
  `VitaAssets_Init` run before `VitaExtras_Init`, `Ui_Init`, and `VitaReset_TakeBootSnapshot`.
- **`INCBIN` stub invariants (`include/platform/port_assets.h`, `src/platform/vita/vita_assets.c`):**
  Externalized `INCBIN` symbols in `eboot.bin` are small stubs. Code that indexes, advances
  pointers or checks sizes resolves through `Port_ResolveAssetPointer`,
  `Port_ResolveAssetPointerSized`, `Port_IsAssetStub`, or `Port_GetAssetSizeExact` (always called
  on the original stub pointer before pointer arithmetic):
  - `DmaCopyLarge_ResolveSrc` before block-loop DMA advances (`include/gba/macro.h`).
  - `LoadPalette` (`src/palette.c`, expanding `sizeof(u16)` stubs strictly via
    `Port_GetWholeStubAssetSize` at interior offset `0`) and `RequestDma3Copy` (`src/dma3_manager.c`).
  - `PortDoor_Get` (`src/field_door.c`): checks `Port_GetAssetSizeExact` and `Port_IsAssetStub` on
    `sPortDoor.gfx->tiles` before applying `sPortDoor.offset`.
  - `GetTextWindowPalette` (`src/text_window.c`), `BufferMenuWindowTiles` (`src/mon_markings.c`),
    `LoadSpriteGraphicsAndAllocateManager` (`src/slot_machine.c`), `SpindaSpot` (`src/pokemon.c`),
    and `CyclePalette` (`src/wireless_communication_status_screen.c`) resolve standalone `INCBIN`
    stubs before indexing or passing sub-palettes.

## 2. Clean payload packaging (`tools/vita_pak/`)

1. **`gen_recipe.py`:** decomposes every entry of `fireredvita.pak` into ROM copies, byte fills,
   record remaps, LZ77 decompressions and `VITAREL` pointer sites (`fireredvita.recipe`), auditing
   unexplained literals (`--max-game-literal 0`).
2. **`voxel_precompile.py`:** replaces `voxel/buildings.bin` (`VXB7`) and `voxel/relief.bin`
   (`VXL4`) references inside `fireredvita.recipe` with deterministic `EM3D` bytecode programs
   (`builder/pokefirered_vita_builder/precompiled.py`) that reconstruct every output byte-for-byte
   from ROM tilesets and palettes with zero non-ROM texels (`--max-own-texels 0`).
3. **`build_web_payload.py`:** strips the 67 GBA UI sprites from `assets/ui2/ui_atlas.bin` (`UIA3` v3)
   into `ui_atlas_clean.bin` (`strip_ui_atlas` in `builder/pokefirered_vita_builder/ui_atlas.py`),
   packages runtime binaries, recipes, LiveArea art, licences and `builder/pokefirered_vita_builder/`
   into `FireRedVita-WebPayload.zip`, and writes `web-manifest.json` (`webmanifest.py`).
4. **`release_audit.py`:** scans `FireRedVita-WebPayload.zip` against clean FireRed ROMs with
   exact sliding-window matching (`--web-payload --strict`), verifying manifest hashes, clean
   atlases, zero non-ROM texels and zero leaked ROM runs.

## 3. Browser VPK builder (`web/` and `builder/`)

The static site in `web/` runs completely client-side with zero backend:

| File | Role |
|---|---|
| `web/index.html`, `web/css/app.css`, `web/css/design-system.css` | Bilingual (`EN` / `ES`) responsive landing page, FireRed volcanic dark theme, header `.port-switch` selector linking `Emerald` (`https://hctrrb.github.io/pokeemerald-vita-3ds/`) and `FireRed` (`https://hctrrb.github.io/pokefirered-vita/`), 960x544 capture slots and VPK builder UI |
| `web/js/i18n.js` | English and Spanish UI strings kept in strict key parity (`builder/tests/test_web.py`), plus optional `?lang=` query parameter override for cross-port navigation |
| `web/js/rom-check.js` | Client-side ROM validation (size, header code, SHA-1 for `BPRE` / `BPRS`) and manual payload `readPayloadManifest` inspection |
| `web/js/app.js` | Syncs the live GitHub Release badge (`#release-panel`), updates cross-port header links with `?lang=` (`refreshPortLinks`), fetches `./web-manifest.json` and `./FireRedVita-WebPayload.zip` (with manual ZIP fallback), drives worker progress and triggers VPK download |
| `web/js/builder-worker.js` | Dedicated Web Worker: loads Pyodide + `lzma`, verifies every payload entry against `web-manifest.json`, prefetches pinned HGSS follower sprites over HTTPS with SHA-256 checks, and runs `pokefirered_vita_builder.web.run_web_build` |
| `builder/pokefirered_vita_builder/` | Pure-Python builder (`web.py`, `build.py`, `recipe.py`, `precompiled.py`, `pak.py`, `ui_atlas.py`, `vtree.py`, `followers.py`, `webmanifest.py`, `rom.py`) |
| `tools/vita_pak/serve_web.py` | Local development server exposing `web/` alongside `dist/web-manifest.json` and `dist/FireRedVita-WebPayload.zip` on one origin |
| `builder/tests/test_web.py` | Unit, frontend i18n/CSS contract, LiveArea PNG and EN/ES native-VPK parity tests |

## 4. GitHub Pages deployment (`.github/workflows/pages.yml`)

`.github/workflows/pages.yml` stages `web/` into `_site/`, resolves the latest published
non-draft, non-prerelease GitHub Release carrying both `FireRedVita-WebPayload.zip` and
`web-manifest.json` (preferring `/releases/latest` and falling back to the newest release by
published timestamp, or an explicit manual dispatch release tag), validates every file hash
against `web-manifest.json`, and publishes `_site/` to GitHub Pages automatically on `push` to
`main` and on `release` events (`published` / `edited` / `released`). `web/js/app.js` fetches
`web-manifest.json` and `FireRedVita-WebPayload.zip` with `no-store` caching and a versioned
query parameter so returning browsers always pull the newly released payload same-origin
without CORS redirects or stale HTTP cache mismatches.
