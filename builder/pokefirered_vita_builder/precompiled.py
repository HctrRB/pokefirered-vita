"""Precompiled voxel/stage generator programs (`op V` inside `emeraldvita.recipe`).

Derived from Emerald 3DS precompiled.py (CC BY-NC-SA 4.0) with strict type
annotations and bounded allocation checks.
"""

from __future__ import annotations

from array import array
from pathlib import Path

LIT, ZERO, COPY, PATHS, SRCS, TEX, COLOR, PIXEL, GLOW = range(1, 10)
SKIP_RUN, LIT_RUN, TILE_RUN, PAL_RUN = range(4)
GLOW_SKIP, GLOW_LIT, GLOW_TEXEL = range(3)
RASTER, PICA = 0, 1
LITTLE = array("H", [1]).tobytes() == b"\x01\x00"
# Devon window glass level emitted by voxel_night (not derived from texels).
OWN_GLASS = frozenset({180})
_PERMUTATIONS: dict[tuple[int, int], list[int]] = {}


class ProgramError(Exception):
    pass


def texel(colour: int, alpha: int = 1) -> int:
    """Convert a GBA BGR555 colour into a packed RGBA5551 texel."""
    return (colour & 31) << 11 | (colour >> 5 & 31) << 6 | (colour >> 10 & 31) << 1 | alpha


