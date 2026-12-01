"""ROM -> installable PS Vita `pokefirered.vpk` (and `fireredvita.pak`) builder."""

from __future__ import annotations

import os
import struct
import tempfile
import time
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import followers, pak, ui_atlas
from .errors import BuilderError
from .precompiled import Sources
from .recipe import Recipe, RecipeError, build_entry, recipe_rom_sha1
from .rom import Rom, load_rom

RECIPE_NAME = "fireredvita.recipe"
DEFAULT_LANGUAGE = "en"
FIXED_TIME = (2020, 1, 1, 0, 0, 0)

# Files required inside every selected variant (never shared across languages).
VARIANT_REQUIRED = (
    "eboot.bin",
    RECIPE_NAME,
    "engine/abi.bin",
    "assets/asset_index.bin",
    "gamedata/gamedata.rel",
    "scripts/scripts.rel",
    "sound/songs.rel",
    "ui2/ui_atlas_clean.bin",
)

# Optional static VPK files packaged when present in the variant or shared payload root.
SHARED_STATIC_FILES = (
    "sce_sys/param.sfo",
    "sce_sys/icon0.png",
    "sce_sys/pic0.png",
    "sce_sys/livearea/contents/bg.png",
    "sce_sys/livearea/contents/startup.png",
    "sce_sys/livearea/contents/template.xml",
    "voxel/trees.rgba5551",
    "ui2/locale.bin",
)

VARIANT_TO_VPK = (
    "eboot.bin",
    "engine/abi.bin",
    "assets/asset_index.bin",
    "gamedata/gamedata.rel",
    "scripts/scripts.rel",
    "sound/songs.rel",
)

LANGUAGE_NAMES_EN = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "it": "Italian",
    "de": "German",
    "ja": "Japanese",
    "pt": "Brazilian Portuguese",
}


def language_code(language: str) -> str:
    return language.strip().lower().replace("-", "_").split("_")[0]


@dataclass
class Payload:
    """Variant payload folder (default `payload/` or localized subfolder `payload/es/`)."""

    root: Path
    shared: Path | None = None

    @property
    def recipe(self) -> Path:
        return self.root / RECIPE_NAME

    @property
    def language(self) -> str | None:
        return None if self.shared is None else self.root.name

    @property
    def game_language(self) -> str:
        return language_code(self.language or DEFAULT_LANGUAGE)

    def resolve_shared(self, rel: str) -> Path | None:
        cand = self.root / rel
        if cand.is_file():
            return cand
        if self.shared is not None:
            fallback = self.shared / rel
            if fallback.is_file():
                return fallback
        return None

    def variants(self) -> list["Payload"]:
        base = self.shared or self.root
        if not base.is_dir():
            return [Payload(base)]
        subs = sorted(p for p in base.iterdir() if p.is_dir() and (p / RECIPE_NAME).is_file())
        return [Payload(base)] + [Payload(p, base) for p in subs]

    def matching(self, sha1: str) -> list["Payload"]:
        out: list[Payload] = []
        for variant in self.variants():
            try:
                if variant.recipe.is_file() and recipe_rom_sha1(variant.recipe) == sha1:
                    out.append(variant)
            except (OSError, ValueError, KeyError, RecipeError):
                continue
        return out

    def languages(self, sha1: str) -> list[str]:
        return [v.game_language for v in self.matching(sha1)]

    def for_rom(self, sha1: str, language: str | None = None) -> "Payload":
        matches = self.matching(sha1)
        if language:
            want = language_code(language)
            matches = [v for v in matches if v.game_language == want]
        return matches[0] if matches else self

    def check(self, require_assets: bool = True) -> None:
        required = VARIANT_REQUIRED if require_assets else (RECIPE_NAME,)
        missing = [self.root / rel for rel in required if not (self.root / rel).is_file()]
        if not missing:
            return
        label = ", ".join(p.relative_to(self.root).as_posix() for p in missing)
        if self.language is None:
            raise BuilderError(
                f"This release payload is incomplete ({label} missing).",
                "Download the full release payload ZIP again.",
                code="payload_incomplete",
            )
        raise BuilderError(
            f"This release payload is incomplete for '{self.language}' ({label} missing).",
            "Download the full release payload ZIP again.",
            code="payload_incomplete",
        )


