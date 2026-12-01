#!/usr/bin/env python3
"""Audit Emerald Vita web payloads and build artifacts for accidental ROM bytes.

Verifies `EmeraldVita-WebPayload.zip`, `web-manifest.json`, `emeraldvita.recipe`
precompiled programs, `ui_atlas_clean.bin`, and binary payloads against
clean GBA ROMs using exact sliding-window matching.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "builder"))

from pokefirered_vita_builder import precompiled as pc  # noqa: E402
from pokefirered_vita_builder import recipe as rcp  # noqa: E402
from pokefirered_vita_builder import ui_atlas  # noqa: E402
from pokefirered_vita_builder import webmanifest as wm  # noqa: E402

DEFAULT_ALLOW_PATH = Path(__file__).resolve().with_name("release_audit_allow.toml")
SEED_BYTES = 16
SEED_STRIDE = 8
MIN_MATCH = 24
MIN_NONPAD_BYTES = 10
MAX_HITS_PER_SEED = 16
ROM_TOLERANCE = 256
FORBIDDEN_EXTENSIONS = frozenset({".gba", ".agb", ".pak", ".vpk", ".sav", ".pyc", ".pyo"})
WEB_PAYLOAD_DIRS = ("payload/", "python/", "licenses/")


def _is_trivial_pattern(data: bytes | memoryview) -> bool:
    """Return True if data contains at most two distinct byte values."""
    if len(data) <= 2:
        return True
    first = data[0]
    second: int | None = None
    for b in data:
        if b == first:
            continue
        if second is None:
            second = b
        elif b != second:
            return False
    return True


def _has_meaningful_bytes(data: bytes | memoryview, min_nonpad: int = MIN_NONPAD_BYTES) -> bool:
    """Return True if data has non-trivial byte diversity and isn't uniform/zero/height padding."""
    if _is_trivial_pattern(data) or len(set(data)) < 5:
        return False
    nonpad = 0
    for b in data:
        if b != 0 and b != 0xFF:
            nonpad += 1
            if nonpad >= min_nonpad:
                return True
    return False


class RomIndex:
    """Strided seed index over a GBA ROM for exact byte-run leak detection."""

    def __init__(self, rom_data: bytes, name: str = "rom") -> None:
        self.name = name
        self.rom = rom_data
        self.mv = memoryview(rom_data)
        self.seeds: dict[bytes, list[int]] = defaultdict(list)
        end = len(rom_data) - SEED_BYTES + 1
        for off in range(0, end, SEED_STRIDE):
            chunk = rom_data[off : off + SEED_BYTES]
            if _is_trivial_pattern(chunk):
                continue
            bucket = self.seeds[chunk]
            if len(bucket) < MAX_HITS_PER_SEED:
                bucket.append(off)

    def scan(
        self,
        blob: bytes,
        min_run: int = MIN_MATCH,
        ignore_ranges: tuple[tuple[int, int], ...] = (),
    ) -> list[tuple[int, int, int]]:
        """Return non-overlapping `(blob_start, blob_end, rom_off)` runs >= `min_run`."""
        n = len(blob)
        if n < min_run:
            return []
        bmv = memoryview(blob)
        rmv = self.mv
        rlen = len(rmv)
        seeds = self.seeds
        ignored = sorted(ignore_ranges)
        ign_idx = 0

        def in_ignored(pos: int) -> int | None:
            nonlocal ign_idx
            while ign_idx < len(ignored) and ignored[ign_idx][1] <= pos:
                ign_idx += 1
            if ign_idx < len(ignored):
                lo, hi = ignored[ign_idx]
                if lo <= pos < hi:
                    return hi
            return None

        matches: list[tuple[int, int, int]] = []
        pos = 0
        limit = n - SEED_BYTES + 1
        while pos < limit:
            skip_to = in_ignored(pos)
            if skip_to is not None:
                pos = skip_to
                continue
            offsets = seeds.get(blob[pos : pos + SEED_BYTES])
            if not offsets:
                pos += 1
                continue

            best_lo = pos
            best_hi = pos + SEED_BYTES
            best_rom = -1
            for roff in offsets:
                lo = pos
                r_lo = roff
                while lo > 0 and r_lo > 0 and bmv[lo - 1] == rmv[r_lo - 1]:
                    if in_ignored(lo - 1) is not None:
                        break
                    lo -= 1
                    r_lo -= 1
                hi = pos + SEED_BYTES
                r_hi = roff + SEED_BYTES
                while hi < n and r_hi < rlen and bmv[hi] == rmv[r_hi]:
                    if in_ignored(hi) is not None:
                        break
                    hi += 1
                    r_hi += 1
                if hi - lo > best_hi - best_lo or best_rom < 0:
                    best_lo, best_hi, best_rom = lo, hi, r_lo

            if best_hi - best_lo >= min_run and _has_meaningful_bytes(bmv[best_lo:best_hi]):
                if matches and best_lo < matches[-1][1]:
                    prev_lo, prev_hi, prev_rom = matches[-1]
                    if best_hi > prev_hi:
                        matches[-1] = (prev_lo, max(prev_hi, best_hi), prev_rom)
                else:
                    matches.append((best_lo, best_hi, best_rom))
                pos = max(pos + 1, best_hi)
            else:
                pos += 1
        return matches


