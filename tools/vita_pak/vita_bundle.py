#!/usr/bin/env python3
"""Emit Vita bundle reservation objects (.bss blobs, keep roots) and VITAREL v2 tables.

Unlike single-segment platforms, PS Vita separates Segment 0 (RX code + Seg0 rodata)
from Segment 1 (RW data + .vita_gamedata + .bss) with independent ASLR slides, so
VITAREL v2 records three relocation lists per bundle:
  - internal     (+ target bundle base after subtracting payload link origin)
  - seg0External (+ (&AgbMain - seg0RefLinkAddr))
  - seg1External (+ (&__vita_seg1_ref - seg1RefLinkAddr))
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from elf32 import (
    Elf32,
    R_ARM_ABS32,
    R_ARM_TARGET1,
    SHN_ABS,
    SHN_UNDEF,
    STB_LOCAL,
    STT_FILE,
    STT_SECTION,
)

VITAREL_MAGIC = b"VITAREL\x00"
VITAREL_VERSION = 2
VITAREL_HEADER = struct.Struct("<8sIIIIIII")
assert VITAREL_HEADER.size == 36

SEG0_REF_SYMBOL = "AgbMain"
SEG1_REF_SYMBOL = "__vita_seg1_ref"


def inspect_elf_layout(elf_path: Path) -> tuple[Elf32, int, int, int, dict[str, int]]:
    elf = Elf32(elf_path)
    if len(elf.load_segments) < 2:
        raise SystemExit(f"Expected >= 2 PT_LOAD segments in {elf_path}, found {len(elf.load_segments)}")

    seg0 = elf.load_segments[0]
    seg1 = elf.load_segments[1]
    global_syms = elf.global_defined_symbols()

    for req in (SEG0_REF_SYMBOL, SEG1_REF_SYMBOL):
        if req not in global_syms:
            raise SystemExit(f"Required relocation anchor {req} not found in {elf_path}")

    seg0_ref = global_syms[SEG0_REF_SYMBOL]
    seg1_ref = global_syms[SEG1_REF_SYMBOL]
    if not (seg0.vaddr <= (seg0_ref & ~1) < seg0.vaddr + seg0.memsz):
        raise SystemExit(f"{SEG0_REF_SYMBOL} ({seg0_ref:#010x}) lies outside Segment 0")
    if not (seg1.vaddr <= seg1_ref < seg1.vaddr + seg1.memsz):
        raise SystemExit(f"{SEG1_REF_SYMBOL} ({seg1_ref:#010x}) lies outside Segment 1")

    return elf, seg0_ref, seg1_ref, seg1.vaddr, global_syms


def write_vitarel_v2(
    out_path: Path,
    payload_size: int,
    seg0_ref: int,
    seg1_ref: int,
    internal: list[int],
    seg0_external: list[int],
    seg1_external: list[int],
) -> None:
    internal.sort()
    seg0_external.sort()
    seg1_external.sort()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        f.write(
            VITAREL_HEADER.pack(
                VITAREL_MAGIC,
                VITAREL_VERSION,
                payload_size,
                seg0_ref,
                seg1_ref,
                len(internal),
                len(seg0_external),
                len(seg1_external),
            )
        )
        for group in (internal, seg0_external, seg1_external):
            if group:
                f.write(struct.pack(f"<{len(group)}I", *group))


class Bundle:
    def __init__(
        self,
        tag: str,
        section: str,
        blob_symbol: str,
        payload_name: str,
        reloc_name: str,
    ) -> None:
        self.tag = tag
        self.section = section
        self.blob_symbol = blob_symbol
        self.payload_name = payload_name
        self.reloc_name = reloc_name

    def load(
        self, objects: list[Path]
    ) -> tuple[list[tuple[Path, Elf32, int, bytearray]], dict[str, int], int]:
        missing = [str(o) for o in objects if not o.exists()]
        if missing:
            raise SystemExit(f"{self.tag}: missing objects:\n  " + "\n  ".join(missing))

        sections: list[tuple[Path, Elf32, int, bytearray]] = []
        offsets: dict[str, int] = {}
        total = 0

        for obj_path in objects:
            elf = Elf32(obj_path)
            sec = elf.by_name.get(self.section)
            if sec is None:
                raise SystemExit(f"{self.tag}: section {self.section} missing in {obj_path}")
            data = bytearray(elf.section_bytes(self.section))
            while len(data) % 4 != 0:
                data.append(0)

            for sym in elf.symbols:
                if (
                    sym.bind != STB_LOCAL
                    and sym.shndx == sec.index
                    and sym.sym_type not in (STT_SECTION, STT_FILE)
                    and sym.name
                ):
                    if sym.name in offsets:
                        raise SystemExit(f"{self.tag}: {sym.name} is defined by two objects")
                    offsets[sym.name] = total + sym.value

            sections.append((obj_path, elf, total, data))
            total += len(data)

        return sections, offsets, total

    def write_blob_asm(self, offsets: dict[str, int], size: int, out_asm: Path) -> None:
        by_offset: dict[int, list[str]] = {}
        for name, offset in offsets.items():
            by_offset.setdefault(offset, []).append(name)

        out_asm.parent.mkdir(parents=True, exist_ok=True)
        sec_suffix = self.blob_symbol.lstrip("_")
        with out_asm.open("w", encoding="ascii", newline="\n") as f:
            f.write(
                f"/* Generated by tools/vita_pak/{self.tag}.py --blob. Do not edit. */\n"
                f'\t.section .bss.{sec_suffix}, "aw", %nobits\n'
                "\t.align 4\n"
                f"\t.global {self.blob_symbol}\n"
                f"{self.blob_symbol}:\n"
            )
            cursor = 0
            for offset in sorted(by_offset):
                if offset > cursor:
                    f.write(f"\t.space {offset - cursor}\n")
                    cursor = offset
                for name in sorted(by_offset[offset]):
                    f.write(f"\t.global {name}\n{name}:\n")
            if size > cursor:
                f.write(f"\t.space {size - cursor}\n")
            f.write(f"\t.global {self.blob_symbol}_end\n{self.blob_symbol}_end:\n")
        print(f"{self.tag}: {len(offsets)} symbols over {size} bytes -> {out_asm}")

    def write_keep_asm(
        self,
        sections: list[tuple[Path, Elf32, int, bytearray]],
        offsets: dict[str, int],
        out_asm: Path,
        keep_symbol: str,
    ) -> None:
        wanted: set[str] = set()
        for obj_path, elf, _, _ in sections:
            target_sec = elf.by_name[self.section]
            for _, r_type, sym in elf.relocations_for_section(self.section):
                if r_type not in (R_ARM_ABS32, R_ARM_TARGET1):
                    raise SystemExit(f"{self.tag}: unsupported reloc type {r_type} in {obj_path}")
                if sym.sym_type == STT_SECTION or sym.shndx == target_sec.index:
                    continue
                if sym.name and sym.name not in offsets:
                    wanted.add(sym.name)

        sec_suffix = keep_symbol.lstrip("_")
        lines = [
            f"/* Generated by tools/vita_pak/{self.tag}.py --blob. Do not edit. */",
            f'\t.section .rodata.{sec_suffix}, "a", %progbits',
            "\t.align 2",
            f"\t.global {keep_symbol}",
            f"{keep_symbol}:",
        ]
        lines += [f"\t.4byte {name}" for name in sorted(wanted)]
        lines += [f"\t.global {keep_symbol}_end", f"{keep_symbol}_end:", ""]
        out_asm.parent.mkdir(parents=True, exist_ok=True)
        out_asm.write_text("\n".join(lines), encoding="ascii", newline="\n")
        print(f"{self.tag}: {len(wanted)} handlers kept -> {out_asm}")

    def write_bundle(
        self,
        sections: list[tuple[Path, Elf32, int, bytearray]],
        offsets: dict[str, int],
        size: int,
        elf_path: Path,
        out_dir: Path,
        rel_dir: Path | None = None,
    ) -> None:
        _, seg0_ref, seg1_ref, seg1_start, global_syms = inspect_elf_layout(elf_path)
        blob_start = global_syms.get(self.blob_symbol)
        blob_end = global_syms.get(f"{self.blob_symbol}_end")
        if blob_start is None or blob_end is None:
            raise SystemExit(f"{self.tag}: {self.blob_symbol}[_end] missing from {elf_path}")
        if blob_end - blob_start != size:
            raise SystemExit(
                f"{self.tag}: ELF blob size {blob_end - blob_start} != payload size {size}"
            )

        internal: list[int] = []
        seg0_external: list[int] = []
        seg1_external: list[int] = []
        unresolved: set[str] = set()

        for obj_path, elf, base, data in sections:
            sec = elf.by_name[self.section]
            for site, r_type, sym in elf.relocations_for_section(self.section):
                if r_type not in (R_ARM_ABS32, R_ARM_TARGET1):
                    raise SystemExit(f"{self.tag}: unsupported reloc type {r_type} in {obj_path}")
                if site + 4 > len(data):
                    raise SystemExit(f"{self.tag}: relocation site {site:#x} out of bounds in {obj_path}")

                addend = struct.unpack_from("<I", data, site)[0]
                if sym.sym_type == STT_SECTION:
                    if sym.shndx != sec.index:
                        raise SystemExit(
                            f"{self.tag}: cross-section local reloc in {obj_path} to shndx={sym.shndx}"
                        )
                    struct.pack_into("<I", data, site, (base + addend) & 0xFFFFFFFF)
                    internal.append(base + site)
                elif sym.bind == STB_LOCAL:
                    if sym.shndx != sec.index:
                        raise SystemExit(
                            f"{self.tag}: local non-section reloc {sym.name} outside {self.section} in {obj_path}"
                        )
                    struct.pack_into("<I", data, site, (base + sym.value + addend) & 0xFFFFFFFF)
                    internal.append(base + site)
                elif sym.name in offsets:
                    struct.pack_into("<I", data, site, (offsets[sym.name] + addend) & 0xFFFFFFFF)
                    internal.append(base + site)
                elif sym.name in global_syms:
                    target_addr = (global_syms[sym.name] + addend) & 0xFFFFFFFF
                    struct.pack_into("<I", data, site, target_addr)
                    if sym.shndx == SHN_ABS:
                        raise SystemExit(f"{self.tag}: unexpected SHN_ABS external symbol {sym.name}")
                    if target_addr >= seg1_start:
                        seg1_external.append(base + site)
                    else:
                        seg0_external.append(base + site)
                else:
                    unresolved.add(sym.name or f"<sym#{sym.index}@{obj_path.name}>")

        if unresolved:
            sample = ", ".join(sorted(unresolved)[:20])
            raise SystemExit(f"{self.tag}: {len(unresolved)} unresolved symbol(s): {sample}")

        payload = bytearray()
        for _, _, _, data in sections:
            payload.extend(data)
        if len(payload) != size:
            raise SystemExit(f"{self.tag}: payload size changed ({len(payload)} != {size})")

        out_dir.mkdir(parents=True, exist_ok=True)
        rel_out_dir = rel_dir if rel_dir is not None else out_dir
        (out_dir / self.payload_name).write_bytes(payload)
        write_vitarel_v2(
            rel_out_dir / self.reloc_name,
            len(payload),
            seg0_ref,
            seg1_ref,
            internal,
            seg0_external,
            seg1_external,
        )
        print(
            f"{self.tag}: payload={len(payload)} bytes, internal={len(internal)}, "
            f"seg0={len(seg0_external)}, seg1={len(seg1_external)}, region={blob_start:08x}"
        )