def select_payload(
    payload: Payload,
    rom_sha1: str,
    require_assets: bool = True,
    language: str | None = None,
) -> Payload:
    if language and payload.matching(rom_sha1) and language_code(language) not in payload.languages(rom_sha1):
        want = LANGUAGE_NAMES_EN.get(language_code(language), repr(language))
        avail = " and ".join(LANGUAGE_NAMES_EN.get(c, c) for c in payload.languages(rom_sha1))
        raise BuilderError(
            f"This release has no {want} build made from this ROM.",
            f"Available language(s) for this ROM: {avail}.",
            code="rom_mismatch",
        )
    variant = payload.for_rom(rom_sha1, language)
    try:
        matches = variant.recipe.is_file() and recipe_rom_sha1(variant.recipe) == rom_sha1
    except (OSError, ValueError, KeyError, RecipeError):
        matches = False
    if require_assets and matches:
        variant.check(require_assets=True)
    return variant


class Progress:
    """Scaled sub-task progress reporter forwarding `(fraction, message)`."""

    def __init__(self, callback: Callable[[float, str], None] | None = None) -> None:
        self.callback = callback

    def __call__(self, fraction: float, message: str = "") -> None:
        if self.callback is not None:
            self.callback(max(0.0, min(1.0, fraction)), message)


def input_sources(recipe: Recipe, rom: bytes) -> Sources:
    """Return precompiled `Sources` reading voxel inputs directly from `rom`."""
    by_path = {entry["path"]: entry for entry in recipe.inputs}

    def read(path: str) -> bytes | None:
        entry = by_path.get(path)
        return None if entry is None else build_entry(entry, rom, recipe.literals, recipe.bitmaps)

    return Sources(read)


def build_generated(
    recipe: Recipe,
    rom: bytes,
    report: Progress | None = None,
    timings: list[tuple[str, float]] | None = None,
) -> dict[str, bytes]:
    """Run all precompiled bytecode programs (`voxel/buildings.bin`, `voxel/relief.bin`, etc.)."""
    entries = list(recipe.generated)
    if not entries:
        return {}
    sources = input_sources(recipe, rom)
    out: dict[str, bytes] = {}
    for i, entry in enumerate(entries):
        rel = entry["path"]
        if not entry.get("ops"):
            raise BuilderError(
                f"Generated file {rel} has no precompiled bytecode program in this recipe.",
                code="generator_missing",
            )
        if report:
            report(0.50 + 0.32 * i / len(entries), f"Generating scenery: {rel} ({i + 1}/{len(entries)})")
        t0 = time.perf_counter()
        try:
            out[rel] = build_entry(entry, rom, recipe.literals, recipe.bitmaps, sources)
        except RecipeError as exc:
            raise BuilderError("A generated asset could not be rebuilt from the ROM.", str(exc), code="generator_output_mismatch") from exc
        if timings is not None:
            timings.append((rel, time.perf_counter() - t0))
    return out


def _write_vpk(out_vpk: Path, entries: dict[str, bytes], compresslevel: int = 1) -> None:
    """Write deterministic PS Vita VPK archive atomically."""
    out_vpk.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_vpk.with_name(out_vpk.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=compresslevel) as zf:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, entries[name])
    tmp.replace(out_vpk)


