#!/usr/bin/env python3
"""Generate `emeraldvita.recipe` describing how to rebuild every game-data file from a GBA ROM.

Supports English (BPEE) and Spanish (BPES) builds, reading from a staged Vita
build directory (`build-vita` or `build-vita-es`). Every byte of every staged
`emeraldvita.pak` file is decomposed into ROM copies, byte fills, record
remaps (`R`), executable pointer sites (`L`), or port-added literals (`L`), and
all unexplained non-pointer literals inside `.vita_gamedata` are classified by
origin so no copyrightable game data can silently slip into the literal pool.
"""

from __future__ import annotations

import argparse
import bisect
import re
import struct
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "builder"))
sys.path.insert(0, str(ROOT / "tools" / "vita_pak"))

from pokefirered_vita_builder import recipe as rcp  # noqa: E402
from pokefirered_vita_builder import ui_atlas  # noqa: E402
from pokefirered_vita_builder.rom import load_rom  # noqa: E402
from elf32 import Elf32, STT_FILE, STT_FUNC  # noqa: E402
import gba_symbols  # noqa: E402
import staging  # noqa: E402
import vtree_manifest  # noqa: E402

BUNDLES = {
    "scripts/scripts.bin": "scripts/scripts.rel",
    "sound/songs.bin": "sound/songs.rel",
    "gamedata/gamedata.bin": "gamedata/gamedata.rel",
}

GENERATED_FILES = (
    ("voxel/buildings.bin", "fr_gen_buildings.py"),
    ("voxel/relief.bin", "fr_gen_relief.py"),
)

MIN_FIND = 8
FILL_MIN = 16
SEARCH_STRIDE = 4
VITAREL_MAGIC = b"VITAREL\x00"
VITAREL_HEADER_FMT = "<8sIIIIIII"
VITAREL_HEADER_SIZE = 36

# Explicitly audited original/open-source/fan-resource port objects linked into .vita_gamedata.
KNOWN_PORT_SYMBOLS = frozenset(
    {
        "sineTable",
        "PU0",
        "PU1",
        "PU2",
        "PU3",
        "freqTable",
        "freqTableNSE",
        "lfsrMax",
        "sCategoryIcons_Pal",
        "sCategoryIcons_Gfx",
        "gMoveCategories",
        "gAppVersion",
    }
)
KNOWN_PORT_FILES = frozenset(
    {
        "cgb_audio.c",
        "pokemon_summary_screen.c",
        "follower_mon.c",
        "fr_mega_art.c",
        "fr_mega_fx.c",
        "fr_mega_item_icons.c",
        "fr_extras.c",
        "fr_vita_bridge.c",
        "battle_mega.c",
        "trainer_renewed.c",
        "vita_platform.c",
        "vita_sound.c",
        "vita_locale.c",
        "vita_main.c",
    }
)


def pointer_mask(engine_dir: Path, payload: str, size: int) -> bytearray:
    """Return a byte mask set to 1 across every 4-byte VITAREL v2 pointer site."""
    rel = (engine_dir / BUNDLES[payload]).read_bytes()
    if len(rel) < VITAREL_HEADER_SIZE:
        raise ValueError(f"Truncated relocation table: {BUNDLES[payload]}")
    magic, version, payload_size, _, _, n_int, n_s0, n_s1 = struct.unpack_from(VITAREL_HEADER_FMT, rel, 0)
    if magic != VITAREL_MAGIC or version != 2 or payload_size != size:
        raise ValueError(f"Unexpected VITAREL header in {BUNDLES[payload]}")
    n_sites = n_int + n_s0 + n_s1
    sites = struct.unpack_from(f"<{n_sites}I", rel, VITAREL_HEADER_SIZE)
    mask = bytearray(size)
    for site in sites:
        mask[site : site + 4] = b"\x01\x01\x01\x01"
    return mask


