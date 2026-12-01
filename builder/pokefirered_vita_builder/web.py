"""Browser Web Worker entrypoint for Pyodide-based PS Vita VPK builds."""

from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path
import tempfile
from typing import Callable
import zipfile

from . import __version__, followers
from .build import Payload, build_vpk
from .errors import BuilderError
from .recipe import RecipeError
from .rom import ROM_PROFILES, load_rom
from .webmanifest import ENTRYPOINT, MANIFEST_NAME, ManifestError, rom_variants, validate, variant_for

API_VERSION = ENTRYPOINT["apiVersion"]

STAGES = {
    "Checking the ROM": "rom",
    "Extracting game data": "data",
    "Packing game data archive": "data",
    "Generating scenery": "scenery",
    "Rebuilding native UI sprites": "scenery",
    "Fetching the follower sprites": "scenery",
    "Writing PS Vita VPK package": "verify",
    "Done": "verify",
}


def supported_sha1s(manifest: dict | None) -> tuple[str, ...]:
    if manifest:
        return tuple(v["rom"]["sha1"] for v in rom_variants(manifest))
    return tuple(ROM_PROFILES.values())


def _load_manifest(payload_path: Path, manifest_path: str | Path | None) -> dict | None:
    try:
        if manifest_path is not None:
            return validate(json.loads(Path(manifest_path).read_text(encoding="utf-8")))
        if payload_path.is_dir():
            cand = payload_path / MANIFEST_NAME
            return validate(json.loads(cand.read_text(encoding="utf-8"))) if cand.is_file() else None
        if payload_path.is_file() and zipfile.is_zipfile(payload_path):
            with zipfile.ZipFile(payload_path, "r") as zf:
                if MANIFEST_NAME in zf.namelist():
                    return validate(json.loads(zf.read(MANIFEST_NAME).decode("utf-8")))
    except (OSError, ValueError, zipfile.BadZipFile, ManifestError) as exc:
        raise BuilderError("This release web manifest is not valid.", str(exc), code="manifest_invalid") from exc
    return None


def _open_payload_dir(payload_path: Path):
    """Yield an extracted `payload/` root directory from either a folder or WebPayload ZIP."""
    if payload_path.is_file() and zipfile.is_zipfile(payload_path):
        tmp = tempfile.TemporaryDirectory(prefix="fireredvita-payload-")
        with zipfile.ZipFile(payload_path, "r") as zf:
            for member in zf.infolist():
                if not member.is_dir() and member.filename.startswith("payload/"):
                    zf.extract(member, tmp.name)
        return tmp, Path(tmp.name) / "payload"
    root = payload_path / "payload" if (payload_path / "payload").is_dir() and not (payload_path / "fireredvita.recipe").is_file() else payload_path
    return nullcontext(), root


def build_vpk_for_web(
    rom_path: str | Path,
    payload_path: str | Path,
    output_path: str | Path,
    progress_callback: Callable[[str, float, str], None] | None = None,
    manifest_path: str | Path | None = None,
    language: str | None = None,
    fetch_followers: bool = True,
) -> dict:
    """Build `pokefirered.vpk` in-process from a browser ROM buffer and payload tree."""
    ppath = Path(payload_path)
    manifest = _load_manifest(ppath, manifest_path)

    def report(fraction: float, message: str) -> None:
        if progress_callback is not None:
            stage = STAGES.get(message.split(": ", 1)[0], "data")
            progress_callback(stage, fraction, message)

    rom = load_rom(Path(rom_path), supported_sha1s(manifest))
    variant = variant_for(manifest, rom.sha1, language) if manifest is not None else None
    if manifest is not None and variant is None:
        raise BuilderError(f"This release has no '{language}' version for this ROM.", code="rom_mismatch")

    fetcher: followers.Fetcher | bool = False
    if fetch_followers:
        fetcher = followers.Fetcher(
            followers.load_sources(),
            fetch=followers.xhr_fetch,
            workers=1,
            hosts=followers.HOSTS[1:],
        )

    ctx, payload_root = _open_payload_dir(ppath)
    with ctx:
        info = build_vpk(
            Path(rom_path),
            Payload(payload_root),
            Path(output_path),
            progress=report,
            rom=rom,
            follower_fetcher=fetcher,
            language=language,
        )
    info.pop("variant", None)
    expected = variant["dataAbi"] if variant is not None else None
    if expected is not None and f"{info['abi']:08x}" != expected:
        raise BuilderError("Generated game data ABI does not match the release manifest.", code="abi_mismatch")
    info["abi"] = f"{info['abi']:08x}"
    info["builderVersion"] = __version__
    return info


def describe(exc: BaseException) -> dict[str, str]:
    """Serialize any build error into a structured dict for the browser UI."""
    if isinstance(exc, BuilderError):
        return {"code": exc.code, "message": exc.message, "hint": exc.hint}
    if isinstance(exc, MemoryError):
        return {"code": "insufficient_memory", "message": "The browser ran out of memory.", "hint": ""}
    if isinstance(exc, (RecipeError, followers.FollowersError, ManifestError)):
        return {"code": "pak_invalid", "message": "The generated data pack failed verification.", "hint": str(exc)}
    return {"code": "internal_error", "message": "The builder stopped unexpectedly.", "hint": f"{type(exc).__name__}: {exc}"}


def run_web_build(
    rom_path: str | Path,
    payload_path: str | Path,
    output_path: str | Path,
    progress_callback: Callable[[str, float, str], None] | None = None,
    manifest_path: str | Path | None = None,
    language: str | None = None,
    fetch_followers: bool = True,
) -> str:
    """JSON-returning wrapper invoked by the Pyodide Web Worker (never raises normal build errors)."""
    try:
        result = build_vpk_for_web(
            rom_path,
            payload_path,
            output_path,
            progress_callback=progress_callback,
            manifest_path=manifest_path,
            language=language or None,
            fetch_followers=fetch_followers,
        )
        return json.dumps({"ok": True, "apiVersion": API_VERSION, "result": result})
    except BaseException as exc:  # noqa: BLE001
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        return json.dumps({"ok": False, "apiVersion": API_VERSION, "error": describe(exc)})