def build_vpk(
    rom_path: Path,
    payload: Payload,
    out_vpk: Path,
    progress: Callable[[float, str], None] | None = None,
    rom: Rom | None = None,
    follower_fetcher: followers.Fetcher | bool | None = True,
    language: str | None = None,
    compresslevel: int = 1,
) -> dict:
    """Build an installable `pokefirered.vpk` from a clean GBA ROM and release payload."""
    report = Progress(progress)
    timings: list[tuple[str, float]] = []
    payload.check(require_assets=False)

    report(0.0, "Checking the ROM")
    if rom is None:
        rom = load_rom(rom_path)
    variant = select_payload(payload, rom.sha1, require_assets=True, language=language)

    try:
        recipe = Recipe.load(variant.recipe)
    except (OSError, RecipeError) as exc:
        raise BuilderError("The release recipe could not be read.", str(exc), code="recipe_unreadable") from exc
    if recipe.rom_sha1 != rom.sha1:
        raise BuilderError(
            f"This release has no build for {rom.title} ({rom.code}).",
            "Verify that your ROM matches one of the supported languages.",
            code="rom_mismatch",
        )

    pak_files: dict[str, bytes] = {}
    t0 = time.perf_counter()
    total = len(recipe.entries)
    for i, entry in enumerate(recipe.entries):
        try:
            pak_files[entry["path"]] = build_entry(entry, rom.data, recipe.literals, recipe.bitmaps)
        except RecipeError as exc:
            raise BuilderError("A game data file could not be rebuilt from the ROM.", str(exc), code="data_rebuild_failed") from exc
        if i % 200 == 0 or i + 1 == total:
            report(0.05 + 0.40 * (i + 1) / max(total, 1), "Extracting game data")
    timings.append(("extract", time.perf_counter() - t0))

    items = [(p, len(d), zlib.crc32(d) & 0xFFFFFFFF) for p, d in pak_files.items()]
    abi = pak.engine_abi(items)
    if abi != recipe.engine_abi:
        raise BuilderError(
            f"The extracted data does not match this release (ABI {abi:08x}, expected {recipe.engine_abi:08x}).",
            code="abi_mismatch",
        )
    abi_blob = (variant.root / "engine/abi.bin").read_bytes()
    if len(abi_blob) != 4 or struct.unpack("<I", abi_blob)[0] != abi:
        raise BuilderError("The payload's engine/abi.bin does not match the recipe ABI.", code="abi_mismatch")

    report(0.46, "Packing game data archive")
    fd, tmp_pak_name = tempfile.mkstemp(prefix="fireredvita-", suffix=".pak")
    os.close(fd)
    tmp_pak = Path(tmp_pak_name)
    try:
        pak_info = pak.write_pak(tmp_pak, sorted(pak_files.items()), abi, bytes.fromhex(rom.sha1))
        with pak.PakReader(tmp_pak) as reader:
            reader.verify()
        fireredvita_pak = tmp_pak.read_bytes()
    finally:
        tmp_pak.unlink(missing_ok=True)

    generated = build_generated(recipe, rom.data, report, timings)

    report(0.84, "Rebuilding native UI sprites")
    clean_atlas = (variant.root / "ui2/ui_atlas_clean.bin").read_bytes()
    rebuilt_atlas = ui_atlas.rebuild_ui_atlas(clean_atlas, pak_files.__getitem__, recipe.ui_atlas_crc)

    vpk_entries: dict[str, bytes] = {"fireredvita.pak": fireredvita_pak, "ui2/ui_atlas.bin": rebuilt_atlas}
    for rel, data in generated.items():
        vpk_entries[rel] = data
    for rel in VARIANT_TO_VPK:
        vpk_entries[rel] = (variant.root / rel).read_bytes()
    for rel in SHARED_STATIC_FILES:
        src = variant.resolve_shared(rel)
        if src is not None:
            vpk_entries[rel] = src.read_bytes()

    follower_info = None
    if follower_fetcher is True:
        follower_fetcher = followers.Fetcher(followers.load_sources())
    if follower_fetcher:
        report(0.86, "Fetching the follower sprites")
        t_fol = time.perf_counter()
        lang = followers.ROM_LANGUAGES.get(rom.code[3:4], "en")
        pkf_bytes, follower_info = followers.build_followers_pak(
            follower_fetcher,
            lambda f: report(0.86 + 0.06 * f, "Fetching the follower sprites"),
            languages=(lang,),
        )
        timings.append(("followers", time.perf_counter() - t_fol))
        if pkf_bytes is not None:
            vpk_entries["followers/followers.pak"] = pkf_bytes

    report(0.93, "Writing PS Vita VPK package")
    t_vpk = time.perf_counter()
    _write_vpk(out_vpk, vpk_entries, compresslevel=compresslevel)
    timings.append(("vpk", time.perf_counter() - t_vpk))

    report(1.0, "Done")
    return {
        "entries": pak_info["entries"],
        "pakBytes": pak_info["file_bytes"],
        "vpkBytes": out_vpk.stat().st_size,
        "vpkFiles": len(vpk_entries),
        "abi": abi,
        "release": recipe.release,
        "rom": rom.code,
        "language": variant.game_language,
        "timings": [(name, round(sec, 2)) for name, sec in timings],
        "followers": follower_info,
        "variant": variant,
    }
