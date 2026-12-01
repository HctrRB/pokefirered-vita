"""Rebuild the minimal decomp file tree required by voxel generators from a GBA ROM.

Reconstructs data/layouts/*.bin, data/layouts/layouts.json, data/maps/*/map.json,
data/tilesets/, and minimal C headers (metatiles.h, headers.h,
metatile_behaviors.h). Adapted from Emerald 3DS vtree.py (CC BY-NC-SA 4.0).
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

from .errors import BuilderError
from .recipe import Recipe, build_entry

ROM_BASE = 0x08000000
BG_EVENT_SIGN_LAST = 4


def _rom_off(value: int) -> int:
    return value - ROM_BASE if value >= ROM_BASE else value


def _ptr(rom: bytes, off: int) -> int | None:
    value = struct.unpack_from("<I", rom, off)[0]
    if value == 0:
        return None
    if not ROM_BASE <= value < ROM_BASE + len(rom):
        raise BuilderError(f"The ROM does not have the expected structure (bad pointer at {off:#x}).")
    return value - ROM_BASE


def read_layout(rom: bytes, off: int, tilesets: dict[int, str]) -> dict:
    """Decode one struct MapLayout at `off` in `rom`."""
    width, height = struct.unpack_from("<ii", rom, off)
    primary = _ptr(rom, off + 16)
    secondary = _ptr(rom, off + 20)
    return {
        "width": width,
        "height": height,
        "primary_tileset": tilesets.get(primary, "NULL") if primary is not None else "NULL",
        "secondary_tileset": tilesets.get(secondary, "NULL") if secondary is not None else "NULL",
    }


def read_map(rom: bytes, off: int, meta: dict) -> dict:
    """Decode one struct MapHeader (layout, map_type, warps, signs, connections)."""
    events = _ptr(rom, off + 4)
    connections = _ptr(rom, off + 12)
    layout_id = struct.unpack_from("<H", rom, off + 0x12)[0]
    map_type = rom[off + 0x17]
    layouts = meta["layouts"]
    maps_by_group = {(m["group"], m["num"]): m["id"] for m in meta["maps"]}
    out = {
        "layout": layouts[layout_id - 1]["id"] if 0 < layout_id <= len(layouts) else "LAYOUT_NONE",
        "map_type": meta["map_types"].get(str(map_type), "MAP_TYPE_NONE"),
        "warp_events": [],
        "bg_events": [],
        "connections": [],
    }
    if events is not None:
        warp_count = rom[events + 1]
        warps = _ptr(rom, events + 8)
        if warps is not None:
            for i in range(warp_count):
                x, y, elevation, warp_id, num, group = struct.unpack_from("<hhBBBB", rom, warps + i * 8)
                out["warp_events"].append(
                    {
                        "x": x,
                        "y": y,
                        "elevation": elevation,
                        "dest_map": maps_by_group.get((group, num), "MAP_NONE"),
                        "dest_warp_id": warp_id,
                    }
                )
        bg_count = rom[events + 3]
        bgs = _ptr(rom, events + 16)
        if bgs is not None:
            for i in range(bg_count):
                x, y, elevation, kind = struct.unpack_from("<HHBB", rom, bgs + i * 12)
                if kind <= BG_EVENT_SIGN_LAST:
                    out["bg_events"].append({"type": "sign", "x": x, "y": y, "elevation": elevation})
    if connections is not None:
        count = struct.unpack_from("<i", rom, connections)[0]
        table = _ptr(rom, connections + 4)
        if table is not None:
            for i in range(count):
                direction, offset, group, num = struct.unpack_from("<B3xiBB2x", rom, table + i * 12)
                out["connections"].append(
                    {
                        "map": maps_by_group.get((group, num), "MAP_NONE"),
                        "offset": offset,
                        "direction": meta["connection_directions"].get(str(direction), str(direction)),
                    }
                )
    return out


def build_tree(rom: bytes, recipe: Recipe, root: Path, progress=None) -> None:
    """Materialize every input file and map/layout JSON into `root`."""
    meta = recipe.vtree
    if not meta or not recipe.inputs:
        raise BuilderError("This release's recipe does not describe the voxel inputs.")
    total = len(recipe.inputs)
    made: set[Path] = set()
    for i, entry in enumerate(recipe.inputs):
        data = build_entry(entry, rom, recipe.literals, recipe.bitmaps)
        dst = root / entry["path"]
        if dst.parent not in made:
            dst.parent.mkdir(parents=True, exist_ok=True)
            made.add(dst.parent)
        dst.write_bytes(data)
        if progress and (i % 50 == 0 or i + 1 == total):
            progress((i + 1) / max(1, total))

    tilesets_by_off = {_rom_off(off): name for name, off in meta["tilesets"].items()}
    layouts_out = []
    for entry in meta["layouts"]:
        item = {"id": entry["id"]} if "id" in entry else {}
        if "name" in entry and entry.get("rom") is not None:
            item["name"] = entry["name"]
            item.update(read_layout(rom, _rom_off(entry["rom"]), tilesets_by_off))
            item["border_filepath"] = entry["border_filepath"]
            item["blockdata_filepath"] = entry["blockdata_filepath"]
        layouts_out.append(item)
    layouts_file = root / "data" / "layouts" / "layouts.json"
    layouts_file.parent.mkdir(parents=True, exist_ok=True)
    layouts_file.write_text(
        json.dumps(
            {
                "layouts_table_label": meta.get("layouts_table_label", "gMapLayouts"),
                "layouts": layouts_out,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    for m in meta["maps"]:
        folder = m.get("folder") or m["name"]
        map_dir = root / "data" / "maps" / folder
        map_dir.mkdir(parents=True, exist_ok=True)
        (map_dir / "map.json").write_text(
            json.dumps({"id": m["id"], "name": m["name"], **read_map(rom, _rom_off(m["rom"]), meta)}, indent=2),
            encoding="utf-8",
        )

    tileset_dir = root / "src" / "data" / "tilesets"
    tileset_dir.mkdir(parents=True, exist_ok=True)
    (tileset_dir / "metatiles.h").write_text(
        "".join(f'const u16 {sym}[] = INCBIN_U16("{path}");\n' for sym, path in meta["metatiles_h"]),
        encoding="utf-8",
    )
    (tileset_dir / "headers.h").write_text(
        "".join(
            f"const struct Tileset {name} =\n{{\n    .metatiles = {mt},\n}};\n\n"
            for name, mt in meta["headers_h"]
        ),
        encoding="utf-8",
    )
    behaviors = meta.get("metatile_behaviors")
    if behaviors is None and isinstance(meta.get("behaviors"), dict):
        behaviors = [[name, val] for name, val in meta["behaviors"].items()]
    if not behaviors:
        raise BuilderError("This release's recipe does not name the metatile behaviours.")
    inc_dir = root / "include" / "constants"
    inc_dir.mkdir(parents=True, exist_ok=True)
    (inc_dir / "metatile_behaviors.h").write_text(
        "enum {\n" + "".join(f"    {name} = {val},\n" for name, val in behaviors) + "};\n",
        encoding="utf-8",
    )
    if progress:
        progress(1.0)