def domain_of(rel: str) -> str:
    for prefix, name in (
        ("graphics/", "graphics"),
        ("data/", "graphics"),
        ("maps/", "maps"),
        ("scripts/", "scripts"),
        ("sound/", "songs"),
        ("gamedata/", "gamedata"),
    ):
        if rel.startswith(prefix):
            return name
    return "other"


def layout_breaks(root: Path) -> list[int]:
    """Return payload offsets of each layout binary inside `maps/layouts.bin`."""
    text = (root / "data" / "layouts" / "layouts.inc").read_text(encoding="utf-8")
    breaks: list[int] = []
    pos = 0
    for rel in re.findall(r'\.incbin "(data/layouts/[^"]+)"', text):
        breaks.append(pos)
        pos += (root / rel).stat().st_size
    return breaks


def match_len(a: memoryview, i: int, b: memoryview, j: int, limit: int) -> int:
    """Return exact matching prefix length up to `limit`."""
    limit = min(limit, len(b) - j)
    length = 0
    step = 4096
    while length < limit:
        s = min(step, limit - length)
        if a[i + length : i + length + s] == b[j + length : j + length + s]:
            length += s
            continue
        lo, hi = 0, s
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if a[i + length : i + length + mid] == b[j + length : j + length + mid]:
                lo = mid
            else:
                hi = mid - 1
        return length + lo
    return length


