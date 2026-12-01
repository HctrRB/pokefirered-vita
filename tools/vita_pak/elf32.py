#!/usr/bin/env python3
"""Minimal pure-Python 32-bit little-endian ARM ELF reader."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

PT_LOAD = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3
SHT_NOBITS = 8
SHT_REL = 9

STB_LOCAL = 0
STB_GLOBAL = 1
STB_WEAK = 2

STT_NOTYPE = 0
STT_OBJECT = 1
STT_FUNC = 2
STT_SECTION = 3
STT_FILE = 4

SHN_UNDEF = 0
SHN_ABS = 0xFFF1

R_ARM_ABS32 = 2
R_ARM_TARGET1 = 38


@dataclass(frozen=True)
class ElfSegment:
    p_type: int
    offset: int
    vaddr: int
    paddr: int
    filesz: int
    memsz: int
    flags: int
    align: int


@dataclass(frozen=True)
class ElfSection:
    index: int
    name: str
    sh_type: int
    flags: int
    addr: int
    offset: int
    size: int
    link: int
    info: int
    addralign: int
    entsize: int


@dataclass(frozen=True)
class ElfSymbol:
    index: int
    name: str
    value: int
    size: int
    bind: int
    sym_type: int
    shndx: int
    file_name: str | None


class Elf32:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.data = self.path.read_bytes()
        if len(self.data) < 52 or self.data[:4] != b"\x7fELF":
            raise ValueError(f"Not an ELF file: {path}")
        if self.data[4] != 1 or self.data[5] != 1:
            raise ValueError(f"Expected 32-bit little-endian ELF: {path}")

        (
            _,
            self.e_type,
            self.e_machine,
            _,
            self.e_entry,
            e_phoff,
            e_shoff,
            _,
            _,
            e_phentsize,
            e_phnum,
            e_shentsize,
            e_shnum,
            e_shstrndx,
        ) = struct.unpack_from("<16sHHIIIIIHHHHHH", self.data, 0)

        if self.e_machine != 40:
            raise ValueError(f"Expected ARM ELF (e_machine=40), got {self.e_machine}: {path}")

        self.load_segments: list[ElfSegment] = []
        for i in range(e_phnum):
            ph = struct.unpack_from("<IIIIIIII", self.data, e_phoff + i * e_phentsize)
            seg = ElfSegment(*ph)
            if seg.p_type == PT_LOAD:
                self.load_segments.append(seg)
        self.load_segments.sort(key=lambda s: s.vaddr)

        raw_shdrs = [
            struct.unpack_from("<IIIIIIIIII", self.data, e_shoff + i * e_shentsize)
            for i in range(e_shnum)
        ]
        shstr_off, shstr_size = raw_shdrs[e_shstrndx][4], raw_shdrs[e_shstrndx][5]
        shstr = self.data[shstr_off : shstr_off + shstr_size]

        def read_cstr(blob: bytes, off: int) -> str:
            if off >= len(blob):
                return ""
            end = blob.find(b"\x00", off)
            if end < 0:
                end = len(blob)
            return blob[off:end].decode("utf-8", errors="replace")

        self.sections: list[ElfSection] = []
        self.by_name: dict[str, ElfSection] = {}
        for idx, sh in enumerate(raw_shdrs):
            name = read_cstr(shstr, sh[0])
            sec = ElfSection(idx, name, sh[1], sh[2], sh[3], sh[4], sh[5], sh[6], sh[7], sh[8], sh[9])
            self.sections.append(sec)
            if name and name not in self.by_name:
                self.by_name[name] = sec

        self.symbols: list[ElfSymbol] = []
        for sec in self.sections:
            if sec.sh_type != SHT_SYMTAB:
                continue
            str_sec = self.sections[sec.link]
            strtab = self.data[str_sec.offset : str_sec.offset + str_sec.size]
            ent_size = sec.entsize or 16
            count = sec.size // ent_size
            cur_file: str | None = None
            for idx in range(count):
                st_name, st_value, st_size, st_info, _, st_shndx = struct.unpack_from(
                    "<IIIBBH", self.data, sec.offset + idx * ent_size
                )
                bind = st_info >> 4
                sym_type = st_info & 0xF
                name = read_cstr(strtab, st_name)
                if sym_type == STT_FILE:
                    cur_file = name or None
                sym_file = cur_file if bind == STB_LOCAL else None
                self.symbols.append(ElfSymbol(idx, name, st_value, st_size, bind, sym_type, st_shndx, sym_file))
            break

    def section_bytes(self, sec_name: str) -> bytes:
        sec = self.by_name[sec_name]
        if sec.sh_type == SHT_NOBITS:
            return b"\x00" * sec.size
        return self.data[sec.offset : sec.offset + sec.size]

    def relocations_for_section(self, target_sec_name: str) -> list[tuple[int, int, ElfSymbol]]:
        target = self.by_name.get(target_sec_name)
        if target is None:
            return []
        out: list[tuple[int, int, ElfSymbol]] = []
        for sec in self.sections:
            if sec.sh_type != SHT_REL or sec.info != target.index:
                continue
            ent_size = sec.entsize or 8
            count = sec.size // ent_size
            for i in range(count):
                r_offset, r_info = struct.unpack_from("<II", self.data, sec.offset + i * ent_size)
                r_type = r_info & 0xFF
                r_sym = r_info >> 8
                out.append((r_offset, r_type, self.symbols[r_sym]))
        return out

    def global_defined_symbols(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for sym in self.symbols:
            if sym.bind in (STB_GLOBAL, STB_WEAK) and sym.shndx != SHN_UNDEF and sym.name:
                out[sym.name] = sym.value
        return out
