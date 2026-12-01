#!/usr/bin/env python3
"""Externalise map and border payloads and emit 12-byte descriptors.

Generates:
  - <out-asm-dir>/map_layouts.inc  (12-byte descriptors in .rodata.port_map_assets)
  - <out-asm-dir>/maps.s           (includes map_layouts.inc instead of data/layouts/layouts.inc)
  - <out-bin>                      (maps/layouts.bin payload read by vita_map_loader.c)
"""

from __future__ import annotations

import argparse
import os
import re
from pathlib import Path


def build_map_data(
    root: Path, out_asm_dir: Path, out_bin: Path, include_name: str | None = None
) -> None:
    layouts_path = root / "data" / "layouts" / "layouts.inc"
    maps_path = root / "data" / "maps.s"
    layouts = layouts_path.read_text(encoding="utf-8")

    payload = bytearray()
    descriptors: list[str] = []
    maxima = [0, 0]

    def externalize(match: re.Match[str]) -> str:
        symbol, rel_path, kind = match.groups()
        data = (root / rel_path).read_bytes()
        if not data or len(data) % 2 != 0:
            raise ValueError(f"Invalid map payload: {rel_path}")
        slot = int(kind == "border")
        maxima[slot] = max(maxima[slot], len(data))
        descriptors.append(f"{symbol}::")
        descriptors.append(f"\t.4byte {len(payload)}, {len(data)}, {slot}")
        payload.extend(data)
        return ""

    stripped, count = re.subn(
        r'([A-Za-z_][A-Za-z_0-9]*)::\s*\.incbin "(data/layouts/[^"\n]+/(map|border)\.bin)"',
        externalize,
        layouts,
    )
    if count == 0 or ".incbin" in stripped:
        raise ValueError("Unrecognized layout payload declarations in data/layouts/layouts.inc")

    stripped += '\n\t.pushsection .rodata.port_map_assets, "a"\n\t.align 2\n'
    stripped += "gPortMapAssetsStart::\n" + "\n".join(descriptors)
    stripped += "\ngPortMapAssetsEnd::\ngPortMapAssetMaxSizes::\n"
    stripped += f"\t.4byte {maxima[0]}, {maxima[1]}\n\t.popsection\n"

    out_asm_dir.mkdir(parents=True, exist_ok=True)
    out_bin.parent.mkdir(parents=True, exist_ok=True)

    (out_asm_dir / "map_layouts.inc").write_text(stripped, encoding="ascii", newline="\n")
    if include_name is None:
        try:
            inc_rel = Path(os.path.relpath(out_asm_dir / "map_layouts.inc", root)).as_posix()
        except ValueError:
            inc_rel = (out_asm_dir / "map_layouts.inc").as_posix()
    else:
        inc_rel = include_name
    maps_src = maps_path.read_text(encoding="utf-8")
    updated_maps = maps_src.replace('"data/layouts/layouts.inc"', f'"{inc_rel}"')
    if updated_maps == maps_src:
        raise ValueError("Failed to rewrite data/layouts/layouts.inc include in data/maps.s")
    (out_asm_dir / "maps.s").write_text(updated_maps, encoding="ascii", newline="\n")
    out_bin.write_bytes(payload)
    print(
        f"gen_map_data: {count} descriptors ({count * 12} bytes), "
        f"{len(payload)} payload bytes; cache maxima map={maxima[0]} border={maxima[1]}"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out-asm-dir", type=Path, required=True)
    parser.add_argument("--out-bin", type=Path, required=True)
    parser.add_argument("--include-name", default=None)
    args = parser.parse_args(argv)
    build_map_data(args.root.resolve(), args.out_asm_dir.resolve(), args.out_bin.resolve(), args.include_name)


if __name__ == "__main__":
    main()
