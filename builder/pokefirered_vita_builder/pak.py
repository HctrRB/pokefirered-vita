"""Read, write, and verify emeraldvita.pak (`EM3DPAK\\0` schema v1).

Byte-for-byte compatible with src/platform/vita/vita_pak_format.c and
tools/vita_pak/pak.py (derived from Emerald 3DS's pak format).
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from pathlib import Path
from typing import Iterable

MAGIC = b"EM3DPAK\x00"
SCHEMA_VERSION = 1
HEADER_FMT = "<8sII20sIQQII"
HEADER_SIZE = struct.calcsize(HEADER_FMT)
ENTRY_FMT = "<QIIQIIII"
ENTRY_SIZE = struct.calcsize(ENTRY_FMT)
FLAG_COMPRESSED = 1 << 0
PAYLOAD_ALIGN = 32

assert HEADER_SIZE == 64
assert ENTRY_SIZE == 40


def align_up(value: int, align: int = PAYLOAD_ALIGN) -> int:
    return (value + align - 1) & ~(align - 1)


def crc32_bytes(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


def fnv1a_64(text: str) -> int:
    value = 0xCBF29CE484222325
    for byte in text.encode("utf-8"):
        value ^= byte
        value = (value * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return value


def sha1_of(path: Path) -> bytes:
    h = hashlib.sha1()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.digest()


def engine_abi(items: Iterable[tuple[str, int, int]]) -> int:
    """Compute a 32-bit ABI digest over sorted (relpath, rawSize, crc32) tuples."""
    crc = 0
    for rel, size, file_crc in sorted(items, key=lambda x: x[0]):
        rec = f"{rel}\0{size}:{file_crc:08x}\n".encode("utf-8")
        crc = zlib.crc32(rec, crc)
    return crc & 0xFFFFFFFF


def write_pak(
    out_path: Path,
    files: Iterable[tuple[str, bytes]],
    abi: int,
    rom_sha1: bytes,
) -> dict[str, int]:
    """Write an uncompressed aligned EM3DPAK v1 archive to disk."""
    if len(rom_sha1) != 20:
        raise ValueError(f"Expected 20-byte ROM SHA-1, got {len(rom_sha1)}")

    materialized: list[tuple[int, str, bytes, int]] = []
    seen_ids: dict[int, str] = {}
    for rel, raw in files:
        norm = rel.replace("\\", "/")
        entry_id = fnv1a_64(norm)
        if entry_id in seen_ids:
            raise ValueError(f"FNV-1a 64 hash collision: {seen_ids[entry_id]} vs {norm}")
        seen_ids[entry_id] = norm
        materialized.append((entry_id, norm, raw, crc32_bytes(raw)))

    if not materialized:
        raise ValueError("Refusing to write empty pak")

    materialized.sort(key=lambda item: item[0])
    entry_count = len(materialized)
    index_offset = HEADER_SIZE
    index_size = entry_count * ENTRY_SIZE
    data_offset = align_up(index_offset + index_size, PAYLOAD_ALIGN)

    cursor = data_offset
    index_buf = bytearray()
    for entry_id, _, raw, raw_crc in materialized:
        raw_len = len(raw)
        index_buf.extend(
            struct.pack(
                ENTRY_FMT,
                entry_id,
                0,
                0,
                cursor,
                raw_len,
                raw_len,
                raw_crc,
                0,
            )
        )
        cursor = align_up(cursor + raw_len, PAYLOAD_ALIGN)

    index_crc = crc32_bytes(bytes(index_buf))
    header_wo_crc = struct.pack(
        "<8sII20sIQQI",
        MAGIC,
        SCHEMA_VERSION,
        abi & 0xFFFFFFFF,
        rom_sha1,
        entry_count,
        index_offset,
        data_offset,
        index_crc,
    )
    header_crc = crc32_bytes(header_wo_crc)
    header = header_wo_crc + struct.pack("<I", header_crc)
    assert len(header) == HEADER_SIZE

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        f.write(header)
        f.write(index_buf)
        pad = data_offset - f.tell()
        if pad > 0:
            f.write(b"\x00" * pad)
        for _, _, raw, _ in materialized:
            f.write(raw)
            rem = align_up(len(raw), PAYLOAD_ALIGN) - len(raw)
            if rem > 0:
                f.write(b"\x00" * rem)

    total_raw = sum(len(raw) for _, _, raw, _ in materialized)
    return {"entries": entry_count, "bytes": total_raw, "file_bytes": out_path.stat().st_size}


class PakReader:
    """Reader and integrity verifier for EM3DPAK archives."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._fp = self.path.open("rb")
        raw_hdr = self._fp.read(HEADER_SIZE)
        if len(raw_hdr) != HEADER_SIZE:
            raise ValueError("Truncated pak header")
        (
            magic,
            schema_version,
            self.engine_abi,
            self.rom_sha1,
            self.entry_count,
            self.index_offset,
            self.data_offset,
            self.index_crc32,
            self.header_crc32,
        ) = struct.unpack(HEADER_FMT, raw_hdr)
        if magic != MAGIC or schema_version != SCHEMA_VERSION:
            raise ValueError(f"Unsupported pak header: magic={magic!r} ver={schema_version}")
        if crc32_bytes(raw_hdr[:-4]) != self.header_crc32:
            raise ValueError("Pak header CRC-32 mismatch")
        self._fp.seek(self.index_offset)
        raw_idx = self._fp.read(self.entry_count * ENTRY_SIZE)
        if len(raw_idx) != self.entry_count * ENTRY_SIZE:
            raise ValueError("Truncated pak index")
        if crc32_bytes(raw_idx) != self.index_crc32:
            raise ValueError("Pak index CRC-32 mismatch")
        self.entries: list[tuple[int, int, int, int, int, int, int, int]] = []
        self._by_id: dict[int, int] = {}
        prev_id = -1
        for i in range(self.entry_count):
            row = struct.unpack_from(ENTRY_FMT, raw_idx, i * ENTRY_SIZE)
            if row[0] <= prev_id:
                raise ValueError("Pak index is not strictly sorted by path hash")
            prev_id = row[0]
            self._by_id[row[0]] = i
            self.entries.append(row)

    def __enter__(self) -> "PakReader":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    def find(self, path: str):
        idx = self._by_id.get(fnv1a_64(path.replace("\\", "/")))
        return None if idx is None else self.entries[idx]

    def read_entry(self, entry) -> bytes:
        _, _, flags, offset, stored_size, raw_size, crc32_val, _ = entry
        if flags & FLAG_COMPRESSED or stored_size != raw_size:
            raise ValueError("Compressed pak entries are not supported in Vita runtime")
        self._fp.seek(offset)
        data = self._fp.read(stored_size)
        if len(data) != stored_size:
            raise ValueError("Truncated pak entry payload")
        if crc32_bytes(data) != crc32_val:
            raise ValueError("Pak entry CRC-32 mismatch")
        return data

    def verify(self) -> None:
        for entry in self.entries:
            self.read_entry(entry)
