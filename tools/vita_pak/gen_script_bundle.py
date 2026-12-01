#!/usr/bin/env python3
"""Externalise GBA script bytecode (script_data) into scripts/scripts.bin + scripts.rel."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vita_bundle import Bundle

BUNDLE = Bundle(
    tag="gen_script_bundle",
    section="script_data",
    blob_symbol="__vita_script_blob",
    payload_name="scripts.bin",
    reloc_name="scripts.rel",
)


def load_object_list(args: argparse.Namespace) -> list[Path]:
    paths: list[Path] = list(args.objects or [])
    if args.objects_rsp is not None:
        base = args.objects_rsp.parent
        for line in args.objects_rsp.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s:
                p = Path(s)
                paths.append(p if p.is_absolute() else base / p)
    if not paths:
        raise SystemExit("gen_script_bundle: provide --objects and/or --objects-rsp")
    return sorted(p.resolve() for p in paths)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", nargs="*", type=Path, default=[])
    parser.add_argument("--objects-rsp", type=Path, default=None)
    parser.add_argument("--blob-asm", type=Path, default=None)
    parser.add_argument("--keep-asm", type=Path, default=None)
    parser.add_argument("--elf", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--rel-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.blob_asm is None and args.out_dir is None:
        parser.error("Provide --blob-asm/--keep-asm and/or --elf/--out-dir")

    objects = load_object_list(args)
    sections, offsets, size = BUNDLE.load(objects)
    if args.blob_asm is not None:
        BUNDLE.write_blob_asm(offsets, size, args.blob_asm.resolve())
        if args.keep_asm is not None:
            BUNDLE.write_keep_asm(sections, offsets, args.keep_asm.resolve(), "__vita_script_keep")
    if args.out_dir is not None:
        if args.elf is None:
            parser.error("--elf is required with --out-dir")
        BUNDLE.write_bundle(
            sections,
            offsets,
            size,
            args.elf.resolve(),
            args.out_dir.resolve(),
            args.rel_dir.resolve() if args.rel_dir else None,
        )


if __name__ == "__main__":
    main()
