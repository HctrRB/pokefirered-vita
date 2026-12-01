"""web-manifest.json contract between a WebPayload release and the browser builder.

Adapted from Emerald 3DS webmanifest.py (CC BY-NC-SA 4.0) for PS Vita VPK
generation. Every payload file and variant asset is validated strictly before
the web worker runs.
"""

from __future__ import annotations

import re

SCHEMA_VERSION = 1
KIND = "fireredvita-web-payload"
MANIFEST_NAME = "web-manifest.json"
PAYLOAD_NAME = "FireRedVita-WebPayload.zip"
ENTRYPOINT = {
    "pythonPath": "python",
    "module": "pokefirered_vita_builder.web",
    "function": "run_web_build",
    "apiVersion": 2,
}
API_VERSIONS = (1, 2)
LANGUAGE_API = 2
CARTRIDGE_LANGUAGES = {"E": "en", "S": "es", "F": "fr", "I": "it", "D": "de", "J": "ja"}
INSTALL_FILE = "pokefirered.vpk"
FORBIDDEN_SUFFIXES = (".gba", ".agb", ".pak", ".vpk", ".sav", ".pyc", ".pyo")

_HEX = {
    "sha1": re.compile(r"^[0-9a-f]{40}$"),
    "sha256": re.compile(r"^[0-9a-f]{64}$"),
    "abi": re.compile(r"^[0-9a-f]{8}$"),
}


class ManifestError(ValueError):
    pass


def safe_path(path: str) -> bool:
    return bool(
        path and not path.startswith("/") and "\\" not in path and ":" not in path and ".." not in path.split("/")
    )


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_hex(kind: str, value) -> bool:
    return isinstance(value, str) and _HEX[kind].fullmatch(value) is not None


def _file_ref(value, where: str, need_release_asset: bool = False) -> None:
    if not isinstance(value, dict):
        raise ManifestError(f"{where} must be an object")
    if not isinstance(value.get("path"), str) or not safe_path(value["path"]):
        raise ManifestError(f"{where}.path is not a safe relative path")
    if not _is_hex("sha256", value.get("sha256")):
        raise ManifestError(f"{where}.sha256 must be 64 lowercase hex digits")
    if not _is_int(value.get("size")) or value["size"] < 0:
        raise ManifestError(f"{where}.size must be a non-negative integer")
    if need_release_asset and value.get("releaseAsset") is not None and not isinstance(value["releaseAsset"], str):
        raise ManifestError(f"{where}.releaseAsset must be a string or null")


def _assets(assets, where: str) -> None:
    if not isinstance(assets, dict):
        raise ManifestError(f"{where} must be an object")
    for key in ("eboot", "paramSfo", "recipe", "uiAtlasClean", "assetIndex", "gamedataRel", "scriptsRel", "songsRel", "abi"):
        _file_ref(assets.get(key), f"{where}.{key}", need_release_asset=True)
    if assets.get("uiLocale") is not None:
        _file_ref(assets["uiLocale"], f"{where}.uiLocale", need_release_asset=True)
    if assets.get("startupPng") is not None:
        _file_ref(assets["startupPng"], f"{where}.startupPng", need_release_asset=True)


def _rom(rom, where: str) -> None:
    if not isinstance(rom, dict):
        raise ManifestError(f"{where} must be an object")
    if not _is_hex("sha1", rom.get("sha1")):
        raise ManifestError(f"{where}.sha1 must be 40 lowercase hex digits")
    for key in ("name", "code"):
        if not isinstance(rom.get(key), str) or not rom[key]:
            raise ManifestError(f"{where}.{key} must be a non-empty string")
    if "language" in rom and rom["language"] is not None:
        if not isinstance(rom["language"], str) or not re.fullmatch(r"[a-z]{2}(_[a-z]{2})?", rom["language"]):
            raise ManifestError(f"{where}.language must be a lowercase language code")


def rom_language(rom: dict) -> str:
    if rom.get("language"):
        return rom["language"]
    code = rom.get("code", "")
    return CARTRIDGE_LANGUAGES.get(code[3:4], "en") if len(code) == 4 else "en"