def glass(value: int) -> int:
    """Compute window-glass L8 alpha from an RGBA5551 texel."""
    r = (value >> 11 & 31) * 255 // 31
    g = (value >> 6 & 31) * 255 // 31
    b = (value >> 1 & 31) * 255 // 31
    return min(255, 128 + (r + g + b) // 6)


_GLASS = bytes(glass(v << 1) for v in range(1 << 15))


def pica_pairs(w: int, h: int) -> list[int]:
    """Return raster texel-pair index for each pair slot in a w x h PICA page."""
    key = (w, h)
    cached = _PERMUTATIONS.get(key)
    if cached is not None:
        return cached
    if w <= 0 or h <= 0 or w % 8 or h % 8:
        raise ProgramError(f"PICA texture dimensions must be positive multiples of 8, got {w}x{h}")
    half = w // 2
    tile = []
    for m in range(32):
        dx = ((m >> 1) & 1) | (((m >> 3) & 1) << 1)
        dy = (m & 1) | (((m >> 2) & 1) << 1) | (((m >> 4) & 1) << 2)
        tile.append(dy * half + dx)
    perm: list[int] = []
    for ty in range(0, h, 8):
        for tx in range(0, half, 4):
            base = ty * half + tx
            perm.extend(base + t for t in tile)
    _PERMUTATIONS[key] = perm
    return perm


def morton(w: int) -> tuple[int, ...]:
    """Return 8x8-strip PICA200 Morton destination offset per raster pixel."""
    tx = [0] * (8 * w)
    for y in range(8):
        for x in range(w):
            m = 0
            for bit in range(3):
                m |= ((x >> bit) & 1) << (2 * bit) | ((y >> bit) & 1) << (2 * bit + 1)
            tx[y * w + x] = (x // 8) * 64 + m
    return tuple(tx)


class Sources:
    """Cached ROM tileset 4bpp files and 16-colour BGR555 palettes."""

    def __init__(self, source) -> None:
        self.tree = Path(source) if isinstance(source, (str, Path)) else None
        self.blob_map = source if isinstance(source, dict) else None
        self.reader = source if callable(source) else None
        self.files: dict[str, bytes] = {}
        self.pals: dict[str, tuple[int, ...]] = {}
        self.tiles: dict[tuple[str, int, str], tuple[int, ...]] = {}
        self.morton_cache: dict[int, tuple[int, ...]] = {}

    def file(self, path: str) -> bytes:
        if path not in self.files:
            if self.reader is not None:
                data = self.reader(path)
                if data is None:
                    raise ProgramError(f"missing input {path}")
                self.files[path] = data
            elif self.blob_map is not None:
                if path not in self.blob_map:
                    raise ProgramError(f"missing input {path}")
                self.files[path] = self.blob_map[path]
            else:
                assert self.tree is not None
                full = self.tree / path
                if not full.is_file():
                    raise ProgramError(f"missing input {path}")
                self.files[path] = full.read_bytes()
        return self.files[path]

    def palette(self, path: str) -> tuple[int, ...]:
        if path not in self.pals:
            raw = self.file(path)
            if len(raw) < 32:
                raise ProgramError(f"truncated palette {path}")
            cols = array("H")
            cols.frombytes(raw[:32])
            if not LITTLE:
                cols.byteswap()
            self.pals[path] = tuple(texel(c) for c in cols)
        return self.pals[path]

    def pixel(self, path: str, tile: int, px: int) -> int:
        raw = self.file(path)
        base = tile * 32
        if base + 32 > len(raw):
            raise ProgramError(f"tile {tile} out of range in {path}")
        b = raw[base + (px >> 1)]
        return (b >> 4) if (px & 1) else (b & 0xF)

    def tile(self, tiles_path: str, tile: int, pal_path: str) -> tuple[int, ...]:
        key = (tiles_path, tile, pal_path)
        if key not in self.tiles:
            raw = self.file(tiles_path)
            base = tile * 32
            if base + 32 > len(raw):
                raise ProgramError(f"tile {tile} out of range in {tiles_path}")
            pal = self.palette(pal_path)
            row = raw[base : base + 32]
            px = [0] * 64
            for i in range(32):
                b = row[i]
                px[2 * i] = pal[b & 0xF]
                px[2 * i + 1] = pal[b >> 4]
            self.tiles[key] = tuple(px)
        return self.tiles[key]

    def strip_morton(self, w: int) -> tuple[int, ...]:
        if w not in self.morton_cache:
            self.morton_cache[w] = morton(w)
        return self.morton_cache[w]


class _Reader:
    def __init__(self, data: bytes) -> None:
        self.v = memoryview(data)
        self.pos = 0

    def done(self) -> bool:
        return self.pos >= len(self.v)

    def u8(self) -> int:
        val = self.v[self.pos]
        self.pos += 1
        return val

    def varint(self) -> int:
        out = shift = 0
        while True:
            b = self.v[self.pos]
            self.pos += 1
            out |= (b & 0x7F) << shift
            if not (b & 0x80):
                return out
            shift += 7

    def take(self, n: int) -> bytes:
        end = self.pos + n
        if end > len(self.v):
            raise ProgramError("program ends mid-operation")
        out = bytes(self.v[self.pos : end])
        self.pos = end
        return out


def run(program: bytes, sources: Sources, limit: int | None = None) -> bytes:
    """Execute one precompiled generator program and return exact output bytes."""
    r = _Reader(program)
    out = bytearray()
    paths: list[str] = []
    srcs: list[tuple[str, int, str]] = []
    last_tex: tuple[int, int] | None = None

    def grow(n: int) -> None:
        if limit is not None and len(out) + n > limit:
            raise ProgramError("program writes past the expected size")

    try:
        while not r.done():
            op = r.u8()
            if op == LIT:
                n = r.varint()
                grow(n)
                out += r.take(n)
            elif op == ZERO:
                n = r.varint()
                grow(n)
                out += bytes(n)
            elif op == COPY:
                src, n = r.varint(), r.varint()
                if src + n > len(out):
                    raise ProgramError("copy reads past written bytes")
                grow(n)
                out += out[src : src + n]
            elif op == PATHS:
                count = r.varint()
                paths = [r.take(r.varint()).decode("utf-8") for _ in range(count)]
            elif op == SRCS:
                count = r.varint()
                srcs = [(paths[r.varint()], r.varint(), paths[r.varint()]) for _ in range(count)]
            elif op == TEX:
                w, h, order = r.varint(), r.varint(), r.u8()
                if order not in (RASTER, PICA):
                    raise ProgramError(f"unknown texel order {order}")
                if order == PICA and (w % 8 or h % 8):
                    raise ProgramError("PICA texture dimensions must be multiples of 8")
                total = w * h
                grow(2 * total)
                texels = [0] * total
                pos = 0
                while pos < total:
                    k = r.u8()
                    kind = k & 3
                    if kind == SKIP_RUN:
                        pos += r.varint()
                    elif kind == LIT_RUN:
                        n = r.varint()
                        raw = array("H")
                        raw.frombytes(r.take(2 * n))
                        if not LITTLE:
                            raw.byteswap()
                        texels[pos : pos + n] = raw
                        pos += n
                    elif kind == TILE_RUN:
                        sid, b = r.varint(), r.u8()
                        length = ((k >> 2) & 7) + 1
                        row = b & 7
                        col = (b >> 3) & 7
                        step = -1 if (b & 0x40) else 1
                        alpha_mask = ~1 if (b & 0x80) else ~0
                        t_path, tile_id, p_path = srcs[sid]
                        tpx = sources.tile(t_path, tile_id, p_path)
                        row_off = row * 8
                        for j in range(length):
                            texels[pos + j] = tpx[row_off + col + j * step] & alpha_mask
                        pos += length
                    else:
                        pid, b, n = r.varint(), r.u8(), r.varint()
                        val = sources.palette(paths[pid])[b & 15]
                        if b & 0x80:
                            val &= ~1
                        texels[pos : pos + n] = [val] * n
                        pos += n
                if pos != total:
                    raise ProgramError("texel runs overrun their block")
                arr = array("H", texels)
                if not LITTLE:
                    arr.byteswap()
                raw_block = arr.tobytes()
                if order == PICA:
                    pairs = array("I", raw_block)
                    if pairs.itemsize != 4:
                        raise ProgramError("no 32-bit array type")
                    raw_block = array("I", [pairs[idx] for idx in pica_pairs(w, h)]).tobytes()
                last_tex = (len(out), total)
                out += raw_block
            elif op == GLOW:
                if last_tex is None:
                    raise ProgramError("glass with no texels before it")
                at, total = last_tex
                grow(total)
                glow = bytearray()
                while len(glow) < total:
                    k, n = r.u8(), r.varint()
                    if len(glow) + n > total:
                        raise ProgramError("glass runs overrun their block")
                    if k == GLOW_SKIP:
                        glow += bytes(n)
                    elif k == GLOW_LIT:
                        glow += r.take(n)
                    elif k == GLOW_TEXEL:
                        base_i = at + 2 * len(glow)
                        glow += bytes(_GLASS[(out[base_i + 2 * j] | (out[base_i + 2 * j + 1] << 8)) >> 1] for j in range(n))
                    else:
                        raise ProgramError(f"unknown glass run {k}")
                out += glow
            elif op == COLOR:
                pid, idx = r.varint(), r.u8()
                grow(2)
                val = sources.palette(paths[pid])[idx & 15]
                out += bytes((val & 0xFF, val >> 8))
            elif op == PIXEL:
                pid, tile, px, high = r.varint(), r.varint(), r.u8(), r.u8()
                grow(1)
                out.append(high | sources.pixel(paths[pid], tile, px))
            else:
                raise ProgramError(f"unknown operation {op} at {r.pos - 1}")
    except (IndexError, ValueError, OverflowError, UnicodeDecodeError) as exc:
        raise ProgramError(f"damaged program ({exc})") from exc
    return bytes(out)


def audit(program: bytes) -> dict:
    """Count operation totals and collect non-ROM literal bytes for release audit."""
    r = _Reader(program)
    out = {
        "tile texels": 0,
        "palette texels": 0,
        "own texels": 0,
        "skip texels": 0,
        "glass texels": 0,
        "own glass": 0,
        "own glass values": set(),
        "colours": 0,
        "pixels": 0,
        "literal": 0,
        "zero": 0,
        "copy": 0,
        "literals": [],
    }
    last: int | None = None
    try:
        while not r.done():
            op = r.u8()
            if op == LIT:
                n = r.varint()
                out["literals"].append(r.take(n))
                out["literal"] += n
            elif op == ZERO:
                out["zero"] += r.varint()
            elif op == COPY:
                r.varint()
                out["copy"] += r.varint()
            elif op == PATHS:
                for _ in range(r.varint()):
                    r.take(r.varint())
            elif op == SRCS:
                for _ in range(r.varint()):
                    r.varint(), r.varint(), r.varint()
            elif op == TEX:
                w, h, _ = r.varint(), r.varint(), r.u8()
                last = left = w * h
                while left > 0:
                    k = r.u8()
                    kind = k & 3
                    if kind == SKIP_RUN:
                        n = r.varint()
                        out["skip texels"] += n
                    elif kind == LIT_RUN:
                        n = r.varint()
                        r.take(2 * n)
                        out["own texels"] += n
                    elif kind == TILE_RUN:
                        r.varint(), r.u8()
                        n = (k >> 2 & 7) + 1
                        out["tile texels"] += n
                    else:
                        r.varint(), r.u8()
                        n = r.varint()
                        out["palette texels"] += n
                    left -= n
                if left:
                    raise ProgramError("texel runs overrun their block")
            elif op == GLOW:
                if last is None:
                    raise ProgramError("glass with no texels before it")
                left = last
                while left > 0:
                    k, n = r.u8(), r.varint()
                    if k == GLOW_LIT:
                        out["own glass values"].update(r.take(n))
                        out["own glass"] += n
                    elif k == GLOW_TEXEL:
                        out["glass texels"] += n
                    elif k != GLOW_SKIP:
                        raise ProgramError(f"unknown glass run {k}")
                    left -= n
                if left:
                    raise ProgramError("glass runs overrun their block")
            elif op == COLOR:
                r.varint(), r.u8()
                out["colours"] += 1
            elif op == PIXEL:
                r.varint(), r.varint(), r.u8(), r.u8()
                out["pixels"] += 1
            else:
                raise ProgramError(f"unknown operation {op} at {r.pos - 1}")
    except (IndexError, ValueError, OverflowError) as exc:
        raise ProgramError(f"damaged program ({exc})") from exc
    return out


summary = audit