class Cover:
    """Fast ROM matcher emitting C/F/L/R operations for staging files."""

    def __init__(self, rom: bytes) -> None:
        self.rom = rom
        self.romv = memoryview(rom)
        self.literals = bytearray()
        self.bitmaps: list[list[int]] = []
        self.bitmap_ids: dict[tuple[int, ...], int] = {}
        self.idx8: dict[bytes, list[int]] = {}
        for off in range(0, len(rom) - 7, 4):
            self.idx8.setdefault(rom[off : off + 8], []).append(off)

    def bitmap_index(self, bitmap: list[int]) -> int:
        key = tuple(bitmap)
        if key not in self.bitmap_ids:
            self.bitmap_ids[key] = len(self.bitmaps)
            self.bitmaps.append(list(bitmap))
        return self.bitmap_ids[key]

    def _find_match(self, data: bytes, dv: memoryview, i: int, seg_end: int) -> int:
        avail = seg_end - i
        if avail < 2:
            return -1
        # Try whole 0xFF-terminated string or up to 64B chunk first for unambiguous matches.
        eos = data.find(b"\xff", i, min(seg_end, i + 256))
        if eos >= 0 and eos + 1 - i >= 12:
            long_len = eos + 1 - i
            for sh in range(4):
                if sh + 8 <= long_len:
                    cands = self.idx8.get(data[i + sh : i + sh + 8])
                    if cands:
                        needle = data[i : i + long_len]
                        for cand in cands[:16]:
                            off = cand - sh
                            if off >= 0 and off + long_len <= len(self.rom) and self.rom[off : off + long_len] == needle:
                                return off
        if avail >= 12:
            best_off, best_len = -1, -1
            want_probe = min(64, avail)
            for sh in range(4):
                cands = self.idx8.get(data[i + sh : i + sh + 8])
                if cands:
                    for cand in cands[:12]:
                        off = cand - sh
                        if off >= 0 and off + 8 <= len(self.rom):
                            ml = match_len(dv, i, self.romv, off, want_probe)
                            if ml > best_len:
                                best_len = ml
                                best_off = off
                    if best_len >= 12:
                        return best_off
            if best_len >= MIN_FIND:
                return best_off
        elif avail >= MIN_FIND:
            cands = self.idx8.get(data[i : i + 8])
            if cands:
                return cands[0]
        return -1

    def run(
        self,
        data: bytes,
        mask: bytearray | None,
        hints: dict[int, int] | None = None,
        remaps: dict[int, tuple] | None = None,
        breaks: list[int] | None = None,
    ) -> tuple[list[list], list[list[int]], dict[str, int]]:
        hints = hints or {}
        remaps = remaps or {}
        stop_pts = sorted(set(remaps) | set(hints))
        search_stops = sorted(set(remaps) | set(breaks or ()))
        break_set = set(breaks or ()) | set(hints)
        n = len(data)
        dv = memoryview(data)
        ops: list[list] = []
        patches: list[list[int]] = []
        stats = {"copy": 0, "fill": 0, "pointer": 0, "literal": 0, "remap": 0}
        prev: int | None = None
        next_mask: list[int] | None = None
        if mask is not None:
            next_mask = [n] * (n + 1)
            nxt = n
            for k in range(n - 1, -1, -1):
                if mask[k]:
                    nxt = k
                next_mask[k] = nxt

        def emit(op: list) -> None:
            if ops:
                last = ops[-1]
                if op[0] == "C" and last[0] == "C" and last[1] + last[2] == op[1]:
                    last[2] += op[2]
                    return
                if op[0] == "L" and last[0] == "L" and last[1] + last[2] == op[1]:
                    last[2] += op[2]
                    return
                if op[0] == "F" and last[0] == "F" and last[1] == op[1]:
                    last[2] += op[2]
                    return
            ops.append(op)

        def literal(start: int, end: int, kind: str) -> None:
            off = len(self.literals)
            self.literals += data[start:end]
            emit(["L", off, end - start])
            stats[kind] += end - start

        pending: int | None = None
        i = 0
        while i < n:
            if i in remaps:
                if pending is not None:
                    literal(pending, i, "literal")
                    pending = None
                dst_size, rom_off, src_stride, dst_stride, count, bitmap = remaps[i]
                idx = self.bitmap_index(bitmap)
                emit(["R", rom_off, src_stride, dst_stride, count, idx])
                stats["remap"] += dst_size
                if mask is not None:
                    k = i
                    while k < i + dst_size:
                        if mask[k]:
                            j = k
                            while j < i + dst_size and mask[j]:
                                j += 1
                            off = len(self.literals)
                            self.literals += data[k:j]
                            patches.append([k, off, j - k])
                            stats["pointer"] += j - k
                            stats["remap"] -= j - k
                            k = j
                        else:
                            k += 1
                prev = rom_off + src_stride * count
                i += dst_size
                continue

            if i in hints:
                prev = hints[i]

            if mask is not None and mask[i]:
                if pending is not None:
                    literal(pending, i, "literal")
                    pending = None
                j = i
                # Stop pointer coalescing at any remap or hint anchor so prev stays exact.
                while j < n and mask[j] and not (j > i and (j in remaps or j in hints)):
                    j += 1
                literal(i, j, "pointer")
                if prev is not None:
                    prev += j - i
                i = j
                continue

            seg_end = next_mask[i] if next_mask is not None else n
            if stop_pts:
                r = bisect.bisect_right(stop_pts, i)
                if r < len(stop_pts):
                    seg_end = min(seg_end, stop_pts[r])

            if prev is not None and 0 <= prev < len(self.rom):
                length = match_len(dv, i, self.romv, prev, seg_end - i)
                if length >= 4 or (length > 0 and length == seg_end - i):
                    if pending is not None:
                        literal(pending, i, "literal")
                        pending = None
                    emit(["C", prev, length])
                    stats["copy"] += length
                    prev += length
                    i += length
                    continue

            fill_end = seg_end
            if search_stops:
                # Allow long zero fills to cross non-remap symbol boundaries, bounded only by mask/remaps.
                fill_end = next_mask[i] if next_mask is not None else n
                r2 = bisect.bisect_right(search_stops, i)
                if r2 < len(search_stops):
                    fill_end = min(fill_end, search_stops[r2])
            byte = data[i]
            j = i
            while j < fill_end and data[j] == byte:
                j += 1
            if j - i >= FILL_MIN:
                if pending is not None:
                    literal(pending, i, "literal")
                    pending = None
                emit(["F", byte, j - i])
                stats["fill"] += j - i
                if prev is not None:
                    prev += j - i
                i = j
                continue

            found = -1
            boundary = i > 0 and data[i - 1] in (0x00, 0xFF) and data[i] not in (0x00, 0xFF)
            if pending is None or (i - pending) % SEARCH_STRIDE == 0 or i in break_set or boundary:
                found = self._find_match(data, dv, i, seg_end)
            if found >= 0:
                if pending is not None:
                    literal(pending, i, "literal")
                    pending = None
                length = match_len(dv, i, self.romv, found, seg_end - i)
                emit(["C", found, length])
                stats["copy"] += length
                prev = found + length
                i += length
                continue

            if pending is None:
                pending = i
            if prev is not None:
                prev += 1
            i += 1

        if pending is not None:
            literal(pending, n, "literal")
        return ops, patches, stats


