#!/usr/bin/env python3
"""Describe the decomp inputs read by the voxel generators.

Reads layout/map JSONs, tileset headers, 4bpp art, palettes, animations, and
constant headers so `pokeemerald_vita_builder.vtree.build_tree` can rebuild the
exact minimal tree from the player's ROM. Adapted from Emerald 3DS
vtree_manifest.py (CC BY-NC-SA 4.0).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

_DIR_MAP = {
    "CONNECTION_SOUTH": "down",
    "CONNECTION_NORTH": "up",
    "CONNECTION_WEST": "left",
    "CONNECTION_EAST": "right",
    "CONNECTION_DIVE": "dive",
    "CONNECTION_EMERGE": "emerge",
}

ANIM_FRAMES = (
    "data/tilesets/secondary/rustboro/anim/fountain/0.4bpp",
    "data/tilesets/secondary/rustboro/anim/fountain/1.4bpp",
    "data/tilesets/secondary/mauville_gym/anim/electric_gates/0.4bpp",
    "data/tilesets/secondary/mauville_gym/anim/electric_gates/1.4bpp",
)


def gba_symbols(nm_tool: str, elf: Path) -> dict[str, int]:
    """Read ROM-relative symbol offsets (`addr - 0x08000000`) from an ELF via nm."""
    out = subprocess.check_output([nm_tool, "--defined-only", str(elf)], text=True, errors="ignore")
    result: dict[str, int] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] not in result:
            addr = int(parts[0], 16)
            if 0x08000000 <= addr < 0x0A000000:
                result[parts[2]] = addr - 0x08000000
    return result


def binary_inputs(root: Path) -> list[str]:
    """Return the ordered deduplicated list of binary files needed by voxelgen."""
    files: list[str] = []
    layouts = json.loads((root / "data/layouts/layouts.json").read_text(encoding="utf-8"))["layouts"]
    for entry in layouts:
        for key in ("blockdata_filepath", "border_filepath"):
            if key in entry:
                files.append(entry[key])

    metatiles_text = (root / "src/data/tilesets/metatiles.h").read_text(encoding="utf-8")
    files += re.findall(r'INCBIN_U16\("([^"]+)"\)', metatiles_text)

    for kind in ("primary", "secondary"):
        tilesets_dir = root / "data/tilesets" / kind
        if not tilesets_dir.is_dir():
            continue
        for folder in sorted(tilesets_dir.iterdir()):
            if not folder.is_dir():
                continue
            rel = folder.relative_to(root).as_posix()
            if (folder / "tiles.4bpp").exists():
                files.append(f"{rel}/tiles.4bpp")
            for i in range(16):
                pal = folder / "palettes" / f"{i:02d}.gbapal"
                if pal.exists():
                    files.append(f"{rel}/palettes/{i:02d}.gbapal")

    files += [f for f in ANIM_FRAMES if (root / f).exists()]

    scene = root / "graphics/intro/scene_1"
    intro_candidates = [scene / "bg.4bpp"] + [scene / f"bg{i}_map.bin" for i in range(4)]
    files += [p.relative_to(root).as_posix() for p in intro_candidates if p.exists()]

    seen: set[str] = set()
    ordered: list[str] = []
    for rel in files:
        if rel not in seen:
            seen.add(rel)
            ordered.append(rel)
    return ordered


def connection_directions(root: Path) -> dict[str, str]:
    """Parse connection direction numeric IDs from include/constants/global.h."""
    text = (root / "include/constants/global.h").read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for macro, val_str in re.findall(r"#define\s+(CONNECTION_\w+)\s+(-?\d+)", text):
        if macro in _DIR_MAP:
            out[str(int(val_str))] = _DIR_MAP[macro]
    if len(out) < len(_DIR_MAP):
        raise ValueError("Missing CONNECTION_* constants in include/constants/global.h")
    return out


def metatile_behaviors(root: Path) -> list[list]:
    """Return `[name, value]` for each entry in metatile_behaviors.h (#define or enum)."""
    text = (root / "include/constants/metatile_behaviors.h").read_text(encoding="utf-8")
    if "{" not in text:
        return [
            [name, int(val, 0)]
            for name, val in re.findall(r"#define\s+(MB_\w+)\s+(0x[0-9a-fA-F]+|\d+)", text)
        ]
    body = text[text.index("{") + 1 : text.index("}")]
    out: list[list] = []
    value = 0
    for item in body.split(","):
        item = re.sub(r"//.*", "", item).strip()
        if not item:
            continue
        m = re.match(r"(\w+)\s*(?:=\s*(\w+))?", item)
        if m is None:
            continue
        if m.group(2):
            value = int(m.group(2), 0)
        out.append([m.group(1), value])
        value += 1
    return out


def metadata(root: Path, syms: dict[str, int]) -> dict:
    """Build vtree structural metadata keyed by ROM offsets (`addr - 0x08000000`)."""
    meta: dict = {}
    mt_text = (root / "src/data/tilesets/metatiles.h").read_text(encoding="utf-8")
    meta["metatiles_h"] = [
        list(pair) for pair in re.findall(r'const u16 (gMetatile\w+)\[\]\s*=\s*INCBIN_U16\("([^"]+)"\)', mt_text)
    ]

    headers = (root / "src/data/tilesets/headers.h").read_text(encoding="utf-8")
    meta["headers_h"] = []
    for name, body in re.findall(r"const struct Tileset (gTileset_\w+)\s*=\s*\{(.*?)\};", headers, re.S):
        m = re.search(r"\.metatiles\s*=\s*(gMetatiles_\w+)", body)
        meta["headers_h"].append([name, m.group(1) if m else ""])
    meta["tilesets"] = {name: syms[name] for name, _ in meta["headers_h"] if name in syms}

    layouts = json.loads((root / "data/layouts/layouts.json").read_text(encoding="utf-8"))
    meta["layouts_table_label"] = layouts.get("layouts_table_label", "gMapLayouts")
    meta["layouts"] = []
    for entry in layouts["layouts"]:
        item: dict = {"id": entry["id"]} if "id" in entry else {}
        if "name" in entry:
            item.update(
                name=entry["name"],
                blockdata_filepath=entry["blockdata_filepath"],
                border_filepath=entry["border_filepath"],
                rom=syms.get(entry["name"]),
            )
        meta["layouts"].append(item)

    groups = json.loads((root / "data/maps/map_groups.json").read_text(encoding="utf-8"))
    meta["maps"] = []
    for g, group in enumerate(groups["group_order"]):
        for n, folder in enumerate(groups[group]):
            mj = json.loads((root / "data/maps" / folder / "map.json").read_text(encoding="utf-8"))
            meta["maps"].append(
                {
                    "folder": folder,
                    "id": mj["id"],
                    "name": mj["name"],
                    "group": g,
                    "num": n,
                    "rom": syms.get(mj["name"]),
                }
            )

    types_text = (root / "include/constants/map_types.h").read_text(encoding="utf-8")
    meta["map_types"] = {
        str(int(v)): k for k, v in re.findall(r"#define\s+(MAP_TYPE_\w+)\s+(\d+)", types_text)
    }
    meta["connection_directions"] = connection_directions(root)
    meta["metatile_behaviors"] = metatile_behaviors(root)
    return meta
