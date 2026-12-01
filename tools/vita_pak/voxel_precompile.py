#!/usr/bin/env python3
"""Precompile generated voxel and stage binaries into zero-game-art `op V` bytecode programs.

Replaces `voxel/{regions,signposts,buildings,relief}.bin` and `ui/intro_margins.bin`
references inside `emeraldvita.recipe` with deterministic `EM3D` bytecode programs
that rebuild every output byte-for-byte from the player's ROM tilesets and palettes,
leaving zero literal game texels inside WebPayload. Adapted from Emerald 3DS
voxel_precompile.py (CC BY-NC-SA 4.0).
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "builder"))

from pokefirered_vita_builder import precompiled as pc  # noqa: E402
from pokefirered_vita_builder.recipe import Recipe, build_entry  # noqa: E402
from pokefirered_vita_builder.rom import load_rom  # noqa: E402
from pokefirered_vita_builder.vtree import build_tree  # noqa: E402

NUM_PRIMARY = 640


def varint(n: int) -> bytes:
    """Encode a non-negative integer as unsigned LEB128."""
    out = bytearray()
    while n >= 0x80:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


class Program:
    """Assembler for `pokeemerald_vita_builder.precompiled` bytecode."""

    def __init__(self) -> None:
        self.body = bytearray()
        self.paths: list[str] = []
        self.path_id: dict[str, int] = {}
        self.srcs: list[tuple[int, int, int]] = []
        self.src_id: dict[tuple[int, int, int], int] = {}
        self.pending = bytearray()
        self.size = 0

    def path(self, p: str) -> int:
        if p not in self.path_id:
            self.path_id[p] = len(self.paths)
            self.paths.append(p)
        return self.path_id[p]

    def source(self, tiles: str, tile: int, palette: str) -> int:
        key = (self.path(tiles), tile, self.path(palette))
        if key not in self.src_id:
            self.src_id[key] = len(self.srcs)
            self.srcs.append(key)
        return self.src_id[key]

    def _flush(self) -> None:
        data = bytes(self.pending)
        self.pending.clear()
        i = 0
        while i < len(data):
            j = data.find(bytes(64), i)
            if j < 0:
                j = len(data)
            if j > i:
                self.body += bytes([pc.LIT]) + varint(j - i) + data[i:j]
            if j >= len(data):
                break
            k = j
            while k < len(data) and data[k] == 0:
                k += 1
            self.body += bytes([pc.ZERO]) + varint(k - j)
            i = k

    def lit(self, data: bytes) -> None:
        self.pending += data
        self.size += len(data)

    def raw(self, op: bytes, written: int) -> None:
        self._flush()
        self.body += op
        self.size += written

    def copy(self, src: int, n: int) -> None:
        self.raw(bytes([pc.COPY]) + varint(src) + varint(n), n)

    def colour(self, palette: str, index: int) -> None:
        self.raw(bytes([pc.COLOR]) + varint(self.path(palette)) + bytes([index]), 2)

    def bytes(self) -> bytes:
        self._flush()
        head = bytearray()
        if self.paths:
            head += bytes([pc.PATHS]) + varint(len(self.paths))
            for p in self.paths:
                b = p.encode("utf-8")
                head += varint(len(b)) + b
        if self.srcs:
            head += bytes([pc.SRCS]) + varint(len(self.srcs))
            for t, n, p in self.srcs:
                head += varint(t) + varint(n) + varint(p)
        return bytes(head + self.body)


class TilePool:
    """Every 8-texel tile row exposed by a decomp tree's tilesets and animations."""

    def __init__(self, tree: Path, input_paths: set[str]) -> None:
        self.tree = tree
        mts_text = (tree / "src" / "data" / "tilesets" / "metatiles.h").read_text(encoding="utf-8")
        mts: dict[str, Path] = {
            f"gTileset_{n}": tree / p
            for n, p in re.findall(r'gMetatiles_(\w+)\[\]\s*=\s*INCBIN_U16\("([^"]+)"\)', mts_text)
        }
        headers_text = (tree / "src" / "data" / "tilesets" / "headers.h").read_text(encoding="utf-8")
        for name, body in re.findall(r"const struct Tileset (gTileset_\w+)\s*=\s*\{(.*?)\};", headers_text, re.S):
            m = re.search(r"\.metatiles\s*=\s*gMetatiles_(\w+)", body)
            if m and name not in mts and f"gTileset_{m.group(1)}" in mts:
                mts[name] = mts[f"gTileset_{m.group(1)}"]

        layouts = json.loads((tree / "data/layouts/layouts.json").read_text(encoding="utf-8"))["layouts"]
        self.layout_pair: dict[int, tuple[str, str]] = {}
        files: dict[str, bytes] = {}
        ts_dir_cache: dict[str, str | None] = {}
        u16_cache: dict[Path, tuple[int, ...]] = {}

        def tileset_rel(ts: str) -> str | None:
            if ts not in ts_dir_cache:
                snake = re.sub(r"(?<!^)(?=[A-Z])", "_", ts[len("gTileset_") :]).lower()
                found = None
                for kind in ("primary", "secondary"):
                    rel = f"data/tilesets/{kind}/{snake}"
                    if (tree / rel).is_dir():
                        found = rel
                        break
                ts_dir_cache[ts] = found
            return ts_dir_cache[ts]

        def tiles_of(ts: str) -> str | None:
            d = tileset_rel(ts)
            return None if d is None else f"{d}/tiles.4bpp"

        def pal_of(ts: str, p: int) -> str | None:
            d = tileset_rel(ts)
            return None if d is None else f"{d}/palettes/{p:02d}.gbapal"

        def read_u16(path: Path) -> tuple[int, ...]:
            if path not in u16_cache:
                raw = path.read_bytes()
                u16_cache[path] = struct.unpack(f"<{len(raw) // 2}H", raw[: (len(raw) // 2) * 2])
            return u16_cache[path]

        self.sources: list[tuple[str, int, str]] = []
        self.source_id: dict[tuple[str, int, str], int] = {}
        self.pair_sources: dict[tuple[str, str], set[int]] = {}
        self.pair_palettes: dict[tuple[str, str], list[str]] = {}
        for lid, e in enumerate(layouts, start=1):
            if "primary_tileset" not in e:
                continue
            self.layout_pair[lid] = (e["primary_tileset"], e["secondary_tileset"])

        for pair in sorted(set(self.layout_pair.values())):
            p, s = pair
            mine: set[int] = set()
            self.pair_palettes[pair] = [
                x for x in (pal_of(p if i < 6 else s, i) for i in range(13)) if x and x in input_paths
            ]
            for ts in (p, s):
                if ts not in mts or not mts[ts].is_file():
                    continue
                for v in read_u16(mts[ts]):
                    t, pal = v & 0x3FF, v >> 12
                    tiles = tiles_of(p if t < NUM_PRIMARY else s)
                    palette = pal_of(p if pal < 6 else s, pal)
                    if tiles not in input_paths or palette not in input_paths:
                        continue
                    assert tiles is not None and palette is not None
                    if tiles not in files:
                        files[tiles] = (tree / tiles).read_bytes()
                    local = t % NUM_PRIMARY
                    if (local + 1) * 32 > len(files[tiles]):
                        continue
                    key = (tiles, local, palette)
                    if key not in self.source_id:
                        self.source_id[key] = len(self.sources)
                        self.sources.append(key)
                    mine.add(self.source_id[key])
            self.pair_sources[pair] = mine

        for path in sorted(input_paths):
            if "/anim/" not in path or not path.endswith(".4bpp"):
                continue
            folder = path.split("/anim/")[0]
            data = (tree / path).read_bytes()
            files[path] = data
            for pair, pals in sorted(self.pair_palettes.items()):
                if not any(x.startswith(folder + "/") for x in pals):
                    continue
                for k in range(len(data) // 32):
                    for palette in pals:
                        key = (path, k, palette)
                        if key not in self.source_id:
                            self.source_id[key] = len(self.sources)
                            self.sources.append(key)
                        self.pair_sources[pair].add(self.source_id[key])

        for path in sorted(input_paths):
            if path.endswith(".gbapal"):
                files[path] = (tree / path).read_bytes()
        self._index(files)

    def _index(self, files: dict[str, bytes]) -> None:
        self.palettes: dict[str, list[int]] = {}
        for path, raw in sorted(files.items()):
            if path.endswith(".gbapal"):
                self.palettes[path] = [raw[2 * i] | (raw[2 * i + 1] << 8) for i in range(16)]
        self.content_id: dict[tuple[int, ...], int] = {}
        self.content: list[tuple[int, ...]] = []
        self.where: list[list[tuple[int, int, int]]] = []
        self.row_content: dict[tuple[int, int, int], int] = {}
        for s, (tiles, local, palette) in enumerate(self.sources):
            data, pal = files[tiles], self.palettes[palette]
            for r in range(8):
                idx: list[int] = []
                for b in data[local * 32 + r * 4 : local * 32 + r * 4 + 4]:
                    idx += (b & 15, b >> 4)
                for left in (0, 1):
                    vals = tuple(pc.texel(pal[i]) for i in (idx[::-1] if left else idx))
                    cid = self.content_id.get(vals)
                    if cid is None:
                        cid = self.content_id[vals] = len(self.content)
                        self.content.append(vals)
                        self.where.append([])
                    self.where[cid].append((s, r, left))
                    self.row_content[(s, r, left)] = cid

        self.idx4: dict[tuple[int, ...], list[tuple[int, int]]] = {}
        self.idx1: dict[int, list[tuple[int, int]]] = {}
        for cid, vals in enumerate(self.content):
            for col in range(5):
                self.idx4.setdefault(vals[col : col + 4], []).append((cid, col))
            for col in range(8):
                self.idx1.setdefault(vals[col], []).append((cid, col))

        self.colour_at: dict[int, list[tuple[str, int]]] = {}
        for path, pal in self.palettes.items():
            for i, c in enumerate(pal):
                self.colour_at.setdefault(pc.texel(c), []).append((path, i))

    def pair_of(self, layout: int | None) -> tuple[str, str] | None:
        return None if layout is None else self.layout_pair.get(layout)

    def colour_ref(self, value: int, pair: tuple[str, str] | None) -> tuple[str, int] | None:
        found = self.colour_at.get(value | 1)
        if not found:
            return None
        if pair is not None:
            mine = self.pair_palettes.get(pair, ())
            for path, i in found:
                if path in mine:
                    return path, i
        return found[0]


class Matcher:
    """Encode raster RGBA5551 texel arrays as ROM tile-row/palette references."""

    MAX_CANDIDATES = 64

    def __init__(self, pool: TilePool) -> None:
        self.pool = pool
        self.stats = {"tile": 0, "tile in map": 0, "palette": 0, "own": 0, "skip": 0, "runs": 0}

    def _best_place(self, cid: int, mine: set[int]) -> tuple[tuple[int, int, int], bool]:
        where = self.pool.where[cid]
        for w in where:
            if w[0] in mine:
                return w, True
        return where[0], False

    def encode(self, prog: Program, w: int, h: int, order: int, values: list[int], layout: int | None) -> None:
        pool = self.pool
        pair = pool.pair_of(layout)
        mine = pool.pair_sources.get(pair, set()) if pair else set()
        out = bytearray([pc.TEX]) + varint(w) + varint(h) + bytes([order])
        prev_row: list = [None] * w
        content, row_content = pool.content, pool.row_content
        idx4, idx1 = pool.idx4, pool.idx1
        pending_lit: list[int] = []

        def flush_lit() -> None:
            if pending_lit:
                out.extend(
                    bytes([pc.LIT_RUN]) + varint(len(pending_lit)) + struct.pack(f"<{len(pending_lit)}H", *pending_lit)
                )
                self.stats["own"] += len(pending_lit)
                pending_lit.clear()

        for y in range(h):
            row = values[y * w : (y + 1) * w]
            here: list = [None] * w
            x = 0
            last = None
            while x < w:
                v = row[x]
                if v == 0:
                    n = 1
                    while x + n < w and row[x + n] == 0:
                        n += 1
                    flush_lit()
                    out.extend(bytes([pc.SKIP_RUN]) + varint(n))
                    self.stats["skip"] += n
                    x += n
                    continue
                alpha = v & 1
                length_lim = 1
                while length_lim < 8 and x + length_lim < w and row[x + length_lim] != 0 and (row[x + length_lim] & 1) == alpha:
                    length_lim += 1
                want = [t | 1 for t in row[x : x + length_lim]]

                def match_k(vals: tuple[int, ...], col: int) -> int:
                    k = 0
                    m = min(length_lim, 8 - col)
                    while k < m and vals[col + k] == want[k]:
                        k += 1
                    return k

                best = None
                hints = []
                if last is not None:
                    s, r, left, c0, x0 = last
                    c = c0 + (x - x0)
                    if c < 8:
                        hints.append((s, r, left, c))
                up = prev_row[x]
                if up is not None:
                    s, r, left, c = up
                    for rr in (r + 1, r - 1):
                        if 0 <= rr < 8:
                            hints.append((s, rr, left, c))
                for rank, (s, r, left, c) in enumerate(hints):
                    vals = content[row_content[(s, r, left)]]
                    k = match_k(vals, c)
                    if k and (best is None or (k, s in mine, -rank) > best[:3]):
                        best = (k, s in mine, -rank, (s, r, left, c))
                if best is None or best[0] < length_lim:
                    cands = idx4.get(tuple(want[:4])) if length_lim >= 4 else None
                    if not cands:
                        cands = idx1.get(want[0], ())
                    for rank, (cid, col) in enumerate(cands[: self.MAX_CANDIDATES]):
                        k = match_k(content[cid], col)
                        if not k:
                            continue
                        (s, r, left), inside = self._best_place(cid, mine)
                        key = (k, inside, -100 - rank)
                        if best is None or key > best[:3]:
                            best = key + ((s, r, left, col),)
                if best is not None:
                    k, _, _, (s, r, left, c) = best
                    tiles, local, palette = pool.sources[s]
                    sid = prog.source(tiles, local, palette)
                    flush_lit()
                    start_col = 7 - c if left else c
                    out.extend(
                        bytes([pc.TILE_RUN | ((k - 1) << 2)])
                        + varint(sid)
                        + bytes([r | (start_col << 3) | (left << 6) | (0 if alpha else 0x80)])
                    )
                    self.stats["tile"] += k
                    self.stats["tile in map"] += k if s in mine else 0
                    self.stats["runs"] += 1
                    for i in range(k):
                        here[x + i] = (s, r, left, c + i)
                    last = (s, r, left, c, x)
                    x += k
                    continue
                last = None
                ref = pool.colour_ref(v, pair)
                if ref is not None:
                    n = 1
                    while x + n < w and row[x + n] == v:
                        n += 1
                    flush_lit()
                    out.extend(
                        bytes([pc.PAL_RUN])
                        + varint(prog.path(ref[0]))
                        + bytes([ref[1] | (0 if alpha else 0x80)])
                        + varint(n)
                    )
                    self.stats["palette"] += n
                    x += n
                    continue
                pending_lit.append(v)
                x += 1
            prev_row = here
        flush_lit()
        prog.raw(bytes(out), 2 * w * h)


def compile_plain(data: bytes) -> Program:
    """Compile geometry-only binaries (`regions`, `signposts`, `relief`) literally."""
    prog = Program()
    prog.lit(data)
    return prog


def inverse_pica(block: bytes, w: int, h: int) -> list[int]:
    """Invert 8x8 PICA200 Morton ordering back to raster RGBA5551 u16 list."""
    pairs = struct.unpack(f"<{w * h // 2}I", block)
    raster = [0] * (w * h // 2)
    for dst, src in enumerate(pc.pica_pairs(w, h)):
        raster[src] = pairs[dst]
    out: list[int] = []
    for p in raster:
        out += (p & 0xFFFF, p >> 16)
    return out


def encode_glass(prog: Program, block: bytes, glow: bytes, matcher: Matcher) -> None:
    """Encode a building page's night-window glass mask relative to its texels."""
    runs = bytearray([pc.GLOW])
    i = 0
    while i < len(glow):
        def kind(j: int) -> int:
            v = glow[j]
            if v == 0:
                return pc.GLOW_SKIP
            if v == pc.glass(block[2 * j] | (block[2 * j + 1] << 8)):
                return pc.GLOW_TEXEL
            return pc.GLOW_LIT

        k = kind(i)
        n = 1
        while i + n < len(glow) and kind(i + n) == k:
            n += 1
        runs += bytes([k]) + varint(n)
        if k == pc.GLOW_LIT:
            runs += glow[i : i + n]
            own = sum(1 for v in glow[i : i + n] if v not in pc.OWN_GLASS)
            matcher.stats["own"] += own
            matcher.stats["glass own"] = matcher.stats.get("glass own", 0) + n
        else:
            key = "glass texel" if k == pc.GLOW_TEXEL else "glass skip"
            matcher.stats[key] = matcher.stats.get(key, 0) + n
        i += n
    prog.raw(bytes(runs), len(glow))


def own_texel(prog: Program, value: int, matcher: Matcher) -> None:
    if value == 0:
        prog.lit(bytes(2))
        return
    prog.raw(bytes([pc.TEX]) + varint(1) + varint(1) + bytes([pc.RASTER, pc.LIT_RUN]) + varint(1) + struct.pack("<H", value), 2)
    matcher.stats["own"] += 1


def compile_buildings(data: bytes, matcher: Matcher) -> Program:
    """Compile `voxel/buildings.bin` (VXB7/VXB8/VXB9 + optional ANIM) referencing only ROM tileset colours."""
    magic = data[:4]
    if magic == b"VXB9":
        hdr_fmt = "<HHHHHHIHHHH"
    elif magic in (b"VXB7", b"VXB8"):
        hdr_fmt = "<HHHHHHIHH"
    else:
        raise SystemExit(f"voxel_precompile: buildings.bin has unsupported magic {magic!r}")
    fields = struct.unpack_from(hdr_fmt, data, 4)
    npages, nmodels, npm, nplace = fields[0], fields[1], fields[2], fields[3]
    head = 4 + struct.calcsize(hdr_fmt)
    pages = [struct.unpack_from("<HHI", data, head + 8 * i) for i in range(npages)]
    pm_at = head + 8 * npages + 16 * nmodels
    page_models = [struct.unpack_from("<HHhh", data, pm_at + 8 * i) for i in range(npm)]
    pl_at = pm_at + 8 * npm
    page_layout: dict[int, int] = {}
    for i in range(nplace):
        lay, pm = struct.unpack_from("<HH", data, pl_at + 16 * i)
        page_layout.setdefault(page_models[pm][1], lay)
    anim_at = struct.unpack_from("<I", data, len(data) - 8)[0] if data[-4:] == b"ANIM" else None

    prog = Program()
    pos = 0
    page_at: list[int] = []
    for i, (tw, rows, offset) in enumerate(pages):
        glow = rows & 0x8000
        rows &= 0x7FFF
        if offset < pos:
            raise SystemExit("voxel_precompile: buildings.bin pages out of order")
        prog.lit(data[pos:offset])
        block = data[offset : offset + 2 * tw * rows]
        matcher.encode(prog, tw, rows, pc.PICA, inverse_pica(block, tw, rows), page_layout.get(i))
        page_at.append(offset)
        pos = offset + 2 * tw * rows
        if glow:
            encode_glass(prog, block, data[pos : pos + tw * rows], matcher)
            pos += tw * rows

    end = len(data) if anim_at is None else anim_at
    prog.lit(data[pos:end])
    if anim_at is not None:
        nruns, npal, nlive, _ = struct.unpack_from("<HHII", data, anim_at)
        at = anim_at + 12
        prog.lit(data[anim_at : at + 20 * nruns])
        runs = [struct.unpack_from("<HHIHHII", data, at + 20 * i) for i in range(nruns)]
        at += 20 * nruns
        for _ in range(npal):
            for _ in range(16):
                (value,) = struct.unpack_from("<H", data, at)
                ref = matcher.pool.colour_ref(value, None) if value & 1 else None
                if ref is not None and pc.texel(matcher.pool.palettes[ref[0]][ref[1]]) == value:
                    prog.colour(*ref)
                    matcher.stats["palette"] += 1
                else:
                    own_texel(prog, value, matcher)
                at += 2
        for _ in range(nlive):
            prog.lit(data[at : at + 6])
            (value,) = struct.unpack_from("<H", data, at + 6)
            ref = matcher.pool.colour_ref(value, None) if value & 1 else None
            if ref is not None:
                prog.colour(*ref)
                matcher.stats["palette"] += 1
            else:
                own_texel(prog, value, matcher)
            at += 8
        for page, _, first, blocks, _, _, _ in runs:
            n = 2 * 64 * blocks
            src = page_at[page] + first
            if data[at : at + n] != data[src : src + n]:
                raise SystemExit("voxel_precompile: animation run texels differ from page")
            prog.copy(src, n)
            at += n
        prog.lit(data[at:])
    return prog


def compile_leaves(data: bytes, matcher: Matcher) -> Program:
    """Compile `ui/intro_margins.bin` (`EM3DLVS1`), keeping ROM pixels as PIXEL refs."""
    tree = matcher.pool.tree
    sys.path.insert(0, str(tree / "tools" / "ui_gen"))
    if "gen_intro_margins" in sys.modules:
        del sys.modules["gen_intro_margins"]
    gim = importlib.import_module("gen_intro_margins")
    gim.ROOT = tree
    gim.SCENE = tree / "graphics" / "intro" / "scene_1"
    gim.TILES = None
    gim.MAPS = None
    gim.PROVENANCE = True
    gim.PICS.clear()
    try:
        parts = gim.generate()
    finally:
        gim.PROVENANCE = False
        gim.PICS.clear()

    tiles = "graphics/intro/scene_1/bg.4bpp"
    prog = Program()
    prog.lit(gim.MAGIC)

    def put(c) -> None:
        if isinstance(c, gim.Pixel):
            tile, pixel = c.tile_pixel
            prog.raw(bytes([pc.PIXEL]) + varint(prog.path(tiles)) + varint(tile) + bytes([pixel, c[0] << 4]), 1)
            matcher.stats["tile"] += 1
        else:
            prog.lit(bytes([0xFF if c is None else (c[0] << 4) | c[1]]))

    for layer in range(4):
        put(parts[(layer, "sky")])
        left, right, patch = parts[(layer, "left")], parts[(layer, "right")], parts[(layer, "patch")]
        for y in range(gim.H):
            for x in range(-gim.W, gim.PATCH):
                put(left.get(-1 - x, y) if x < 0 else patch.get((x, y)))
        for y in range(gim.H):
            for x in range(gim.W):
                put(right.get(x, y))
    if prog.size != len(data):
        raise SystemExit(f"voxel_precompile: intro_margins.bin size mismatch ({prog.size} vs {len(data)})")
    return prog


COMPILERS = {
    "voxel/buildings.bin": compile_buildings,
    "ui/intro_margins.bin": compile_leaves,
}
PLAIN = {"voxel/regions.bin", "voxel/signposts.bin", "voxel/relief.bin"}


def stage_scripts(tree: Path) -> None:
    """Copy minimal voxelgen and gen_intro_margins scripts into `tree`."""
    dst_scripts = tree / "voxelgen" / "scripts"
    dst_scripts.mkdir(parents=True, exist_ok=True)
    for py in sorted((ROOT / "voxelgen" / "scripts").glob("*.py")):
        shutil.copy2(py, dst_scripts / py.name)
    dst_uigen = tree / "tools" / "ui_gen"
    dst_uigen.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "tools" / "ui_gen" / "gen_intro_margins.py", dst_uigen / "gen_intro_margins.py")


def precompile(
    recipe: Recipe,
    rom: bytes,
    outputs: dict[str, bytes],
    tree: Path,
    max_own_texels: int = 0,
    refresh_generated: bool = False,
) -> dict:
    """Compile every generated file in `recipe` into `op V` bytecode and verify exact rebuild."""
    input_paths = {e["path"] for e in recipe.inputs}
    old = [op for e in recipe.generated for op in e.get("ops", ())]
    if old:
        cut = min(op[1] for op in old)
        used = max(
            [op[1] + op[2] for e in recipe.entries + recipe.inputs for op in e["ops"] if op[0] == "L"]
            + [p[1] + p[2] for e in recipe.entries for p in e.get("patches", ())]
            + [0]
        )
        if any(op[0] != "V" for op in old) or used > cut:
            raise SystemExit("voxel_precompile: unexpected operations in recipe.generated")
        recipe.literals = recipe.literals[:cut]
        for e in recipe.generated:
            e.pop("ops", None)

    for entry in recipe.generated:
        data = outputs[entry["path"]]
        crc = zlib.crc32(data) & 0xFFFFFFFF
        if len(data) != entry["size"] or crc != entry["crc"]:
            if not refresh_generated:
                raise SystemExit(
                    f"voxel_precompile: output mismatch on {entry['path']} "
                    f"(got {len(data)}B/{crc:08x}, expected {entry['size']}B/{entry['crc']:08x})"
                )
            entry["size"] = len(data)
            entry["crc"] = crc

    t0 = time.perf_counter()
    pool = TilePool(tree, input_paths)
    print(f"voxel_precompile: {len(pool.sources)} tile sources, {len(pool.content)} distinct rows ({time.perf_counter() - t0:.1f}s)")

    literals = bytearray(recipe.literals)
    report: dict[str, dict] = {}
    for entry in recipe.generated:
        rel = entry["path"]
        data = outputs[rel]
        t = time.perf_counter()
        matcher = Matcher(pool)
        if rel in COMPILERS:
            prog = COMPILERS[rel](data, matcher)
        elif rel in PLAIN:
            prog = compile_plain(data)
        else:
            raise SystemExit(f"voxel_precompile: unknown generated asset {rel}")
        program = prog.bytes()
        offset = len(literals)
        literals += program
        entry["ops"] = [["V", offset, len(program)]]
        report[rel] = {
            "bytes": len(data),
            "program": len(program),
            "seconds": round(time.perf_counter() - t, 1),
            "texels": dict(matcher.stats),
        }
        print(
            f"voxel_precompile: {rel:22s} {len(data):8d}B -> program {len(program):8d}B, "
            f"{time.perf_counter() - t:.1f}s, texels {matcher.stats}"
        )
        if matcher.stats["own"] > max_own_texels:
            raise SystemExit(
                f"voxel_precompile: {rel} holds {matcher.stats['own']} non-ROM texels (max {max_own_texels})"
            )

    recipe.literals = bytes(literals)

    # Round-trip proof: rebuild every generated file solely from ROM-reconstructed inputs.
    by_in = {e["path"]: e for e in recipe.inputs}

    def read_input(path: str) -> bytes | None:
        e = by_in.get(path)
        return None if e is None else build_entry(e, rom, recipe.literals, recipe.bitmaps)

    sources = pc.Sources(read_input)
    t_proof = time.perf_counter()
    for entry in recipe.generated:
        rebuilt = build_entry(entry, rom, recipe.literals, recipe.bitmaps, sources)
        if rebuilt != outputs[entry["path"]]:
            raise SystemExit(f"voxel_precompile: bytecode program failed exact rebuild for {entry['path']}")
    print(f"voxel_precompile: all {len(recipe.generated)} programs verified byte-for-byte ({time.perf_counter() - t_proof:.1f}s)")
    return report


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--recipe", type=Path, required=True, help="Recipe to update with precompiled `V` programs")
    ap.add_argument("--rom", type=Path, required=True, help="Clean GBA ROM matching the recipe")
    ap.add_argument("--voxel-dir", type=Path, default=ROOT / "assets" / "voxel", help="Directory containing voxel/*.bin")
    ap.add_argument("--intro-margins", type=Path, default=ROOT / "assets" / "ui" / "intro_margins.bin", help="intro_margins.bin path")
    ap.add_argument("--out", type=Path, default=None, help="Output recipe path (defaults to overwriting --recipe)")
    ap.add_argument("--report", type=Path, default=None, help="Optional JSON report path")
    ap.add_argument("--max-own-texels", type=int, default=0, help="Maximum allowed non-ROM texels")
    ap.add_argument("--refresh-generated", action="store_true", help="Allow updated size/CRC on re-generated outputs (e.g. ES buildings.bin)")
    args = ap.parse_args(argv)

    recipe = Recipe.load(args.recipe)
    rom = load_rom(args.rom)
    if rom.sha1 != recipe.rom_sha1:
        raise SystemExit(f"voxel_precompile: {args.rom} does not match recipe SHA-1 {recipe.rom_sha1}")

    outputs = {
        "voxel/buildings.bin": (args.voxel_dir / "buildings.bin").read_bytes(),
        "voxel/relief.bin": (args.voxel_dir / "relief.bin").read_bytes(),
    }

    work = Path(tempfile.mkdtemp(prefix="fireredvita-precompile-"))
    try:
        build_tree(rom.data, recipe, work)
        report = precompile(recipe, rom.data, outputs, work, args.max_own_texels, args.refresh_generated)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    out_path = args.out or args.recipe
    recipe.save(out_path)
    print(f"voxel_precompile: {out_path} ({out_path.stat().st_size >> 10} KiB)")
    if args.report:
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
