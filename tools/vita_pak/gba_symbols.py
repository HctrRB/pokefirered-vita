#!/usr/bin/env python3
"""Deterministic GBA ROM symbol resolution for vtree and gamedata recipes.

Supports loading precomputed symbol tables (.elf via nm or numeric .s.gz), and
also discovers MapLayouts, Tilesets, MapHeaders, pointer-interleaved tables,
and packed-vs-aligned structs directly from a clean Emerald GBA ROM + the
linked `.vita_gamedata` ELF image without requiring an external GBA ELF.
"""

from __future__ import annotations

import gzip
import json
import re
import struct
import subprocess
from math import gcd
from pathlib import Path

from elf32 import Elf32

ROM_BASE = 0x08000000
MAX_ROM_PTR = ROM_BASE + 0x01000000


def divisors_desc(n: int) -> list[int]:
    """Return all positive divisors of `n` in descending order."""
    return sorted(
        {d for i in range(1, int(n**0.5) + 1) if n % i == 0 for d in (i, n // i)},
        reverse=True,
    )


def _columns(blob: bytes, stride: int, count: int) -> list[int]:
    """Return bitmasks per bit column over `count` records of `stride` bytes."""
    cols = [0] * (stride * 8)
    for k in range(count):
        rec = blob[k * stride : (k + 1) * stride]
        for byte_i, byte in enumerate(rec):
            if byte:
                for bit in range(8):
                    if (byte >> bit) & 1:
                        cols[byte_i * 8 + bit] |= 1 << k
    return cols


def apply_bitmap(src: bytes, dst: bytearray, bitmap: list[int]) -> None:
    """Apply a bit-column mapping onto a zeroed destination record buffer."""
    for bit_i, sbit in enumerate(bitmap):
        if sbit == -1:
            bit = 0
        elif sbit == -2:
            bit = 1
        else:
            bit = (src[sbit >> 3] >> (sbit & 7)) & 1
        if bit:
            dst[bit_i >> 3] |= 1 << (bit_i & 7)


def find_remap(dst: bytes, dst_mask: bytes, src: bytes) -> tuple[int, int, int, list[int]] | None:
    """Express `dst` records as bit projections of `src` records outside `dst_mask`."""
    g = gcd(len(dst), len(src))
    full_mask = bytes(0xFF if m else 0 for m in dst_mask)
    for count in divisors_desc(g):
        if count < 4:
            break
        dst_stride, src_stride = len(dst) // count, len(src) // count
        if dst_stride > 96 or src_stride > 96:
            continue
        full = (1 << count) - 1
        sc = _columns(src, src_stride, count)
        dc = _columns(dst, dst_stride, count)
        mc = _columns(full_mask, dst_stride, count)
        where: dict[int, int] = {}
        for idx, col in enumerate(sc):
            where.setdefault(col, idx)
        bitmap: list[int] = []
        ok = True
        for idx, col in enumerate(dc):
            m = mc[idx]
            if m == full:
                bitmap.append(-1)
                continue
            keep = full & ~m
            want = col & keep
            if m == 0 and col in where:
                bitmap.append(where[col])
            elif want == 0:
                bitmap.append(-1)
            elif want == keep:
                bitmap.append(-2)
            else:
                hit = next((s for s, sv in enumerate(sc) if (sv & keep) == want), None)
                if hit is None:
                    ok = False
                    break
                bitmap.append(hit)
        if ok:
            if all(b < 0 for b in bitmap):
                return None
            return src_stride, dst_stride, count, bitmap
    return None


def find_projection(dst: bytes, dst_mask: bytes, src: bytes) -> tuple[int, int, int, list[int]] | None:
    """Express short structs whose byte fields shifted/shrunk monotonically."""
    for count in divisors_desc(gcd(len(dst), len(src))):
        ds, ss = len(dst) // count, len(src) // count
        if ds > ss or ss > 96:
            continue
        recs_d = [dst[k * ds : (k + 1) * ds] for k in range(count)]
        recs_m = [dst_mask[k * ds : (k + 1) * ds] for k in range(count)]
        recs_s = [src[k * ss : (k + 1) * ss] for k in range(count)]
        mapping: list[int | None] = []
        s = 0
        ok = True
        for j in range(ds):
            if all(m[j] for m in recs_m):
                mapping.append(None)
                continue
            while s < ss and not all(recs_m[k][j] or recs_d[k][j] == recs_s[k][s] for k in range(count)):
                s += 1
            if s >= ss:
                ok = False
                break
            mapping.append(s)
            s += 1
        if not ok:
            continue
        bitmap: list[int] = []
        for slot in mapping:
            for b in range(8):
                bitmap.append(-1 if slot is None else slot * 8 + b)
        return ss, ds, count, bitmap
    return None


def load_s_gz(path: Path) -> dict[str, tuple[int, int]]:
    """Load `(rom_off, size)` symbols from a gzipped GNU-as `.equ`/`.size` listing."""
    equ: dict[str, int] = {}
    sizes: dict[str, int] = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if line.startswith(".equ "):
                name, val = line[5:].split(", ", 1)
                equ[name.strip()] = int(val.strip(), 0)
            elif line.startswith(".size "):
                name, val = line[6:].split(", ", 1)
                sizes[name.strip()] = int(val.strip(), 0)
    return {
        name: (addr - ROM_BASE, sizes.get(name, 0))
        for name, addr in equ.items()
        if ROM_BASE <= addr < MAX_ROM_PTR
    }


def load_nm_elf(nm_tool: str, elf: Path) -> dict[str, tuple[int, int]]:
    """Load `(rom_off, size)` symbols from a GBA ELF via `nm -S`."""
    out = subprocess.check_output([nm_tool, "-S", "--defined-only", str(elf)], text=True, errors="ignore")
    res: dict[str, tuple[int, int]] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 4 and not parts[3].startswith("$"):
            addr = int(parts[0], 16)
            if ROM_BASE <= addr < MAX_ROM_PTR:
                res.setdefault(parts[3], (addr - ROM_BASE, int(parts[1], 16)))
    return res


def _is_rom_ptr(value: int, rom_len: int) -> bool:
    return ROM_BASE <= value < ROM_BASE + rom_len


def _is_opt_rom_ptr(value: int, rom_len: int) -> bool:
    return value == 0 or _is_rom_ptr(value, rom_len)


def find_vtree_symbols(rom: bytes, root: Path) -> dict[str, int]:
    """Locate `gMapLayouts`, layouts, `gTileset_*`, `gMapGroups`, and map headers in `rom`."""
    syms: dict[str, int] = {}
    rom_len = len(rom)

    layouts = json.loads((root / "data/layouts/layouts.json").read_text(encoding="utf-8"))["layouts"]
    if not layouts:
        raise ValueError("layouts.json is empty")
    l0 = layouts[0]
    b0 = (root / l0["border_filepath"]).read_bytes()
    m0 = (root / l0["blockdata_filepath"]).read_bytes()
    lo0 = -1
    mpos = 0
    while lo0 < 0:
        moff = rom.find(m0, mpos)
        if moff < 0:
            break
        bpos = 0
        while True:
            boff = rom.find(b0, bpos)
            if boff < 0:
                break
            pat0 = struct.pack("<iiII", l0["width"], l0["height"], ROM_BASE + boff, ROM_BASE + moff)
            cand = rom.find(pat0)
            if cand >= 0 and cand % 4 == 0:
                lo0 = cand
                break
            bpos = boff + 1
        mpos = moff + 1
    if lo0 < 0:
        raise ValueError("Unable to locate first MapLayout struct in ROM")

    ml0_ptr = struct.pack("<I", ROM_BASE + lo0)
    g_map_layouts = -1
    pos = 0
    while True:
        off = rom.find(ml0_ptr, pos)
        if off < 0:
            break
        if off % 4 == 0 and off + len(layouts) * 4 <= rom_len:
            ptrs = struct.unpack_from("<4I", rom, off)
            if all(_is_rom_ptr(p, rom_len) for p in ptrs):
                w1, h1 = struct.unpack_from("<ii", rom, ptrs[1] - ROM_BASE)
                if (w1, h1) == (layouts[1]["width"], layouts[1]["height"]):
                    g_map_layouts = off
                    break
        pos = off + 4
    if g_map_layouts < 0:
        raise ValueError("Unable to locate gMapLayouts table in ROM")

    syms["gMapLayouts"] = g_map_layouts
    layout_ptrs = struct.unpack_from(f"<{len(layouts)}I", rom, g_map_layouts)
    layout_id_of: dict[str, int] = {}
    for idx, (entry, ptr) in enumerate(zip(layouts, layout_ptrs), start=1):
        if "id" in entry:
            layout_id_of[entry["id"]] = idx
        if "name" not in entry or ptr == 0:
            continue
        off = ptr - ROM_BASE
        syms[entry["name"]] = off
        _, _, _, _, p_ts, s_ts = struct.unpack_from("<iiIIII", rom, off)
        if p_ts and entry.get("primary_tileset", "NULL") != "NULL":
            syms.setdefault(entry["primary_tileset"], p_ts - ROM_BASE)
        if s_ts and entry.get("secondary_tileset", "NULL") != "NULL":
            syms.setdefault(entry["secondary_tileset"], s_ts - ROM_BASE)

    mt_text = (root / "include/constants/map_types.h").read_text(encoding="utf-8")
    map_type_val = {k: int(v) for k, v in re.findall(r"#define\s+(MAP_TYPE_\w+)\s+(\d+)", mt_text)}
    groups = json.loads((root / "data/maps/map_groups.json").read_text(encoding="utf-8"))
    order = groups["group_order"]

    def map_sig(folder: str) -> tuple[int, int, int, int]:
        mj = json.loads((root / "data/maps" / folder / "map.json").read_text(encoding="utf-8"))
        return (
            layout_id_of[mj["layout"]],
            map_type_val[mj["map_type"]],
            len(mj.get("warp_events", [])),
            len(mj.get("connections") or []),
        )

    def check_header(hdr_off: int, sig: tuple[int, int, int, int]) -> bool:
        if hdr_off < 0 or hdr_off + 28 > rom_len or hdr_off % 4 != 0:
            return False
        lid, mtype = struct.unpack_from("<H", rom, hdr_off + 0x12)[0], rom[hdr_off + 0x17]
        if (lid, mtype) != (sig[0], sig[1]):
            return False
        mptr, ev, _, con, _, _ = struct.unpack_from("<IIIIHH", rom, hdr_off)
        if not _is_rom_ptr(mptr, rom_len):
            return False
        if not _is_opt_rom_ptr(ev, rom_len) or not _is_opt_rom_ptr(con, rom_len):
            return False
        warps = rom[ev - ROM_BASE + 1] if ev else 0
        conns = struct.unpack_from("<i", rom, con - ROM_BASE)[0] if con else 0
        return warps == sig[2] and conns == sig[3]

    g0_sigs = [map_sig(folder) for folder in groups[order[0]]]
    pat_lid = struct.pack("<H", g0_sigs[0][0])
    cand0: list[int] = []
    pos = 0
    while True:
        idx = rom.find(pat_lid, pos)
        if idx < 0:
            break
        hdr = idx - 0x12
        if hdr >= 0 and check_header(hdr, g0_sigs[0]):
            cand0.append(ROM_BASE + hdr)
        pos = idx + 2

    g_map_groups = -1
    for p0 in cand0:
        b0_ptr = struct.pack("<I", p0)
        q = 0
        while True:
            t = rom.find(b0_ptr, q)
            if t < 0:
                break
            if t % 4 == 0 and t + len(g0_sigs) * 4 <= rom_len:
                ptrs = struct.unpack_from(f"<{len(g0_sigs)}I", rom, t)
                if all(check_header(ptrs[k] - ROM_BASE, g0_sigs[k]) for k in range(len(g0_sigs))):
                    gt = struct.pack("<I", ROM_BASE + t)
                    g = rom.find(gt)
                    if g >= 0 and g % 4 == 0:
                        g_map_groups = g
                        break
            q = t + 4
        if g_map_groups >= 0:
            break
    if g_map_groups < 0:
        raise ValueError("Unable to locate gMapGroups table in ROM")

    syms["gMapGroups"] = g_map_groups
    group_ptrs = struct.unpack_from(f"<{len(order)}I", rom, g_map_groups)
    for g_idx, group_name in enumerate(order):
        folders = groups[group_name]
        m_ptrs = struct.unpack_from(f"<{len(folders)}I", rom, group_ptrs[g_idx] - ROM_BASE)
        for ptr, folder in zip(m_ptrs, folders):
            mj = json.loads((root / "data/maps" / folder / "map.json").read_text(encoding="utf-8"))
            syms[mj["name"]] = ptr - ROM_BASE
    return syms


def _probe_pointer_table(rom: bytes, dst: bytes, dmask: bytes) -> int | None:
    """Locate equal-stride pointer-interleaved structs inside `rom` via non-mask runs."""
    sz = len(dst)
    if sz < 16:
        return None
    for stride in (8, 12, 16, 20, 24):
        if sz % stride:
            continue
        count = sz // stride
        if count < 4:
            continue
        # Ensure relocation pattern and non-mask bytes align cleanly across first records.
        pat0 = dmask[:stride]
        if not any(pat0) or all(pat0):
            continue
        if any(dmask[k * stride : (k + 1) * stride] != pat0 for k in range(min(count, 8))):
            continue
        non_mask_spans: list[tuple[int, int]] = []
        p = 0
        while p < stride:
            if not pat0[p]:
                q = p
                while q < stride and not pat0[q]:
                    q += 1
                non_mask_spans.append((p, q))
                p = q
            else:
                p += 1
        ptr_offs = [k for k in range(0, stride - 3, 4) if all(pat0[k : k + 4])]
        if not non_mask_spans or not ptr_offs:
            continue
        # Choose a non-zero non-mask slice in record 0 or 1 to anchor search in ROM.
        anchor_rec, anchor_span, needle = -1, (0, 0), b""
        for s_off, e_off in non_mask_spans:
            if e_off - s_off >= 2:
                for r_idx in (0, 1, 2):
                    if r_idx < count:
                        cand_b = dst[r_idx * stride + s_off : r_idx * stride + e_off]
                        if any(cand_b) and len(cand_b) >= 4:
                            anchor_rec, anchor_span, needle = r_idx, (s_off, e_off), cand_b
                            break
                if needle:
                    break
        if not needle:
            s_off, e_off = non_mask_spans[0]
            if e_off - s_off >= 2:
                for r_idx in range(min(count, 6)):
                    cand_b = dst[r_idx * stride + s_off : r_idx * stride + e_off]
                    if any(cand_b):
                        anchor_rec, anchor_span, needle = r_idx, (s_off, e_off), cand_b
                        break
        if not needle:
            return None

        pos = 0
        rom_len = len(rom)
        check_n = min(count, 16)
        while True:
            hit = rom.find(needle, pos)
            if hit < 0:
                break
            cand_off = hit - anchor_rec * stride - anchor_span[0]
            pos = hit + 1
            if cand_off < 0 or cand_off % 4 != 0 or cand_off + sz > rom_len:
                continue
            ok = True
            for k in range(check_n):
                rbase = cand_off + k * stride
                dbase = k * stride
                for po in ptr_offs:
                    pval = struct.unpack_from("<I", rom, rbase + po)[0]
                    if not _is_opt_rom_ptr(pval, rom_len):
                        ok = False
                        break
                if not ok:
                    break
                for a, b in non_mask_spans:
                    if rom[rbase + a : rbase + b] != dst[dbase + a : dbase + b]:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                # Verify remainder of table matches outside mask
                full_ok = all(
                    rom[cand_off + k * stride + a : cand_off + k * stride + b]
                    == dst[k * stride + a : k * stride + b]
                    for k in range(check_n, count)
                    for a, b in non_mask_spans
                )
                if full_ok:
                    return cand_off
    return None


def _probe_packed_table(
    rom: bytes,
    dst: bytes,
    learnt: dict[int, list[tuple[int, list[int]]]],
) -> tuple[int, tuple[int, int, int, list[int]]] | None:
    """Locate structs whose GBA layout has extra padding or widened bitfields."""
    sz = len(dst)
    rom_len = len(rom)

    # First replay any already-learnt record bitmap against ROM using a 4+B non-trivial anchor.
    for ds, shapes in learnt.items():
        if ds > sz or sz % ds:
            continue
        count = sz // ds
        if count < 2:
            continue
        for ss, bitmap in shapes:
            runs: list[tuple[int, int]] = []
            b = 0
            while b + 8 <= ds * 8:
                sb0 = bitmap[b]
                if sb0 >= 0 and sb0 % 8 == 0 and all(bitmap[b + j] == sb0 + j for j in range(8)):
                    runs.append((b // 8, sb0 // 8))
                b += 8
            if not runs:
                continue
            d0, s0 = runs[0]
            run_len = 1
            while (
                run_len < len(runs)
                and runs[run_len][0] == d0 + run_len
                and runs[run_len][1] == s0 + run_len
            ):
                run_len += 1
            if run_len < 4:
                continue
            # Pick first record whose contiguous slice has entropy.
            anchor = next(
                (
                    k
                    for k in range(min(count, 32))
                    if len(set(dst[k * ds + d0 : k * ds + d0 + run_len])) >= 3
                ),
                -1,
            )
            if anchor < 0:
                continue
            needle = dst[anchor * ds + d0 : anchor * ds + d0 + run_len]
            pos = 0
            hits = 0
            while hits < 32:
                hit = rom.find(needle, pos)
                if hit < 0:
                    break
                hits += 1
                pos = hit + 1
                cand = hit - anchor * ss - s0
                if cand < 0 or cand % 2 != 0 or cand + count * ss > rom_len:
                    continue
                buf = bytearray(ds)
                ok = True
                for k in range(count):
                    buf[:] = b"\x00" * ds
                    apply_bitmap(rom[cand + k * ss : cand + (k + 1) * ss], buf, bitmap)
                    if buf != dst[k * ds : (k + 1) * ds]:
                        ok = False
                        break
                if ok:
                    return cand, (ss, ds, count, bitmap)

    if sz < 24:
        return None
    # Restrict search to common GBA struct sizes so arbitrary tables don't trigger slow scans.
    for ds in divisors_desc(sz):
        count = sz // ds
        if count < 4 or ds not in (2, 3, 6, 7, 9, 10, 12, 14, 16, 18, 20, 24, 26, 86):
            continue
        if ds == 3 and sz % 18 == 0 and count >= 16:
            # Scan whole table for first 3-record group with >=3 distinct values.
            anchor_idx = next(
                (
                    k
                    for k in range(0, count - 4, 3)
                    if any(dst[k * 3 : (k + 3) * 3]) and len(set(dst[k * 3 : (k + 3) * 3])) >= 3
                ),
                -1,
            )
            if anchor_idx >= 0:
                padded3 = b"".join(
                    dst[(anchor_idx + j) * 3 : (anchor_idx + j + 1) * 3] + b"\x00" for j in range(3)
                )
                pos = 0
                hits = 0
                while hits < 8:
                    hit = rom.find(padded3, pos)
                    if hit < 0:
                        break
                    hits += 1
                    pos = hit + 1
                    cand = hit - anchor_idx * 4
                    if 0 <= cand and cand % 4 == 0 and cand + count * 4 <= rom_len:
                        found = find_remap(dst, bytes(sz), rom[cand : cand + count * 4])
                        if found:
                            return cand, found
        if ds >= 6:
            anchor_idx = next(
                (
                    k
                    for k in range(count - 2)
                    if any(dst[k * ds : (k + 1) * ds])
                    and len(set(dst[k * ds : (k + 1) * ds])) >= 3
                ),
                -1,
            )
            if anchor_idx >= 0:
                # Find nearest non-zero sibling record within 6 slots (handles sparse multi-slot tables like gEvolutionTable).
                sib_idx = next(
                    (
                        j
                        for j in range(anchor_idx + 1, min(count, anchor_idx + 8))
                        if any(dst[j * ds : (j + 1) * ds]) and len(set(dst[j * ds : (j + 1) * ds])) >= 2
                    ),
                    -1,
                )
                if sib_idx >= 0:
                    slice_len = min(ds, 10)
                    rec0 = dst[anchor_idx * ds : anchor_idx * ds + slice_len]
                    rec_sib = dst[sib_idx * ds : sib_idx * ds + slice_len]
                    delta = sib_idx - anchor_idx
                    pos = 0
                    hits = 0
                    while hits < 16:
                        hit = rom.find(rec0, pos)
                        if hit < 0:
                            break
                        hits += 1
                        pos = hit + 1
                        if hit % 2 != 0:
                            continue
                        for pad in (1, 2, 3, 4):
                            ss = ds + pad
                            cand = hit - anchor_idx * ss
                            if cand < 0 or cand % 2 != 0 or cand + count * ss > rom_len:
                                continue
                            if rom[hit + delta * ss : hit + delta * ss + slice_len] == rec_sib:
                                found = find_remap(dst, bytes(sz), rom[cand : cand + count * ss])
                                if found:
                                    return cand, found
        if ds in (2, 7, 9, 26) and count >= 16:
            # Handle interior-aligned struct gaps: gMonFrontPicCoords (2->4), gContestMoves (7->8),
            # gBattleMoves_ROM (9->12), gSpeciesInfo_ROM (26->28).
            anchor_idx = next(
                (
                    k
                    for k in range(count - 2)
                    if len(set(dst[k * ds : (k + 1) * ds])) >= (2 if ds == 2 else 3)
                ),
                -1,
            )
            if anchor_idx >= 0:
                if ds == 2:
                    # Pack two 2->4 records (`rec0 + 00 00 + rec1`) to form a 6-byte anchor.
                    needle = dst[anchor_idx * 2 : anchor_idx * 2 + 2] + b"\x00\x00" + dst[(anchor_idx + 1) * 2 : (anchor_idx + 1) * 2 + 2]
                    nxt_pat = dst[(anchor_idx + 2) * 2 : (anchor_idx + 2) * 2 + 2]
                    ss_list, nxt_off = (4,), 8
                elif ds == 7:
                    needle = dst[anchor_idx * 7 : anchor_idx * 7 + 5]
                    nxt_pat = dst[(anchor_idx + 1) * 7 : (anchor_idx + 1) * 7 + 5]
                    ss_list, nxt_off = (8,), 8
                elif ds == 9:
                    needle = dst[anchor_idx * 9 : anchor_idx * 9 + 5]
                    nxt_pat = dst[(anchor_idx + 1) * 9 : (anchor_idx + 1) * 9 + 5]
                    ss_list, nxt_off = (12,), 12
                else:  # ds == 26
                    needle = dst[anchor_idx * 26 : anchor_idx * 26 + 8]
                    nxt_pat = dst[(anchor_idx + 1) * 26 : (anchor_idx + 1) * 26 + 8]
                    ss_list, nxt_off = (28,), 28
                pos = 0
                hits = 0
                while hits < 32:
                    hit = rom.find(needle, pos)
                    if hit < 0:
                        break
                    hits += 1
                    pos = hit + 1
                    for ss in ss_list:
                        cand = hit - anchor_idx * ss
                        if cand < 0 or cand % 2 != 0 or cand + count * ss > rom_len:
                            continue
                        nxt = hit + nxt_off
                        if nxt + len(nxt_pat) <= rom_len and rom[nxt : nxt + len(nxt_pat)] == nxt_pat:
                            found = find_remap(dst, bytes(sz), rom[cand : cand + count * ss])
                            if found:
                                return cand, found
    return None


def resolve_gamedata(
    rom: bytes,
    image_elf: Path,
    gd: bytes,
    mask: bytearray,
    root: Path | None = None,
    external_syms: dict[str, tuple[int, int]] | None = None,
) -> tuple[dict[int, int], dict[int, tuple], set[str]]:
    """Resolve `.vita_gamedata` hints, struct remaps, and known GBA symbol names."""
    elf = Elf32(image_elf)
    by_name: dict[str, list] = {}
    for s in elf.symbols:
        if s.name and not s.name.startswith("$"):
            by_name.setdefault(s.name, []).append(s)

    vg_start = by_name["__start_vita_gamedata"][0].value
    vg_end = by_name["__stop_vita_gamedata"][0].value
    singletons = {
        name: syms[0]
        for name, syms in by_name.items()
        if len(syms) == 1 and vg_start <= syms[0].value < vg_end
    }

    ext = dict(external_syms or {})
    known_names: set[str] = set(ext)
    if root is not None:
        vsyms = find_vtree_symbols(rom, root)
        known_names.update(vsyms)
        for k, v in vsyms.items():
            ext.setdefault(k, (v, 0))

    hints: dict[int, int] = {}
    remaps: dict[int, tuple] = {}
    pending_remap: list[tuple[int, int, int, int]] = []
    learnt: dict[int, list[tuple[int, list[int]]]] = {}

    for name, sym in singletons.items():
        gkey = name if name in ext else (name[:-4] if name.endswith("_ROM") and name[:-4] in ext else None)
        if gkey is None:
            continue
        off = sym.value - vg_start
        goff, gsz = ext[gkey]
        if not (0 <= off < len(gd)):
            continue
        hints[off] = goff
        sz = sym.size
        if sz < 2 or gsz < 2 or off + sz > len(gd) or goff + gsz > len(rom):
            continue
        if sz < 16:
            pending_remap.append((off, sz, goff, gsz))
            continue
        dst, src, dmask = gd[off : off + sz], rom[goff : goff + gsz], bytes(mask[off : off + sz])
        if sz == gsz and all(dmask[k] or dst[k] == src[k] for k in range(sz)):
            continue
        found = find_remap(dst, dmask, src)
        if found:
            ss, ds, count, bitmap = found
            remaps[off] = (sz, goff, ss, ds, count, bitmap)
            if count >= 16:
                learnt.setdefault(ds, [])
                if (ss, bitmap) not in learnt[ds]:
                    learnt[ds].append((ss, bitmap))
        else:
            pending_remap.append((off, sz, goff, gsz))

    # Replay learnt record remaps & byte projections on short tables with known ROM offsets.
    for off, sz, goff, gsz in pending_remap:
        dst, src, dmask = gd[off : off + sz], rom[goff : goff + gsz], bytes(mask[off : off + sz])
        if sz == gsz and all(dmask[k] or dst[k] == src[k] for k in range(sz)):
            continue
        matched = None
        for ds, shapes in learnt.items():
            if sz % ds:
                continue
            count = sz // ds
            for ss, bitmap in shapes:
                if gsz != count * ss:
                    continue
                out = bytearray()
                for k in range(count):
                    rec = bytearray(ds)
                    apply_bitmap(src[k * ss : (k + 1) * ss], rec, bitmap)
                    out += rec
                if all(dmask[k] or out[k] == dst[k] for k in range(sz)):
                    matched = (ss, ds, count, bitmap)
                    break
            if matched:
                break
        if matched is None:
            matched = find_projection(dst, dmask, src)
        if matched is not None:
            ss, ds, count, bitmap = matched
            remaps[off] = (sz, goff, ss, ds, count, bitmap)

    # Skip objects already present verbatim in ROM (check a >=32B interior sample, not 8B prefix).
    idx32 = {rom[off : off + 32] for off in range(0, len(rom) - 31, 4)}
    unresolved = sorted(
        (sym.size, sym.value - vg_start, name)
        for name, sym in singletons.items()
        if sym.size >= 6 and (sym.value - vg_start) not in hints
    )
    for sz, off, name in reversed(unresolved):
        if off + sz > len(gd):
            continue
        dst = gd[off : off + sz]
        dmask = bytes(mask[off : off + sz])
        non_mask_bytes = [dst[k] for k in range(sz) if not dmask[k]]
        if len(set(non_mask_bytes)) < 2:
            continue
        if any(dmask):
            rom_off = _probe_pointer_table(rom, dst, dmask)
            if rom_off is not None:
                hints[off] = rom_off
                known_names.add(name)
            continue
        if sz >= 36:
            mid = min(sz - 36, sz // 3)
            if any(dst[mid + s : mid + s + 32] in idx32 for s in range(4)):
                continue
        elif rom.find(dst) >= 0:
            continue
        res = _probe_packed_table(rom, dst, learnt)
        if res is not None:
            cand_off, (ss, ds, count, bitmap) = res
            hints[off] = cand_off
            remaps[off] = (sz, cand_off, ss, ds, count, bitmap)
            known_names.add(name)
            if count >= 4:
                learnt.setdefault(ds, [])
                if (ss, bitmap) not in learnt[ds]:
                    learnt[ds].append((ss, bitmap))

    return hints, remaps, known_names
