#!/usr/bin/env python3
"""Stage engine/abi.bin and pack game data into fireredvita.pak (`EM3DPAK\\0` v1)."""

from __future__ import annotations

import argparse
import re
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pak

# Official Retail FireRed SHA-1 digests keyed by GAME_LANGUAGE macro
ROM_PROFILES = {
    "LANGUAGE_ENGLISH": bytes.fromhex("dd5945db9b930750cb39d00c84da8571feebf417"),
    "LANGUAGE_SPANISH": bytes.fromhex("ab8f6bfe0ccdaf41188cd015c8c74c314d02296a"),
}

GAME_LANG_RE = re.compile(r"^\s*#\s*define\s+GAME_LANGUAGE\s+\(?\s*(LANGUAGE_[A-Z_]+)\s*\)?", re.M)


def collect_game_files(game_dir: Path) -> list[tuple[str, Path]]:
    files: list[tuple[str, Path]] = []
    for path in sorted(game_dir.rglob("*")):
        if path.is_file() and path.name != ".gitignore":
            rel = path.relative_to(game_dir).as_posix()
            files.append((rel, path))
    if not files:
        raise SystemExit(f"staging: no game files found under {game_dir}")
    return files


def compute_abi(files: list[tuple[str, Path]]) -> tuple[int, int]:
    items: list[tuple[str, int, int]] = []
    total_bytes = 0
    for rel, path in files:
        data = path.read_bytes()
        total_bytes += len(data)
        items.append((rel, len(data), zlib.crc32(data) & 0xFFFFFFFF))
    return pak.engine_abi(items), total_bytes


def resolve_rom_sha1(rom: Path | None, global_h: Path | None) -> bytes:
    if rom is not None:
        return pak.sha1_of(rom)
    if global_h is not None and global_h.is_file():
        m = GAME_LANG_RE.search(global_h.read_text(encoding="utf-8", errors="ignore"))
        if m and m.group(1) in ROM_PROFILES:
            return ROM_PROFILES[m.group(1)]
    return b"\x00" * 20


def cmd_abi(args: argparse.Namespace) -> None:
    files = collect_game_files(args.game_dir.resolve())
    abi, total_bytes = compute_abi(files)
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    blob = struct.pack("<I", abi)
    if not out.exists() or out.read_bytes() != blob:
        out.write_bytes(blob)
    print(
        f"staging: engine ABI {abi:08x} over {len(files)} data files "
        f"({total_bytes / 1048576:.1f} MiB) -> {out}"
    )


def cmd_pak(args: argparse.Namespace) -> None:
    files = collect_game_files(args.game_dir.resolve())
    abi, _ = compute_abi(files)
    sha1 = resolve_rom_sha1(args.rom.resolve() if args.rom else None, args.global_h.resolve() if args.global_h else None)
    out_pak = args.out.resolve()

    if args.abi_file is not None:
        args.abi_file.parent.mkdir(parents=True, exist_ok=True)
        blob = struct.pack("<I", abi)
        if not args.abi_file.exists() or args.abi_file.read_bytes() != blob:
            args.abi_file.write_bytes(blob)

    entries = ((rel, path.read_bytes()) for rel, path in files)
    info = pak.write_pak(out_pak, entries, abi, sha1)
    with pak.PakReader(out_pak) as reader:
        reader.verify()
    print(
        f"staging: {info['entries']} entries, {info['bytes'] / 1048576:.1f} MiB "
        f"(archive {info['file_bytes'] / 1048576:.1f} MiB), ABI {abi:08x} -> {out_pak}"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_abi = sub.add_parser("abi")
    p_abi.add_argument("--game-dir", type=Path, required=True)
    p_abi.add_argument("--out", type=Path, required=True)

    p_pak = sub.add_parser("pak")
    p_pak.add_argument("--game-dir", type=Path, required=True)
    p_pak.add_argument("--out", type=Path, required=True)
    p_pak.add_argument("--abi-file", type=Path, default=None)
    p_pak.add_argument("--global-h", type=Path, default=None)
    p_pak.add_argument("--rom", type=Path, default=None)

    args = parser.parse_args(argv)
    if args.cmd == "abi":
        cmd_abi(args)
    else:
        cmd_pak(args)


if __name__ == "__main__":
    main()