def covered_bytes(runs: list[tuple[int, int, int]]) -> int:
    """Total matched bytes across non-overlapping `(lo, hi, rom_off)` intervals."""
    return sum(hi - lo for lo, hi, _ in runs)


@dataclass
class Finding:
    scope: str
    detail: str


def _scan_against_roms(
    label: str,
    blob: bytes,
    indexes: list[RomIndex],
    tolerance: int,
    findings: list[Finding],
    min_run: int = MIN_MATCH,
    ignore_ranges: tuple[tuple[int, int], ...] = (),
) -> dict[str, int]:
    totals: dict[str, int] = {}
    for idx in indexes:
        runs = idx.scan(blob, min_run=min_run, ignore_ranges=ignore_ranges)
        total = covered_bytes(runs)
        totals[idx.name] = total
        if total > tolerance:
            preview = ", ".join(f"{lo:#x}..{hi:#x} (rom {ro:#x})" for lo, hi, ro in runs[:4])
            findings.append(
                Finding(
                    label,
                    f"matched {total}B against {idx.name} (> {tolerance}B tolerance): {preview}",
                )
            )
    return totals


def _audit_recipe(
    path: str,
    raw: bytes,
    indexes: list[RomIndex],
    max_own_texels: int,
    tolerance: int,
    findings: list[Finding],
) -> dict[str, dict]:
    recipe = rcp.Recipe.from_bytes(raw)
    v_ranges: list[tuple[int, int]] = []
    voxel_summary: dict[str, dict] = {}
    for entry in recipe.generated:
        epath = entry["path"]
        ops = entry.get("ops", [])
        if len(ops) == 1 and ops[0][0] == "V":
            _, off, size = ops[0]
            v_ranges.append((off, off + size))
            prog = recipe.literals[off : off + size]
            info = pc.audit(prog)
            own_texels = info["own texels"]
            bad_glass = set(info["own glass values"]) - pc.OWN_GLASS
            if own_texels > max_own_texels:
                findings.append(
                    Finding(f"{path}:{epath}", f"precompiled program has {own_texels} own texels (max {max_own_texels})")
                )
            if bad_glass:
                findings.append(
                    Finding(f"{path}:{epath}", f"unexpected own glass values {sorted(bad_glass)}")
                )
            lit_blob = b"".join(info["literals"])
            totals = _scan_against_roms(f"{path}:{epath}[lit]", lit_blob, indexes, tolerance, findings)
            voxel_summary[epath] = {
                "program_bytes": size,
                "own_texels": own_texels,
                "own_glass_values": sorted(info["own glass values"]),
                "rom_match_bytes": totals,
            }
        else:
            findings.append(Finding(f"{path}:{epath}", f"expected precompiled 'V' program op, found {ops!r}"))

    # Audit recipe literals outside precompiled V programs (those were scanned structurally above).
    totals = _scan_against_roms(
        f"{path}:literals",
        recipe.literals,
        indexes,
        tolerance,
        findings,
        ignore_ranges=tuple(v_ranges),
    )
    voxel_summary["_recipe_literals"] = {"bytes": len(recipe.literals), "rom_match_bytes": totals}
    return voxel_summary


def _audit_clean_atlas(path: str, raw: bytes, findings: list[Finding]) -> None:
    try:
        tw, _th, pixels_at, rects = ui_atlas._parse_header(raw)
    except Exception as exc:
        findings.append(Finding(path, f"invalid UI atlas header: {exc}"))
        return
    stride = tw * 2
    for idx, (x, y, w, h) in enumerate(rects):
        if w == 0 or h == 0:
            continue
        name = ui_atlas.SPRITE_NAMES[idx] if idx < len(ui_atlas.SPRITE_NAMES) else f"#{idx}"
        if name in ui_atlas.CLEAN_PORT_SPRITES:
            continue
        for row in range(h):
            start = pixels_at + (y + row) * stride + x * 2
            if any(raw[start : start + w * 2]):
                findings.append(Finding(path, f"unstripped GBA UI sprite {name!r} ({w}x{h})"))
                break


