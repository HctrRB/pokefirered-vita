#!/usr/bin/env python3
"""Package clean EN + ES build artifacts into EmeraldVita-WebPayload.zip.

Collects non-copyrighted Vita runtime binaries, stripped UI atlases, and
precompiled ROM-rebuilding recipes for English and Spanish Emerald builds into
`EmeraldVita-WebPayload.zip` and `web-manifest.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "builder"))

import pokefirered_vita_builder  # noqa: E402
from pokefirered_vita_builder import recipe as rcp  # noqa: E402
from pokefirered_vita_builder import ui_atlas  # noqa: E402
from pokefirered_vita_builder import webmanifest as wm  # noqa: E402

FIXED_ZIP_TIME = (2020, 1, 1, 0, 0, 0)
REQUIRED_GENERATED = (
    "voxel/buildings.bin",
    "voxel/relief.bin",
)
ROMS_META = {
    "en": {
        "name": "Pokemon - FireRed Version (USA, Europe) (Rev 1)",
        "code": "BPRE",
        "sha1": "dd5945db9b930750cb39d00c84da8571feebf417",
        "language": "en",
    },
    "es": {
        "name": "Pokemon - Edicion Rojo Fuego (Spain)",
        "code": "BPRS",
        "sha1": "ab8f6bfe0ccdaf41188cd015c8c74c314d02296a",
        "language": "es",
    },
}
COMMON_STATIC_SRCS = (
    ("payload/sce_sys/icon0.png", ROOT / "vita" / "sce_sys" / "icon0.png"),
    ("payload/sce_sys/pic0.png", ROOT / "vita" / "sce_sys" / "pic0.png"),
    ("payload/sce_sys/livearea/contents/bg.png", ROOT / "vita" / "sce_sys" / "livearea" / "contents" / "bg.png"),
    ("payload/sce_sys/livearea/contents/startup.png", ROOT / "vita" / "sce_sys" / "livearea" / "contents" / "startup.png"),
    ("payload/sce_sys/livearea/contents/template.xml", ROOT / "vita" / "sce_sys" / "livearea" / "contents" / "template.xml"),
    ("payload/voxel/trees.rgba5551", ROOT / "assets" / "voxel" / "trees.rgba5551"),
)
LICENSE_SRCS = (
    ("licenses/LICENSE", ROOT / "LICENSE"),
    ("licenses/NOTICE.md", ROOT / "NOTICE.md"),
)


def _git_version() -> str:
    try:
        out = subprocess.check_output(["git", "describe", "--tags", "--always"], cwd=ROOT, text=True).strip()
        if out:
            return out
    except Exception:
        pass
    return pokefirered_vita_builder.__version__


def _file_ref(path: str, data: bytes) -> dict:
    return {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def _read_required(path: Path) -> bytes:
    if not path.is_file():
        raise SystemExit(f"build_web_payload: missing required file {path}")
    return path.read_bytes()


def _load_variant_blobs(lang: str, build_dir: Path, prefix: str) -> tuple[dict[str, bytes], dict[str, dict], str]:
    recipe_path = build_dir / "fireredvita.recipe"
    recipe_bytes = _read_required(recipe_path)
    loaded = rcp.Recipe.from_bytes(recipe_bytes)
    want_sha1 = ROMS_META[lang]["sha1"]
    if loaded.rom_sha1 != want_sha1:
        raise SystemExit(f"build_web_payload: {recipe_path} rom_sha1={loaded.rom_sha1} != expected {want_sha1}")

    gen_ops = {e["path"]: e.get("ops", []) for e in loaded.generated}
    for req in REQUIRED_GENERATED:
        ops = gen_ops.get(req)
        if not ops or len(ops) != 1 or ops[0][0] != "V":
            raise SystemExit(
                f"build_web_payload: {recipe_path} missing precompiled 'V' program for {req}; run voxel_precompile.py first"
            )

    engine = build_dir / "staging" / "engine"
    abi_bytes = _read_required(engine / "engine" / "abi.bin")
    (abi_u32,) = struct.unpack("<I", abi_bytes)
    if abi_u32 != loaded.engine_abi:
        raise SystemExit(f"build_web_payload: {engine / 'engine/abi.bin'} ({abi_u32:#x}) != recipe ABI ({loaded.engine_abi:#x})")

    atlas_candidate = build_dir / "ui2" / "ui_atlas.bin"
    if not atlas_candidate.is_file():
        atlas_candidate = ROOT / "assets" / "ui2" / "ui_atlas.bin"
    clean_atlas = ui_atlas.strip_ui_atlas(_read_required(atlas_candidate))

    mapping = {
        "eboot": (f"{prefix}eboot.bin", _read_required(build_dir / "eboot.bin")),
        "paramSfo": (f"{prefix}sce_sys/param.sfo", _read_required(build_dir / "param.sfo")),
        "recipe": (f"{prefix}fireredvita.recipe", recipe_bytes),
        "uiAtlasClean": (f"{prefix}ui2/ui_atlas_clean.bin", clean_atlas),
        "assetIndex": (f"{prefix}assets/asset_index.bin", _read_required(engine / "assets" / "asset_index.bin")),
        "gamedataRel": (f"{prefix}gamedata/gamedata.rel", _read_required(engine / "gamedata" / "gamedata.rel")),
        "scriptsRel": (f"{prefix}scripts/scripts.rel", _read_required(engine / "scripts" / "scripts.rel")),
        "songsRel": (f"{prefix}sound/songs.rel", _read_required(engine / "sound" / "songs.rel")),
        "abi": (f"{prefix}engine/abi.bin", abi_bytes),
    }
    locale_path = build_dir / "ui2" / "locale.bin"
    if locale_path.is_file():
        mapping["uiLocale"] = (f"{prefix}ui2/locale.bin", locale_path.read_bytes())
    elif lang != "en":
        raise SystemExit(f"build_web_payload: {lang} build missing {locale_path}")
    if lang == "es":
        startup_es = ROOT / "vita" / "sce_sys" / "livearea" / "contents" / "startup_es.png"
        if startup_es.is_file():
            mapping["startupPng"] = (f"{prefix}sce_sys/livearea/contents/startup.png", startup_es.read_bytes())

    blobs = {arc_path: data for arc_path, data in mapping.values()}
    assets_obj = {key: _file_ref(arc_path, data) for key, (arc_path, data) in mapping.items()}
    return blobs, assets_obj, f"{loaded.engine_abi:08x}"


def _builder_python_blobs() -> dict[str, bytes]:
    pkg_dir = ROOT / "builder" / "pokefirered_vita_builder"
    if not pkg_dir.is_dir():
        raise SystemExit(f"build_web_payload: missing builder package {pkg_dir}")
    blobs: dict[str, bytes] = {}
    for p in sorted(pkg_dir.glob("*.py")):
        blobs[f"python/pokefirered_vita_builder/{p.name}"] = p.read_bytes()
    return blobs


def _write_deterministic_zip(out_zip: Path, blobs: dict[str, bytes]) -> None:
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for arc_path in sorted(blobs):
            zi = zipfile.ZipInfo(arc_path, date_time=FIXED_ZIP_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, blobs[arc_path])


def build_payload(
    en_build_dir: Path,
    es_build_dir: Path | None,
    out_dir: Path,
    version: str,
) -> tuple[Path, Path]:
    """Assemble EmeraldVita-WebPayload.zip and web-manifest.json in `out_dir`."""
    blobs: dict[str, bytes] = {}
    for arc_path, src in (*COMMON_STATIC_SRCS, *LICENSE_SRCS):
        blobs[arc_path] = _read_required(src)
    blobs.update(_builder_python_blobs())

    en_blobs, en_assets, en_abi = _load_variant_blobs("en", en_build_dir, "payload/")
    blobs.update(en_blobs)

    variants: list[dict] = []
    if es_build_dir is not None and es_build_dir.exists():
        es_blobs, es_assets, es_abi = _load_variant_blobs("es", es_build_dir, "payload/es/")
        blobs.update(es_blobs)
        variants.append(
            {
                "language": "es",
                "rom": dict(ROMS_META["es"]),
                "dataAbi": es_abi,
                "assets": es_assets,
            }
        )

    files_list = [_file_ref(path, blobs[path]) for path in sorted(blobs)]
    manifest = {
        "schemaVersion": wm.SCHEMA_VERSION,
        "kind": wm.KIND,
        "version": version,
        "builderVersion": pokefirered_vita_builder.__version__,
        "dataAbi": en_abi,
        "supportedRoms": [dict(ROMS_META["en"])],
        "entrypoint": dict(wm.ENTRYPOINT),
        "assets": en_assets,
        "files": files_list,
    }
    if variants:
        manifest["variants"] = variants

    wm.validate(manifest)
    manifest_bytes = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    blobs[wm.MANIFEST_NAME] = manifest_bytes

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / wm.PAYLOAD_NAME
    manifest_path = out_dir / wm.MANIFEST_NAME
    _write_deterministic_zip(zip_path, blobs)
    manifest_path.write_bytes(manifest_bytes)
    print(f"build_web_payload: wrote {zip_path} ({zip_path.stat().st_size >> 10} KiB, {len(blobs)} entries)")
    print(f"build_web_payload: wrote {manifest_path} (variants={[v['rom']['code'] for v in wm.rom_variants(manifest)]})")
    return zip_path, manifest_path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--en-build", type=Path, default=ROOT / "build-vita", help="EN Vita build directory")
    ap.add_argument("--es-build", type=Path, default=ROOT / "build-vita-es", help="ES Vita build directory (optional)")
    ap.add_argument("--no-es", action="store_true", help="Build EN-only payload even if build-vita-es exists")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "dist", help="Output directory for zip and manifest")
    ap.add_argument("--version", type=str, default=None, help="Release version string (defaults to git describe)")
    args = ap.parse_args(argv)

    es_dir = None if args.no_es else args.es_build
    version = args.version or _git_version()
    build_payload(args.en_build, es_dir, args.out_dir, version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
