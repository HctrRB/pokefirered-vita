"""Recipes: rebuild every ROM-derived file of emeraldvita.pak and VPK assets.

Container format (`EM3DRCP1` v1):
  b"EM3DRCP1" + u32 json_len + lzma(metadata JSON) + lzma(literal pool).
Derived from Emerald 3DS recipe.py (CC BY-NC-SA 4.0).
"""

from __future__ import annotations

import json
import lzma
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

MAGIC = b"EM3DRCP1"
SCHEMA = 1
HEADER_SIZE = len(MAGIC) + 4

_META_FIELDS = (
    ("engine_abi", int, True),
    ("rom_sha1", str, True),
    ("release", str, True),
    ("entries", list, True),
    ("bitmaps", list, False),
    ("generated", list, False),
    ("inputs", list, False),
    ("vtree", dict, False),
    ("ui_atlas_crc", int, False),
)
_TYPE_NAMES = {int: "an integer", str: "a string", list: "a list", dict: "an object"}


class RecipeError(Exception):
    pass


def _decode_header(head: bytes) -> int:
    if not head or head[: len(MAGIC)] != MAGIC[: len(head)]:
        raise RecipeError("Not an Emerald Vita recipe")
    if len(head) < HEADER_SIZE:
        raise RecipeError(f"Damaged recipe: header truncated ({len(head)} of {HEADER_SIZE} bytes)")
    return struct.unpack_from("<I", head, len(MAGIC))[0]


def _decompress(blob: bytes, what: str) -> bytes:
    try:
        return lzma.decompress(blob)
    except lzma.LZMAError as exc:
        raise RecipeError(f"Damaged recipe: {what} cannot be decompressed ({exc})") from exc


def _decode_meta(blob: bytes, size: int) -> dict:
    if len(blob) != size:
        raise RecipeError(f"Damaged recipe: metadata truncated ({len(blob)} of {size} bytes)")
    raw = _decompress(blob, "metadata")
    try:
        meta = json.loads(raw)
    except ValueError as exc:
        raise RecipeError(f"Damaged recipe: metadata is not valid JSON ({exc})") from exc
    if not isinstance(meta, dict):
        raise RecipeError("Damaged recipe: metadata is not an object")
    return meta


def _check_field(meta: dict, key: str, kind: type, required: bool) -> None:
    if key not in meta:
        if required:
            raise RecipeError(f"Damaged recipe: metadata has no {key!r}")
        return
    value = meta[key]
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise RecipeError(f"Damaged recipe: metadata {key!r} must be {_TYPE_NAMES[kind]}")


def _validate_meta(meta: dict) -> None:
    if meta.get("schema", SCHEMA) != SCHEMA:
        raise RecipeError(f"Unsupported recipe schema {meta.get('schema')!r}")
    for key, kind, required in _META_FIELDS:
        _check_field(meta, key, kind, required)