def rom_variants(manifest: dict) -> list[dict]:
    """Return all buildable ROM variants (default EN first, followed by variants)."""
    out: list[dict] = []
    for rom in manifest["supportedRoms"]:
        out.append(
            {
                "rom": rom,
                "dataAbi": manifest["dataAbi"],
                "recipeRelease": manifest.get("recipeRelease", ""),
                "assets": manifest["assets"],
                "language": rom_language(rom),
            }
        )
    for variant in manifest.get("variants") or ():
        v = dict(variant)
        v.setdefault("language", rom_language(variant["rom"]))
        out.append(v)
    return out


def variant_for(manifest: dict, sha1: str, language: str | None = None) -> dict | None:
    matches = [v for v in rom_variants(manifest) if v["rom"]["sha1"] == sha1]
    if language:
        want = language.strip().lower().split("_")[0]
        matches = [v for v in matches if v["language"].split("_")[0] == want]
    return matches[0] if matches else None


def validate(manifest: dict) -> dict:
    """Verify web-manifest.json structure and cross-file references."""
    if not isinstance(manifest, dict):
        raise ManifestError("web-manifest must be a JSON object")
    if manifest.get("schemaVersion") != SCHEMA_VERSION:
        raise ManifestError(f"Unsupported manifest schemaVersion {manifest.get('schemaVersion')!r}")
    if manifest.get("kind") != KIND:
        raise ManifestError(f"Unexpected manifest kind {manifest.get('kind')!r}")
    if not isinstance(manifest.get("version"), str) or not manifest["version"]:
        raise ManifestError("version must be a non-empty string")
    if not isinstance(manifest.get("builderVersion"), str) or not manifest["builderVersion"]:
        raise ManifestError("builderVersion must be a non-empty string")
    if not _is_hex("abi", manifest.get("dataAbi")):
        raise ManifestError("dataAbi must be 8 lowercase hex digits")
    roms = manifest.get("supportedRoms")
    if not isinstance(roms, list) or not roms:
        raise ManifestError("supportedRoms must list at least one supported ROM")
    for i, rom in enumerate(roms):
        _rom(rom, f"supportedRoms[{i}]")
    entry = manifest.get("entrypoint")
    if not isinstance(entry, dict) or any(
        entry.get(k) != ENTRYPOINT[k] for k in ("pythonPath", "module", "function")
    ):
        raise ManifestError(f"Unexpected entrypoint {entry!r}")
    if entry.get("apiVersion", 1) not in API_VERSIONS:
        raise ManifestError(f"Unsupported entrypoint apiVersion {entry.get('apiVersion')!r}")
    _assets(manifest.get("assets"), "assets")
    variants = manifest.get("variants")
    if variants is not None:
        if not isinstance(variants, list):
            raise ManifestError("variants must be a list")
        for i, v in enumerate(variants):
            if not isinstance(v, dict):
                raise ManifestError(f"variants[{i}] must be an object")
            _rom(v.get("rom"), f"variants[{i}].rom")
            if not _is_hex("abi", v.get("dataAbi")):
                raise ManifestError(f"variants[{i}].dataAbi must be 8 lowercase hex digits")
            _assets(v.get("assets"), f"variants[{i}].assets")
    seen_langs: set[tuple[str, str]] = set()
    for v in rom_variants(manifest):
        key = (v["rom"]["sha1"], v["language"])
        if key in seen_langs:
            raise ManifestError(f"Duplicate variant for ROM {key[0]} language {key[1]!r}")
        seen_langs.add(key)
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ManifestError("files must list payload files")
    seen: set[str] = set()
    for i, item in enumerate(files):
        _file_ref(item, f"files[{i}]")
        if item["path"] in seen:
            raise ManifestError(f"Duplicate file path in manifest: {item['path']}")
        if item["path"].lower().endswith(FORBIDDEN_SUFFIXES):
            raise ManifestError(f"Forbidden file type in payload: {item['path']}")
        seen.add(item["path"])
    for variant in rom_variants(manifest):
        for key in ("eboot", "paramSfo", "recipe", "uiAtlasClean", "assetIndex", "gamedataRel", "scriptsRel", "songsRel", "abi"):
            if variant["assets"][key]["path"] not in seen:
                raise ManifestError(f"Missing {key} file {variant['assets'][key]['path']} in manifest.files")
        if variant["assets"].get("uiLocale") is not None:
            if variant["assets"]["uiLocale"]["path"] not in seen:
                raise ManifestError("Missing uiLocale file in manifest.files")
        if variant["assets"].get("startupPng") is not None:
            if variant["assets"]["startupPng"]["path"] not in seen:
                raise ManifestError("Missing startupPng file in manifest.files")
    return manifest
