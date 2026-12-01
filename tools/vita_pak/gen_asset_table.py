#!/usr/bin/env python3
"""Build VAID v1 (assets/asset_index.bin) and stage INCBIN asset files.

Matches INCBIN declarations in <root>/src/** against surviving symbols inside
.vita_gamedata in the linked ELF (using STT_FILE tracking to disambiguate
file-local static arrays of identical names such as sPokeball_Gfx).
"""

from __future__ import annotations

import argparse
import re
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from elf32 import Elf32, ElfSymbol, STB_LOCAL, STT_FILE, STT_OBJECT, STT_NOTYPE

VAID_MAGIC = b"VAID"
VAID_VERSION = 1
HEADER_FMT = "<4sIIIII"
RECORD_FMT = "<IIIHHI"
PART_FMT = "<II"

EXCLUDED_C_FILES = {
    "berry_fix_program.c",
    "ereader_screen.c",
}

DIRECT_INCBIN_RE = re.compile(
    r"((?:static\s+)?const\s+[^;=]+?\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[[^\]]*\]\s*)*=\s*"
    r"INCBIN_U(?:8|16|32)\s*\((.*?)\)\s*;)",
    re.S,
)
BRACE_INCBIN_RE = re.compile(
    r"((?:static\s+)?const\s+[^;=]+?\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[[^\]]*\]\s*)*=\s*"
    r"\{(.*?)\}\s*;)",
    re.S,
)
PATH_RE = re.compile(r'"([^"]+)"')
INCBIN_CALL_RE = re.compile(r"INCBIN_U(?:8|16|32)\s*\([^)]*\)", re.S)