@dataclass
class Recipe:
    engine_abi: int
    rom_sha1: str
    release: str
    entries: list[dict]
    bitmaps: list[list[int]] = field(default_factory=list)
    literals: bytes = b""
    generated: list[dict] = field(default_factory=list)
    inputs: list[dict] = field(default_factory=list)
    vtree: dict = field(default_factory=dict)
    ui_atlas_crc: int | None = None

    @classmethod
    def from_bytes(cls, data: bytes) -> "Recipe":
        size = _decode_header(data[:HEADER_SIZE])
        if len(data) < HEADER_SIZE + size:
            raise RecipeError("Damaged recipe: metadata truncated")
        meta = _decode_meta(data[HEADER_SIZE : HEADER_SIZE + size], size)
        _validate_meta(meta)
        literals = _decompress(data[HEADER_SIZE + size :], "literal pool")
        return cls(
            engine_abi=meta["engine_abi"],
            rom_sha1=meta["rom_sha1"],
            release=meta["release"],
            entries=meta["entries"],
            bitmaps=meta.get("bitmaps", []),
            literals=literals,
            generated=meta.get("generated", []),
            inputs=meta.get("inputs", []),
            vtree=meta.get("vtree", {}),
            ui_atlas_crc=meta.get("ui_atlas_crc"),
        )

    @classmethod
    def load(cls, path: Path) -> "Recipe":
        return cls.from_bytes(Path(path).read_bytes())

    def to_bytes(self) -> bytes:
        meta = json.dumps(
            {
                "schema": SCHEMA,
                "engine_abi": self.engine_abi,
                "rom_sha1": self.rom_sha1,
                "release": self.release,
                "entries": self.entries,
                "bitmaps": self.bitmaps,
                "generated": self.generated,
                "inputs": self.inputs,
                "vtree": self.vtree,
                **({"ui_atlas_crc": self.ui_atlas_crc} if self.ui_atlas_crc is not None else {}),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        meta_z = lzma.compress(meta, preset=6)
        lit_z = lzma.compress(self.literals, preset=6)
        return MAGIC + struct.pack("<I", len(meta_z)) + meta_z + lit_z

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.to_bytes())


def recipe_rom_sha1(path: Path) -> str:
    """Read only the target ROM SHA-1 from a recipe's compressed metadata header."""
    with Path(path).open("rb") as fh:
        size = _decode_header(fh.read(HEADER_SIZE))
        meta = _decode_meta(fh.read(size), size)
    sha1 = meta.get("rom_sha1")
    if not isinstance(sha1, str) or len(sha1) != 40:
        raise RecipeError("Damaged recipe: missing valid rom_sha1")
    return sha1


def lz77_decompress(data: bytes, offset: int) -> bytes:
    """Decompress GBA BIOS type-0x10 LZ77 stream starting at `offset`."""
    if offset < 0 or offset + 4 > len(data) or data[offset] != 0x10:
        raise RecipeError(f"Not GBA LZ77 data at offset {offset:#x}")
    size = data[offset + 1] | (data[offset + 2] << 8) | (data[offset + 3] << 16)
    out = bytearray()
    i = offset + 4
    n = len(data)
    while len(out) < size:
        if i >= n:
            raise RecipeError(f"Truncated LZ77 stream at offset {offset:#x}")
        flags = data[i]
        i += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                if i + 2 > n:
                    raise RecipeError(f"Truncated LZ77 token at offset {offset:#x}")
                b0, b1 = data[i], data[i + 1]
                i += 2
                length = (b0 >> 4) + 3
                disp = (((b0 & 0xF) << 8) | b1) + 1
                if disp > len(out):
                    raise RecipeError(f"Invalid LZ77 back-reference at offset {offset:#x}")
                for _ in range(length):
                    out.append(out[-disp])
            else:
                if i >= n:
                    raise RecipeError(f"Truncated LZ77 literal at offset {offset:#x}")
                out.append(data[i])
                i += 1
    return bytes(out[:size])


def apply_bitmap(src: bytes, dst: bytearray, bitmap: list[int]) -> None:
    """Remap bits from a source C record into `dst` according to `bitmap`."""
    for bit_idx, s in enumerate(bitmap):
        val = 0 if s == -1 else 1 if s == -2 else (src[s >> 3] >> (s & 7)) & 1
        if val:
            dst[bit_idx >> 3] |= 1 << (bit_idx & 7)


def build_entry(entry: dict, rom: bytes, literals: bytes, bitmaps: list[list[int]], sources=None) -> bytes:
    """Execute one recipe entry to rebuild an exact output file."""
    out = bytearray()
    for op in entry["ops"]:
        kind = op[0]
        if kind == "C":
            _, off, length = op
            if off < 0 or off + length > len(rom):
                raise RecipeError(f"{entry['path']}: ROM range out of bounds")
            out += rom[off : off + length]
        elif kind == "F":
            out += bytes([op[1]]) * op[2]
        elif kind == "L":
            _, off, length = op
            out += literals[off : off + length]
        elif kind == "Z":
            out += lz77_decompress(rom, op[1])
        elif kind == "R":
            _, off, src_stride, dst_stride, count, index = op
            bitmap = bitmaps[index]
            for k in range(count):
                rec = bytearray(dst_stride)
                apply_bitmap(rom[off + k * src_stride : off + (k + 1) * src_stride], rec, bitmap)
                out += rec
        elif kind == "V":
            from . import precompiled

            if (
                len(op) != 3
                or not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in op[1:])
                or op[1] + op[2] > len(literals)
            ):
                raise RecipeError(f"{entry['path']}: damaged program reference {op!r}")
            if sources is None:
                raise RecipeError(f"{entry['path']}: a program with nothing to read")
            _, off, length = op
            try:
                out += precompiled.run(literals[off : off + length], sources, limit=max(0, entry["size"] - len(out)))
            except precompiled.ProgramError as exc:
                raise RecipeError(f"{entry['path']}: {exc}") from exc
        else:
            raise RecipeError(f"{entry['path']}: unknown operation {kind!r}")
    for dst_off, off, length in entry.get("patches", ()):
        out[dst_off : dst_off + length] = literals[off : off + length]
    data = bytes(out)
    crc = zlib.crc32(data) & 0xFFFFFFFF
    if len(data) != entry["size"] or crc != entry["crc"]:
        raise RecipeError(
            f"{entry['path']} does not match the expected result "
            f"(size {len(data)}/{entry['size']}, CRC {crc:08x}/{entry['crc']:08x})"
        )
    return data