def _is_c_string_slice(data: bytes, start: int, end: int) -> bool:
    """Heuristic check for NUL-terminated ASCII format/debug strings inside `.rodata`."""
    seg = data[start:end]
    if not seg or b"\x00" not in seg:
        return False
    printable = sum(1 for b in seg if b == 0 or 0x20 <= b <= 0x7E or b in (0x09, 0x0A, 0x0D))
    return printable * 10 >= len(seg) * 9


def classify_literals(
    entry: dict,
    data: bytes,
    mask: bytearray,
    image_elf: Path,
    known_gba_names: set[str],
) -> tuple[dict[str, int], list[tuple[int, str]]]:
    """Attribute every non-pointer literal byte in `gamedata.bin` by ELF symbol origin."""
    elf = Elf32(image_elf)
    vg_start = next(s.value for s in elf.symbols if s.name == "__start_vita_gamedata")
    vg_end = next(s.value for s in elf.symbols if s.name == "__stop_vita_gamedata")

    funcs = {s.name for s in elf.symbols if s.sym_type == STT_FUNC and s.name}
    sym_intervals: list[tuple[int, int, str, str]] = []
    for s in elf.symbols:
        if vg_start <= s.value < vg_end and s.size > 0 and s.name and not s.name.startswith("$"):
            off = s.value - vg_start
            sym_intervals.append((off, off + s.size, s.name, s.file_name or ""))
    sym_intervals.sort()
    sym_starts = [it[0] for it in sym_intervals]

    totals = {"padding": 0, "zero": 0, "code": 0, "string": 0, "port": 0, "game": 0}
    game: dict[str, int] = {}

    pos = 0
    for op in entry["ops"]:
        length = op[2] if op[0] in ("C", "F", "L") else (op[3] * op[4] if op[0] == "R" else 0)
        if op[0] == "L":
            for k in range(pos, pos + length):
                if mask[k]:
                    continue
                j = bisect.bisect_right(sym_starts, k) - 1
                inside = j >= 0 and k < sym_intervals[j][1]
                if not inside:
                    kind = "zero" if data[k] == 0 else "padding"
                    totals[kind] += 1
                    continue
                s_off, s_end, sym, fname = sym_intervals[j]
                if data[k] == 0:
                    kind = "zero"
                elif sym in funcs or sym.startswith("CSWTCH."):
                    kind = "code"
                elif sym in KNOWN_PORT_SYMBOLS or fname in KNOWN_PORT_FILES or sym.startswith(("sVita", "gVita")):
                    kind = "port"
                elif sym.startswith(".LC") and _is_c_string_slice(data, s_off, min(s_end, s_off + 256)):
                    kind = "string"
                elif known_gba_names and sym not in known_gba_names and not (
                    sym.endswith("_ROM") and sym[:-4] in known_gba_names
                ):
                    kind = "port"
                else:
                    kind = "game"
                    key = f"{sym} ({fname})" if fname else sym
                    game[key] = game.get(key, 0) + 1
                totals[kind] += 1
        pos += length
    return totals, sorted(((cnt, name) for name, cnt in game.items()), reverse=True)