def strip_c_comments(text: str) -> str:
    """Strip C/C++ comments without altering string literals or line count semantics."""
    out: list[str] = []
    i = 0
    n = len(text)
    in_str = False
    in_char = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if in_str:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
        elif in_char:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_char = False
            i += 1
        elif ch == "/" and nxt == "/":
            i += 2
            while i < n and text[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    out.append("\n")
                i += 1
            i += 2
        else:
            if ch == '"':
                in_str = True
            elif ch == "'":
                in_char = True
            out.append(ch)
            i += 1
    return "".join(out)


def _eval_pp_expr(expr: str, defines: dict[str, int]) -> bool | None:
    """Evaluate simple FireRed version/revision preprocessor conditions; None if unknown."""
    s = expr.strip()
    if not s:
        return None

    def repl_defined(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in defines:
            return "1" if defines[name] else "0"
        return "__UNKNOWN__"

    s = re.sub(r"defined\s*\(\s*([A-Za-z_][A-Za-z_0-9]*)\s*\)", repl_defined, s)
    s = re.sub(r"defined\s+([A-Za-z_][A-Za-z_0-9]*)", repl_defined, s)
    if "__UNKNOWN__" in s:
        return None

    def repl_ident(m: re.Match[str]) -> str:
        name = m.group(0)
        if name in defines:
            return str(defines[name])
        return "__UNKNOWN__"

    s = re.sub(r"\b[A-Za-z_][A-Za-z_0-9]*\b", repl_ident, s)
    if "__UNKNOWN__" in s:
        return None

    py_expr = s.replace("&&", " and ").replace("||", " or ")
    py_expr = re.sub(r"!(?!=)", " not ", py_expr)
    if not re.fullmatch(r"[0-9a-fA-FxX\s()<>!=&|+\-*/andornot]+", py_expr):
        return None
    try:
        return bool(eval(py_expr, {"__builtins__": {}}, {}))
    except Exception:
        return None


def strip_inactive_ifdefs(text: str, defines: dict[str, int]) -> str:
    """Drop code inside inactive FIRERED/LEAFGREEN/REVISION branches before INCBIN regex scan."""
    # Each stack frame: [parent_active, known, branch_active, any_taken]
    stack: list[list[bool]] = []
    out: list[str] = []
    for line in text.splitlines(keepends=True):
        m = re.match(r"^\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)$", line)
        if m:
            kind, rest = m.group(1), m.group(2).strip()
            parent_active = all(f[2] for f in stack) if stack else True
            if kind == "ifdef":
                val = bool(defines[rest.split()[0]]) if rest and rest.split()[0] in defines else None
                known = val is not None
                active = parent_active and (val if known else True)
                stack.append([parent_active, known, active, bool(val) if known else False])
            elif kind == "ifndef":
                val = (not bool(defines[rest.split()[0]])) if rest and rest.split()[0] in defines else None
                known = val is not None
                active = parent_active and (val if known else True)
                stack.append([parent_active, known, active, bool(val) if known else False])
            elif kind == "if":
                val = _eval_pp_expr(rest, defines)
                known = val is not None
                active = parent_active and (val if known else True)
                stack.append([parent_active, known, active, bool(val) if known else False])
            elif kind == "elif" and stack:
                frame = stack[-1]
                val = _eval_pp_expr(rest, defines)
                if frame[1] and val is not None:
                    take = (not frame[3]) and val
                    frame[2] = frame[0] and take
                    frame[3] = frame[3] or val
                elif frame[1] and frame[3]:
                    frame[2] = False
                else:
                    frame[1] = False
                    frame[2] = frame[0]
            elif kind == "else" and stack:
                frame = stack[-1]
                if frame[1]:
                    frame[2] = frame[0] and (not frame[3])
                    frame[3] = True
                else:
                    frame[2] = frame[0]
            elif kind == "endif" and stack:
                stack.pop()
            out.append("\n")
            continue

        if all(f[2] for f in stack):
            out.append(line)
        else:
            out.append("\n")
    return "".join(out)


def parse_incbins(src_root: Path) -> list[tuple[Path, str, list[str], bool]]:
    result: list[tuple[Path, str, list[str], bool]] = []
    files = sorted(list(src_root.rglob("*.c")) + list(src_root.rglob("*.h")))
    pp_defines = {
        "FIRERED": 1,
        "LEAFGREEN": 0,
        "REVISION": 1,
        "ENGLISH": 1,
        "MODERN": 1,
        "PORTABLE": 1,
        "PORT_BRIDGE": 1,
        "PLATFORM_VITA": 1,
        "PORT_EXTERNAL_ASSETS": 1,
        "UBFIX": 1,
        "BUGFIX": 0,
    }

    for path in files:
        if path.name in EXCLUDED_C_FILES:
            continue
        text = strip_c_comments(path.read_text(encoding="utf-8", errors="ignore"))
        text = strip_inactive_ifdefs(text, pp_defines)
        seen: set[str] = set()
        rel = path.relative_to(src_root.parent)

        for m in DIRECT_INCBIN_RE.finditer(text):
            decl, sym, body = m.group(1), m.group(2), m.group(3)
            paths = PATH_RE.findall(body)
            if not paths:
                continue
            is_static = "static" in decl.split("=")[0].split()
            result.append((rel, sym, paths, is_static))
            seen.add(sym)

        for m in BRACE_INCBIN_RE.finditer(text):
            decl, sym, init = m.group(1), m.group(2), m.group(3)
            if sym in seen or "INCBIN_" not in init:
                continue
            paths = PATH_RE.findall(init)
            if not paths:
                continue
            # Nested structs (like trainer_hill.h's sFloors_*) belong to their own handlers,
            # except gSpindaSpotGraphics which packs 4 spot bitmaps read sequentially.
            has_nested_text = bool(PATH_RE.search(INCBIN_CALL_RE.sub("", init)))
            has_nested_braces = "{" in init
            if (has_nested_text or has_nested_braces) and sym != "gSpindaSpotGraphics":
                continue
            is_static = "static" in decl.split("=")[0].split()
            result.append((rel, sym, paths, is_static))
            seen.add(sym)

    return result


def collect_gamedata_symbols(
    elf: Elf32,
) -> tuple[
    int,
    int,
    int,
    dict[tuple[str | None, str], ElfSymbol],
    dict[str, list[ElfSymbol]],
]:
    if ".vita_gamedata" not in elf.by_name:
        raise SystemExit("gen_asset_table: .vita_gamedata section missing from ELF")
    sec = elf.by_name[".vita_gamedata"]
    start = sec.addr
    end = sec.addr + sec.size

    global_syms = elf.global_defined_symbols()
    seg1_ref = global_syms.get("__vita_seg1_ref")
    if seg1_ref is None:
        raise SystemExit("gen_asset_table: __vita_seg1_ref missing from ELF")

    by_file_and_name: dict[tuple[str | None, str], ElfSymbol] = {}
    by_name: dict[str, list[ElfSymbol]] = {}

    for sym in elf.symbols:
        if sym.name in ("__start_vita_gamedata", "__stop_vita_gamedata"):
            continue
        if sym.sym_type not in (STT_OBJECT, STT_NOTYPE) or not sym.name:
            continue
        if not (start <= sym.value < end):
            continue
        key = (sym.file_name if sym.bind == STB_LOCAL else None, sym.name)
        by_file_and_name[key] = sym
        by_name.setdefault(sym.name, []).append(sym)

    return start, end, seg1_ref, by_file_and_name, by_name


def resolve_asset_file(root: Path, rel_path: str, fallback_root: Path | None) -> Path:
    cand = root / rel_path
    if cand.is_file():
        return cand
    if fallback_root is not None:
        fb = fallback_root / rel_path
        if fb.is_file():
            return fb
    raise SystemExit(f"gen_asset_table: missing referenced asset file '{rel_path}' under {root}")


def build_asset_table(
    root: Path,
    elf_path: Path,
    out_engine_dir: Path,
    out_game_dir: Path,
    fallback_root: Path | None = None,
) -> None:
    elf = Elf32(elf_path)
    _, _, seg1_ref, by_file_and_name, by_name = collect_gamedata_symbols(elf)
    incbins = parse_incbins(root / "src")

    c_claimed: set[tuple[str | None, str]] = set()
    for src_rel, sym, _, is_static in incbins:
        if src_rel.suffix == ".c":
            c_claimed.add((src_rel.name if is_static else None, sym))

    records_raw: list[tuple[int, int, list[tuple[str, int]], int, str]] = []
    seen_addrs: dict[int, str] = {}

    for src_rel, sym, rel_paths, is_static in incbins:
        matched: list[ElfSymbol] = []
        if src_rel.suffix == ".c":
            if is_static:
                s = by_file_and_name.get((src_rel.name, sym))
                if s is not None:
                    matched.append(s)
            else:
                s = by_file_and_name.get((None, sym))
                if s is not None:
                    matched.append(s)
        else:
            for s in by_name.get(sym, []):
                key = (s.file_name if s.bind == STB_LOCAL else None, s.name)
                if key not in c_claimed:
                    matched.append(s)

        if not matched:
            continue

        # Skip inactive .latfont declarations on builds where stubSize > 4
        for s in matched:
            if s.size > 4 and any(p.endswith(".latfont") for p in rel_paths):
                continue

            parts: list[tuple[str, int]] = []
            total_raw = 0
            for rel_p in rel_paths:
                src_file = resolve_asset_file(root, rel_p, fallback_root)
                norm = rel_p.replace("\\", "/")
                dst_file = out_game_dir / norm
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                src_stat = src_file.stat()
                if (
                    not dst_file.exists()
                    or dst_file.stat().st_size != src_stat.st_size
                    or dst_file.stat().st_mtime_ns != src_stat.st_mtime_ns
                ):
                    shutil.copy2(src_file, dst_file)
                fsize = src_stat.st_size
                parts.append((norm, fsize))
                total_raw += fsize

            rel_seg1 = s.value - seg1_ref
            if rel_seg1 < 0:
                raise SystemExit(
                    f"gen_asset_table: {src_rel}:{sym} ({s.value:#x}) precedes __vita_seg1_ref ({seg1_ref:#x})"
                )
            if rel_seg1 in seen_addrs:
                raise SystemExit(
                    f"gen_asset_table: duplicate stub address {rel_seg1:#x} for "
                    f"{seen_addrs[rel_seg1]} and {src_rel}:{sym}"
                )
            seen_addrs[rel_seg1] = f"{src_rel}:{sym}"
            records_raw.append((rel_seg1, s.size, parts, total_raw, f"{src_rel}:{sym}"))

    records_raw.sort(key=lambda r: r[0])

    # Verify stub intervals do not overlap cleanly
    for idx in range(1, len(records_raw)):
        prev_rel, prev_sz, _, _, prev_lbl = records_raw[idx - 1]
        cur_rel, _, _, _, cur_lbl = records_raw[idx]
        prev_end = prev_rel + (prev_sz if prev_sz > 0 else 1)
        if cur_rel < prev_end:
            raise SystemExit(
                f"gen_asset_table: overlapping stub interval {prev_lbl} [{prev_rel:#x},{prev_end:#x}) "
                f"and {cur_lbl} [{cur_rel:#x})"
            )

    strings_buf = bytearray()
    string_offsets: dict[str, int] = {}
    parts_blob = bytearray()
    records_blob = bytearray()
    part_cursor = 0

    for rel_seg1, stub_size, parts, total_raw, _ in records_raw:
        records_blob.extend(
            struct.pack(RECORD_FMT, rel_seg1, stub_size, part_cursor, len(parts), 0, total_raw)
        )
        for path_str, part_size in parts:
            off = string_offsets.get(path_str)
            if off is None:
                off = len(strings_buf)
                string_offsets[path_str] = off
                strings_buf.extend(path_str.encode("utf-8") + b"\x00")
            parts_blob.extend(struct.pack(PART_FMT, off, part_size))
        part_cursor += len(parts)

    assets_dir = out_engine_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    header = struct.pack(
        HEADER_FMT,
        VAID_MAGIC,
        VAID_VERSION,
        seg1_ref,
        len(records_raw),
        part_cursor,
        len(strings_buf),
    )
    index_path = assets_dir / "asset_index.bin"
    index_path.write_bytes(header + records_blob + parts_blob + strings_buf)

    map_lines = ["# stubRelSeg1 stubSize totalRawSize parts source\n"]
    for rel_seg1, stub_size, parts, total_raw, lbl in records_raw:
        joined = ";".join(f"{p}:{sz}" for p, sz in parts)
        map_lines.append(f"{rel_seg1:08x} {stub_size:08x} {total_raw:08x} {joined} # {lbl}\n")
    (assets_dir / "asset_map.txt").write_text("".join(map_lines), encoding="utf-8", newline="\n")

    print(
        f"gen_asset_table: {len(records_raw)} records, {part_cursor} parts, "
        f"{len(strings_buf)} string bytes -> {index_path}"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--out-engine-dir", type=Path, required=True)
    parser.add_argument("--out-game-dir", type=Path, required=True)
    parser.add_argument("--fallback-root", type=Path, default=None)
    args = parser.parse_args(argv)
    build_asset_table(
        args.root.resolve(),
        args.elf.resolve(),
        args.out_engine_dir.resolve(),
        args.out_game_dir.resolve(),
        args.fallback_root.resolve() if args.fallback_root else None,
    )


if __name__ == "__main__":
    main()