def audit_web_payload(
    zip_path: Path,
    indexes: list[RomIndex],
    allow: dict,
    max_own_texels: int,
    tolerance: int,
) -> tuple[list[Finding], dict]:
    """Audit EmeraldVita-WebPayload.zip against manifest rules and ROM indexes."""
    findings: list[Finding] = []
    report: dict = {"zip": str(zip_path), "files": {}, "recipes": {}}
    binary_allow = set(allow.get("allow", {}).get("binary_paths", ()))

    with zipfile.ZipFile(zip_path, "r") as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        names = [i.filename for i in infos]
        if len(names) != len(set(names)):
            findings.append(Finding("zip", "duplicate archive member names"))
        by_name = {i.filename: i for i in infos}

        if wm.MANIFEST_NAME not in by_name:
            findings.append(Finding("zip", f"missing {wm.MANIFEST_NAME}"))
            return findings, report

        manifest = json.loads(zf.read(wm.MANIFEST_NAME).decode("utf-8"))
        try:
            wm.validate(manifest)
        except wm.ManifestError as exc:
            findings.append(Finding("manifest", str(exc)))
            return findings, report

        for name in names:
            if not wm.safe_path(name):
                findings.append(Finding(name, "unsafe archive path"))
                continue
            low = name.lower()
            if any(low.endswith(ext) for ext in FORBIDDEN_EXTENSIONS):
                findings.append(Finding(name, "forbidden file extension"))
            if name != wm.MANIFEST_NAME and not name.startswith(WEB_PAYLOAD_DIRS):
                findings.append(Finding(name, f"outside allowed directories {WEB_PAYLOAD_DIRS}"))

        for req in ("licenses/LICENSE", "licenses/NOTICE.md"):
            if req not in by_name or by_name[req].file_size == 0:
                findings.append(Finding(req, "missing or empty license file"))

        listed = {entry["path"]: entry for entry in manifest["files"]}
        actual = {n for n in names if n != wm.MANIFEST_NAME}
        if set(listed) != actual:
            missing = sorted(set(listed) - actual)
            extra = sorted(actual - set(listed))
            if missing:
                findings.append(Finding("manifest.files", f"missing from zip: {missing[:5]}"))
            if extra:
                findings.append(Finding("manifest.files", f"unlisted zip members: {extra[:5]}"))

        for name in sorted(actual):
            raw = zf.read(name)
            digest = hashlib.sha256(raw).hexdigest()
            meta = listed.get(name)
            if meta is not None and (meta["sha256"] != digest or meta["size"] != len(raw)):
                findings.append(Finding(name, "sha256/size mismatch against web-manifest.json"))

            if not name.startswith("payload/"):
                continue
            if name.endswith(".recipe"):
                report["recipes"][name] = _audit_recipe(name, raw, indexes, max_own_texels, tolerance, findings)
                continue
            if name.endswith("ui_atlas_clean.bin"):
                _audit_clean_atlas(name, raw, findings)
            if name in binary_allow:
                continue
            totals = _scan_against_roms(name, raw, indexes, tolerance, findings)
            report["files"][name] = {"size": len(raw), "rom_match_bytes": totals}

    return findings, report


def _load_allow(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("rb") as fh:
        return tomllib.load(fh)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", type=Path, required=True, help="EmeraldVita-WebPayload.zip to audit")
    ap.add_argument("--web-payload", action="store_true", help="Run full web payload + manifest + recipe + ROM audit")
    ap.add_argument("--rom", type=Path, action="append", default=[], help="Clean GBA ROM path (repeatable)")
    ap.add_argument("--allow", type=Path, default=DEFAULT_ALLOW_PATH, help="Allowlist TOML path")
    ap.add_argument("--max-own-texels", type=int, default=0, help="Allowed non-ROM texels in precompiled programs")
    ap.add_argument("--tolerance", type=int, default=ROM_TOLERANCE, help="Coincidental short-match tolerance in bytes")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero on any finding")
    ap.add_argument("--report", type=Path, default=None, help="Optional JSON report path")
    args = ap.parse_args(argv)

    allow = _load_allow(args.allow)
    indexes = [RomIndex(p.read_bytes(), p.name) for p in args.rom]
    findings, report = audit_web_payload(
        args.zip,
        indexes,
        allow,
        max_own_texels=args.max_own_texels,
        tolerance=args.tolerance,
    )

    if args.report is not None:
        args.report.write_text(json.dumps({"findings": [f.__dict__ for f in findings], "report": report}, indent=2), encoding="utf-8")

    for name, info in sorted(report.get("recipes", {}).items()):
        print(f"audit recipe {name}: {len(info) - 1} programs, literals={info.get('_recipe_literals')}")
    for name, info in sorted(report.get("files", {}).items()):
        nonzero = {k: v for k, v in info["rom_match_bytes"].items() if v}
        if nonzero:
            print(f"audit file   {name} ({info['size']} B): rom_match={nonzero}")

    if findings:
        for f in findings:
            print(f"FINDING [{f.scope}]: {f.detail}", file=sys.stderr)
        print(f"release_audit: {len(findings)} finding(s)", file=sys.stderr)
        return 1 if args.strict else 0

    print(f"release_audit: PASS ({args.zip}, {len(indexes)} ROM(s), 0 findings)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