def _generated_metadata(build_dir: Path, ui_atlas_path: Path) -> tuple[list[dict], int]:
    """Collect metadata for Vita's generated files (voxel/*) and UI atlas CRC."""
    generated: list[dict] = []
    voxel_dir = build_dir / "voxel"
    if not voxel_dir.is_dir():
        voxel_dir = ROOT / "assets" / "voxel"

    for rel, generator in GENERATED_FILES:
        src = voxel_dir / Path(rel).name
        if not src.is_file():
            raise FileNotFoundError(f"Generated file missing: {src}")
        data = src.read_bytes()
        generated.append(
            {
                "path": rel,
                "size": len(data),
                "crc": zlib.crc32(data) & 0xFFFFFFFF,
                "generator": generator,
            }
        )
    atlas = ui_atlas_path.read_bytes()
    return generated, zlib.crc32(atlas) & 0xFFFFFFFF


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", type=Path, required=True, help="CMake Vita build directory (e.g. build-vita)")
    ap.add_argument("--rom", type=Path, required=True, help="Clean GBA ROM matching the build")
    ap.add_argument("--out", type=Path, required=True, help="Output .recipe file path")
    ap.add_argument("--release", default="dev", help="Release tag stored in recipe metadata")
    ap.add_argument("--decomp", type=Path, default=None, help="Source/staged decomp tree (auto-detected if omitted)")
    ap.add_argument("--symbols", type=Path, default=None, help="Optional gzipped GBA .s.gz symbol table")
    ap.add_argument("--gba-elf", type=Path, default=None, help="Optional GBA ELF for symbol hints")
    ap.add_argument("--nm", default="arm-none-eabi-nm", help="nm executable when --gba-elf is passed")
    ap.add_argument("--max-literal", type=int, default=65536, help="Fail if unexplained literals exceed this byte count")
    ap.add_argument("--max-game-literal", type=int, default=8192, help="Fail if game-object literals exceed this count")
    ap.add_argument("--report", type=Path, default=None, help="Write sorted per-file unexplained literal counts")
    args = ap.parse_args(argv)

    build_dir = args.build_dir.resolve()
    game_dir = build_dir / "staging" / "game"
    engine_dir = build_dir / "staging" / "engine"
    image_elf = build_dir / "image" / "pokefirered_image"
    ui_atlas_path = build_dir / "ui2" / "ui_atlas.bin"
    if not ui_atlas_path.is_file():
        ui_atlas_path = ROOT / "assets" / "ui2" / "ui_atlas.bin"

    decomp = args.decomp.resolve() if args.decomp else ((build_dir / "stage") if (build_dir / "stage").is_dir() else ROOT)
    src_rom = load_rom(args.rom)
    rom, sha1 = src_rom.data, src_rom.sha1

    game_files = staging.collect_game_files(game_dir)
    abi, _ = staging.compute_abi(game_files)

    ext_syms: dict[str, tuple[int, int]] | None = None
    if args.gba_elf:
        ext_syms = gba_symbols.load_nm_elf(args.nm, args.gba_elf)
    elif args.symbols:
        ext_syms = gba_symbols.load_s_gz(args.symbols)

    gd_data = (game_dir / "gamedata" / "gamedata.bin").read_bytes()
    gd_mask = pointer_mask(engine_dir, "gamedata/gamedata.bin", len(gd_data))
    t0 = time.time()
    hints, remaps, known_names = gba_symbols.resolve_gamedata(rom, image_elf, gd_data, gd_mask, decomp, ext_syms)
    print(f"gen_recipe: {len(hints)} symbol hints, {len(remaps)} remaps resolved in {time.time() - t0:.2f}s")

    cover = Cover(rom)
    out = rcp.Recipe(engine_abi=abi, rom_sha1=sha1, release=args.release, entries=[], bitmaps=[], literals=b"")
    totals = {"copy": 0, "fill": 0, "pointer": 0, "literal": 0, "remap": 0}
    domains: dict[str, dict[str, int]] = {}
    per_file: list[tuple[int, str]] = []
    lbreaks = layout_breaks(decomp)

    start = time.time()
    for rel, path in game_files:
        data = path.read_bytes()
        crc = zlib.crc32(data) & 0xFFFFFFFF
        mask = pointer_mask(engine_dir, rel, len(data)) if rel in BUNDLES else None
        is_gd = rel == "gamedata/gamedata.bin"
        breaks = lbreaks if rel == "maps/layouts.bin" else None
        ops, patches, stats = cover.run(data, mask, hints if is_gd else None, remaps if is_gd else None, breaks)
        entry: dict = {"path": rel, "size": len(data), "crc": crc, "ops": ops}
        if patches:
            entry["patches"] = patches
        out.entries.append(entry)
        for k in totals:
            totals[k] += stats[k]
        dom = domains.setdefault(domain_of(rel), {"files": 0, "bytes": 0, "rom": 0, "literal": 0})
        dom["files"] += 1
        dom["bytes"] += len(data)
        dom["rom"] += stats["copy"] + stats["fill"] + stats["remap"]
        dom["literal"] += stats["literal"]
        if stats["literal"]:
            per_file.append((stats["literal"], rel))

    vsyms = gba_symbols.find_vtree_symbols(rom, decomp)
    out.vtree = vtree_manifest.metadata(decomp, vsyms)
    missing = [m["folder"] for m in out.vtree["maps"] if m["rom"] is None]
    missing += [l["id"] for l in out.vtree["layouts"] if "name" in l and l["rom"] is None]
    if missing:
        raise SystemExit(f"gen_recipe: no ROM symbol for {missing[:5]}")

    # Map tileset input paths to their owning gTileset_* ROM offset so localized builds
    # whose staging tree kept an English tileset binary still reference the target ROM directly.
    mt_to_ts: dict[str, int] = {}
    mt_sym_to_path = {sym: p for sym, p in out.vtree.get("metatiles_h", ())}
    for ts_name, mt_sym in out.vtree.get("headers_h", ()):
        ts_off = out.vtree.get("tilesets", {}).get(ts_name)
        mt_path = mt_sym_to_path.get(mt_sym)
        if ts_off is not None and mt_path:
            mt_to_ts[str(Path(mt_path).parent.as_posix())] = ts_off

    lit_before = len(cover.literals)
    for rel in vtree_manifest.binary_inputs(decomp):
        data = (decomp / rel).read_bytes()
        crc = zlib.crc32(data) & 0xFFFFFFFF
        ops = None
        stats = {"literal": 0}
        whole = rom.find(data) if data else -1
        lz = decomp / f"{rel}.lz"
        if whole >= 0:
            ops = [["C", whole, len(data)]]
        elif lz.exists():
            off = rom.find(lz.read_bytes())
            if off >= 0 and rcp.lz77_decompress(rom, off) == data:
                ops = [["Z", off]]
        if ops is None:
            # Check localized tileset struct pointer in target ROM.
            p_rel = Path(rel)
            ts_dir = p_rel.parent.parent.as_posix() if p_rel.parent.name == "palettes" else p_rel.parent.as_posix()
            ts_off = mt_to_ts.get(ts_dir)
            if ts_off is not None:
                is_comp, _, _, tiles_p, pals_p, mt_p, _, attr_p = struct.unpack_from("<BBHIIIII", rom, ts_off)
                rom_base = 0x08000000
                if p_rel.name == "metatiles.bin" and mt_p >= rom_base:
                    rom_off = mt_p - rom_base
                    data = rom[rom_off : rom_off + len(data)]
                    crc = zlib.crc32(data) & 0xFFFFFFFF
                    ops = [["C", rom_off, len(data)]]
                elif p_rel.name == "metatile_attributes.bin" and attr_p >= rom_base:
                    rom_off = attr_p - rom_base
                    data = rom[rom_off : rom_off + len(data)]
                    crc = zlib.crc32(data) & 0xFFFFFFFF
                    ops = [["C", rom_off, len(data)]]
                elif p_rel.name == "tiles.4bpp" and tiles_p >= rom_base:
                    rom_off = tiles_p - rom_base
                    if is_comp:
                        data = rcp.lz77_decompress(rom, rom_off)
                        crc = zlib.crc32(data) & 0xFFFFFFFF
                        ops = [["Z", rom_off]]
                    else:
                        data = rom[rom_off : rom_off + len(data)]
                        crc = zlib.crc32(data) & 0xFFFFFFFF
                        ops = [["C", rom_off, len(data)]]
                elif p_rel.parent.name == "palettes" and p_rel.suffix == ".gbapal" and pals_p >= rom_base:
                    idx = int(p_rel.stem)
                    rom_off = pals_p - rom_base + idx * 32
                    data = rom[rom_off : rom_off + 32]
                    crc = zlib.crc32(data) & 0xFFFFFFFF
                    ops = [["C", rom_off, 32]]
        if ops is None:
            ops, _, stats = cover.run(data, None)
        if stats["literal"] or len(cover.literals) != lit_before:
            raise SystemExit(f"gen_recipe: voxel input {rel} is not in the ROM ({stats['literal']} literal bytes)")
        out.inputs.append({"path": rel, "size": len(data), "crc": crc, "ops": ops})

    out.generated, _raw_atlas_crc = _generated_metadata(build_dir, ui_atlas_path)
    out.literals = bytes(cover.literals)
    out.bitmaps = cover.bitmaps

    rebuilt_pak = {entry["path"]: rcp.build_entry(entry, rom, out.literals, out.bitmaps) for entry in out.entries}
    for entry in out.inputs:
        rcp.build_entry(entry, rom, out.literals, out.bitmaps)
    clean_atlas = ui_atlas.strip_ui_atlas(ui_atlas_path.read_bytes())
    out.ui_atlas_crc = zlib.crc32(ui_atlas.rebuild_ui_atlas(clean_atlas, rebuilt_pak.__getitem__)) & 0xFFFFFFFF

    per_file.sort(reverse=True)
    print(f"gen_recipe: {len(out.entries)} files from ROM, {len(out.generated)} generated in {time.time() - start:.1f}s")
    for name, d in sorted(domains.items()):
        pct = 100.0 * d["rom"] / max(d["bytes"], 1)
        print(f"   {name:10s} {d['files']:5d} files {d['bytes']:9d} bytes  {pct:6.2f}% ROM  {d['literal']:6d} lit")
    print(
        f"gen_recipe: copy {totals['copy']}  fill {totals['fill']}  remap {totals['remap']}  "
        f"pointer {totals['pointer']}  literal {totals['literal']}"
    )
    if args.report:
        args.report.write_text("".join(f"{n} {rel}\n" for n, rel in per_file), encoding="utf-8")

    gd_entry = next(e for e in out.entries if e["path"] == "gamedata/gamedata.bin")
    kinds, game_syms = classify_literals(gd_entry, gd_data, gd_mask, image_elf, known_names)
    print(
        "gen_recipe: gamedata literals: "
        + "  ".join(f"{k}={v}" for k, v in kinds.items())
    )
    for n, name in game_syms[:20]:
        print(f"   {n:6d}  {name}")

    if kinds["game"] > args.max_game_literal:
        raise SystemExit(f"gen_recipe: {kinds['game']} game-object literal bytes > --max-game-literal {args.max_game_literal}")
    if totals["literal"] > args.max_literal:
        raise SystemExit(f"gen_recipe: {totals['literal']} literal bytes > --max-literal {args.max_literal}")

    out.save(args.out)
    print(f"gen_recipe: {args.out} ({args.out.stat().st_size >> 10} KiB, ABI {abi:08x})")


if __name__ == "__main__":
    main()
