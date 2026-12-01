#!/usr/bin/env python3
"""Extract .vita_gamedata from the PROGBITS image ELF into gamedata.bin + gamedata.rel."""

from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from elf32 import R_ARM_ABS32, R_ARM_TARGET1, SHT_NOBITS
from vita_bundle import inspect_elf_layout, write_vitarel_v2

SECTION = ".vita_gamedata"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True, help="PROGBITS staging ELF")
    parser.add_argument("--elf", type=Path, required=True, help="NOLOAD shipped ELF")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--rel-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    img_elf, img_seg0_ref, img_seg1_ref, img_seg1_start, img_syms = inspect_elf_layout(args.image.resolve())
    run_elf, run_seg0_ref, run_seg1_ref, run_seg1_start, run_syms = inspect_elf_layout(args.elf.resolve())

    if SECTION not in img_elf.by_name or SECTION not in run_elf.by_name:
        raise SystemExit(f"gen_gamedata_bundle: {SECTION} missing from one of the ELFs")

    img_sec = img_elf.by_name[SECTION]
    run_sec = run_elf.by_name[SECTION]
    if img_sec.sh_type == SHT_NOBITS or run_sec.sh_type != SHT_NOBITS:
        raise SystemExit("gen_gamedata_bundle: expected PROGBITS in --image and SHT_NOBITS in --elf")
    if (img_sec.addr, img_sec.size) != (run_sec.addr, run_sec.size):
        raise SystemExit(
            f"gen_gamedata_bundle: {SECTION} layout mismatch "
            f"({img_sec.addr:#x}+{img_sec.size:#x} vs {run_sec.addr:#x}+{run_sec.size:#x})"
        )
    if (img_seg0_ref, img_seg1_ref, img_seg1_start) != (run_seg0_ref, run_seg1_ref, run_seg1_start):
        raise SystemExit(
            "gen_gamedata_bundle: segment anchors differ between --image and --elf "
            f"({img_seg0_ref:#x},{img_seg1_ref:#x},{img_seg1_start:#x} vs "
            f"{run_seg0_ref:#x},{run_seg1_ref:#x},{run_seg1_start:#x})"
        )

    diff = sorted(name for name in set(img_syms) | set(run_syms) if img_syms.get(name) != run_syms.get(name))
    if diff:
        raise SystemExit(
            f"gen_gamedata_bundle: {len(diff)} global symbol(s) differ between --image and --elf, "
            f"e.g. {diff[:10]}"
        )

    start_sym = img_syms.get("__start_vita_gamedata")
    stop_sym = img_syms.get("__stop_vita_gamedata")
    if start_sym is None or stop_sym is None:
        raise SystemExit("gen_gamedata_bundle: __start_vita_gamedata/__stop_vita_gamedata missing")
    if start_sym != img_sec.addr or stop_sym < img_sec.addr or (stop_sym - start_sym) < img_sec.size:
        raise SystemExit("gen_gamedata_bundle: __start/__stop symbols do not match section bounds")

    target_size = stop_sym - start_sym
    payload = bytearray(img_elf.section_bytes(SECTION))
    if len(payload) < target_size:
        payload.extend(b"\x00" * (target_size - len(payload)))
    start = start_sym
    end = stop_sym
    bss_start = img_syms.get("__bss_start", end)

    internal: list[int] = []
    seg0_external: list[int] = []
    seg1_external: list[int] = []

    for site, r_type, _ in img_elf.relocations_for_section(SECTION):
        if r_type not in (R_ARM_ABS32, R_ARM_TARGET1):
            raise SystemExit(f"gen_gamedata_bundle: unsupported relocation type {r_type}")
        if site < start or site + 4 > end:
            raise SystemExit(f"gen_gamedata_bundle: relocation site {site:#x} outside {SECTION}")
        rel = site - start
        val = struct.unpack_from("<I", payload, rel)[0]
        if start <= val < end:
            struct.pack_into("<I", payload, rel, val - start)
            internal.append(rel)
        elif val == end and end < bss_start:
            struct.pack_into("<I", payload, rel, target_size)
            internal.append(rel)
        elif val >= img_seg1_start:
            seg1_external.append(rel)
        else:
            seg0_external.append(rel)

    out_dir = args.out_dir.resolve()
    rel_out_dir = args.rel_dir.resolve() if args.rel_dir else out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "gamedata.bin").write_bytes(payload)
    write_vitarel_v2(
        rel_out_dir / "gamedata.rel",
        len(payload),
        run_seg0_ref,
        run_seg1_ref,
        internal,
        seg0_external,
        seg1_external,
    )
    print(
        f"gen_gamedata_bundle: payload={len(payload)} bytes, internal={len(internal)}, "
        f"seg0={len(seg0_external)}, seg1={len(seg1_external)}, region={start:08x}"
    )


if __name__ == "__main__":
    main()
