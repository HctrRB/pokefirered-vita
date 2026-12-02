"""End-to-end and unit test suite for pokefirered_vita_builder."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "builder"))
sys.path.insert(0, str(ROOT / "tools" / "vita_pak"))

from pokefirered_vita_builder import build as vb  # noqa: E402
from pokefirered_vita_builder import pak as vpak  # noqa: E402
from pokefirered_vita_builder import precompiled as pc  # noqa: E402
from pokefirered_vita_builder import recipe as rcp  # noqa: E402
from pokefirered_vita_builder import ui_atlas  # noqa: E402
from pokefirered_vita_builder import web  # noqa: E402
from pokefirered_vita_builder import webmanifest as wm  # noqa: E402
import release_audit as ra  # noqa: E402


ROM_EN_V11 = ROOT / "build-vita-es" / "research" / "pokefirered" / "pokefirered_rev1.gba"
ROM_ES = ROOT / "rom esp" / "Pokemon - Edicion Rojo Fuego (Spain).gba"
DIST_ZIP = ROOT / "dist" / "FireRedVita-WebPayload.zip"
BUILD_EN = ROOT / "build-vita"
BUILD_ES = ROOT / "build-vita-es"


def _minimal_gba_rom(code: bytes = b"BPRE", size: int = 0x4000) -> bytes:
    buf = bytearray(size)
    buf[0xA0:0xAC] = b"POKEMON FIRE"
    buf[0xAC:0xB0] = code
    return bytes(buf)


def _minimal_ui_atlas(with_gba_sprite: bool = False) -> bytes:
    font_count = 0
    sprite_count = 1
    tex_w, tex_h = 8, 8
    header = struct.pack(
        ui_atlas.HEADER_FMT,
        ui_atlas.UIA3_MAGIC,
        ui_atlas.UIA3_VERSION,
        tex_w,
        tex_h,
        font_count,
        sprite_count,
        0,
        0,
    )
    sw, sh = (2, 2) if with_gba_sprite else (0, 0)
    sprite = struct.pack(ui_atlas.SPRITE_FMT, 0, 0, sw, sh)
    pixels = bytearray(tex_w * tex_h * 2)
    if with_gba_sprite:
        pixels[0:4] = b"\xff\x7f\xff\x7f"
        pixels[16:20] = b"\xff\x7f\xff\x7f"
    return header + sprite + bytes(pixels)


def _build_synthetic_payload(tmp: Path, rom: bytes) -> Path:
    """Create a minimal valid FireRedVita-WebPayload.zip matching `rom`."""
    rom_sha1 = hashlib.sha1(rom).hexdigest()
    gen_data = b"GEN_OUT"
    prog = bytes([pc.LIT, len(gen_data)]) + gen_data
    test_crc = zlib.crc32(rom[0x100:0x110]) & 0xFFFFFFFF
    abi = vpak.engine_abi([("data/test.bin", 16, test_crc)])

    orig_atlas = _minimal_ui_atlas(with_gba_sprite=True)
    clean_atlas = ui_atlas.strip_ui_atlas(orig_atlas)

    rcp_obj = rcp.Recipe(
        engine_abi=abi,
        rom_sha1=rom_sha1,
        release="0.1.0-test",
        entries=[
            {"path": "data/test.bin", "size": 16, "crc": test_crc, "ops": [["C", 0x100, 16]]},
        ],
        bitmaps=[],
        literals=prog,
        generated=[
            {"path": "voxel/relief.bin", "size": len(gen_data), "crc": zlib.crc32(gen_data) & 0xFFFFFFFF, "ops": [["V", 0, len(prog)]]},
        ],
        inputs=[],
        vtree={},
        ui_atlas_crc=zlib.crc32(orig_atlas) & 0xFFFFFFFF,
    )
    blobs = {
        "licenses/LICENSE": b"MIT Test License\n",
        "licenses/NOTICE.md": b"Notice Test\n",
        "payload/eboot.bin": b"ELF_TEST_EBOOT",
        "payload/sce_sys/param.sfo": b"SFO0",
        "payload/sce_sys/icon0.png": b"PNG_ICON",
        "payload/sce_sys/pic0.png": b"PNG_PIC",
        "payload/sce_sys/livearea/contents/bg.png": b"PNG_BG",
        "payload/sce_sys/livearea/contents/startup.png": b"PNG_START",
        "payload/sce_sys/livearea/contents/template.xml": b"<livearea/>",
        "payload/voxel/trees.rgba5551": b"TREE",
        "payload/fireredvita.recipe": rcp_obj.to_bytes(),
        "payload/ui2/ui_atlas_clean.bin": clean_atlas,
        "payload/assets/asset_index.bin": b"AIDX",
        "payload/gamedata/gamedata.rel": b"GDRE",
        "payload/scripts/scripts.rel": b"SCRE",
        "payload/sound/songs.rel": b"SORE",
        "payload/engine/abi.bin": struct.pack("<I", abi),
        "python/pokefirered_vita_builder/__init__.py": b'__version__ = "0.1.0"\n',
    }
    ref = lambda p: {"path": p, "sha256": hashlib.sha256(blobs[p]).hexdigest(), "size": len(blobs[p])}
    manifest = {
        "schemaVersion": wm.SCHEMA_VERSION,
        "kind": wm.KIND,
        "version": "0.1.0-test",
        "builderVersion": "0.1.0",
        "dataAbi": f"{abi:08x}",
        "supportedRoms": [{"name": "Test FireRed", "code": "BPRE", "sha1": rom_sha1, "language": "en"}],
        "entrypoint": dict(wm.ENTRYPOINT),
        "assets": {
            "eboot": ref("payload/eboot.bin"),
            "paramSfo": ref("payload/sce_sys/param.sfo"),
            "recipe": ref("payload/fireredvita.recipe"),
            "uiAtlasClean": ref("payload/ui2/ui_atlas_clean.bin"),
            "assetIndex": ref("payload/assets/asset_index.bin"),
            "gamedataRel": ref("payload/gamedata/gamedata.rel"),
            "scriptsRel": ref("payload/scripts/scripts.rel"),
            "songsRel": ref("payload/sound/songs.rel"),
            "abi": ref("payload/engine/abi.bin"),
        },
        "files": [ref(p) for p in sorted(blobs)],
    }
    wm.validate(manifest)
    blobs[wm.MANIFEST_NAME] = json.dumps(manifest).encode("utf-8")

    out_zip = tmp / wm.PAYLOAD_NAME
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in sorted(blobs.items()):
            zf.writestr(name, data)
    return out_zip


class BuilderUnitTests(unittest.TestCase):
    def test_pak_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "test.pak"
            entries = [("a/one.bin", b"hello"), ("b/two.bin", b"world123")]
            abi = vpak.engine_abi([(k, len(v), zlib.crc32(v) & 0xFFFFFFFF) for k, v in entries])
            vpak.write_pak(p, entries, abi, b"\x11" * 20)
            with vpak.PakReader(p) as r:
                r.verify()
                self.assertEqual(r.read_entry(r.find("a/one.bin")), b"hello")
                self.assertEqual(r.read_entry(r.find("b/two.bin")), b"world123")

    def test_synthetic_web_build_and_audit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            rom_bytes = _minimal_gba_rom(b"BPRE", size=16 * 1024 * 1024)
            rom_path = tmp / "firered.gba"
            rom_path.write_bytes(rom_bytes)
            payload_zip = _build_synthetic_payload(tmp, rom_bytes)
            out_vpk = tmp / "pokefirered.vpk"

            orig_atlas = _minimal_ui_atlas(with_gba_sprite=True)
            with mock.patch.object(ui_atlas, "rebuild_ui_atlas", return_value=orig_atlas):
                raw_json = web.run_web_build(rom_path, payload_zip, out_vpk, fetch_followers=False)
            resp = json.loads(raw_json)
            self.assertTrue(resp["ok"], resp)
            self.assertTrue(out_vpk.is_file())
            with zipfile.ZipFile(out_vpk, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("fireredvita.pak", names)
                self.assertIn("eboot.bin", names)
                self.assertIn("ui2/ui_atlas.bin", names)
                self.assertEqual(zf.read("voxel/relief.bin"), b"GEN_OUT")

            allow = ra._load_allow(ra.DEFAULT_ALLOW_PATH)
            findings, _report = ra.audit_web_payload(payload_zip, [ra.RomIndex(rom_bytes, "test")], allow, max_own_texels=0, tolerance=256)
            self.assertEqual(findings, [])


class NativeParityTests(unittest.TestCase):
    def _assert_web_parity_with_native(self, rom_path: Path, build_dir: Path, locale: str = "en") -> None:
        with tempfile.TemporaryDirectory() as td:
            out_vpk = Path(td) / "pokefirered.vpk"
            raw_json = web.run_web_build(rom_path, DIST_ZIP, out_vpk, fetch_followers=False)
            resp = json.loads(raw_json)
            self.assertTrue(resp["ok"], resp)

            with zipfile.ZipFile(build_dir / "pokefirered.vpk", "r") as nat, zipfile.ZipFile(out_vpk, "r") as built:
                nat_names = {n for n in nat.namelist() if n != "followers/followers.pak"}
                built_names = set(built.namelist())
                self.assertEqual(built_names, nat_names)
                for name in sorted(nat_names):
                    # Local developer overrides in vita/sce_sys_custom/ are intentionally excluded from WebPayload.
                    if name.startswith("sce_sys/") and (ROOT / "vita" / "sce_sys_custom" / name[len("sce_sys/"):]).is_file():
                        base = ROOT / "vita" / name
                        if locale == "es" and name == "sce_sys/livearea/contents/startup.png":
                            es_base = ROOT / "vita" / "sce_sys" / "livearea" / "contents" / "startup_es.png"
                            if es_base.is_file():
                                base = es_base
                        self.assertEqual(built.read(name), base.read_bytes(), name)
                        continue
                    self.assertEqual(
                        built.read(name),
                        nat.read(name),
                        f"Byte mismatch vs native VPK on {name}",
                    )

    @unittest.skipUnless(DIST_ZIP.is_file() and ROM_EN_V11.is_file() and (BUILD_EN / "pokefirered.vpk").is_file(),
                         "Requires dist/FireRedVita-WebPayload.zip, local EN v1.1 ROM, and build-vita/pokefirered.vpk")
    def test_en_web_build_parity_with_native(self) -> None:
        self._assert_web_parity_with_native(ROM_EN_V11, BUILD_EN, locale="en")

    @unittest.skipUnless(DIST_ZIP.is_file() and ROM_ES.is_file() and (BUILD_ES / "pokefirered.vpk").is_file(),
                         "Requires dist/FireRedVita-WebPayload.zip, local ES ROM, and build-vita-es/pokefirered.vpk")
    def test_es_web_build_parity_with_native(self) -> None:
        self._assert_web_parity_with_native(ROM_ES, BUILD_ES, locale="es")


class WebFrontendTests(unittest.TestCase):
    def test_web_manifest_and_assets_integrity(self) -> None:
        web_root = ROOT / "web"
        manifest = json.loads((web_root / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("FireRed", manifest["name"])

        for rel in (
            "assets/web/logos/logo-compact-en.png",
            "assets/web/logos/logo-compact-es.png",
            "assets/web/logos/logo-full-en.png",
            "assets/web/logos/logo-full-es.png",
            "assets/web/media/favicon-128.png",
            "assets/web/media/hero-header-21x9.png",
        ):
            png_bytes = (web_root / rel).read_bytes()
            self.assertEqual(png_bytes[:8], b"\x89PNG\r\n\x1a\n", rel)

        for rel, want_wh in (
            ("vita/sce_sys/icon0.png", (128, 128)),
            ("vita/sce_sys/pic0.png", (960, 544)),
            ("vita/sce_sys/livearea/contents/bg.png", (840, 500)),
            ("vita/sce_sys/livearea/contents/startup.png", (280, 158)),
            ("vita/sce_sys/livearea/contents/startup_es.png", (280, 158)),
        ):
            raw = (ROOT / rel).read_bytes()
            w, h, bd, ct = struct.unpack(">IIBB", raw[16:26])
            self.assertEqual((w, h), want_wh, rel)
            self.assertEqual((bd, ct), (8, 3), f"{rel} must be 8-bit indexed PNG")
            self.assertNotIn(b"tRNS", raw, f"{rel} must not carry transparency chunk")

    def test_html_design_rules_and_i18n_parity(self) -> None:
        from html.parser import HTMLParser

        web_root = ROOT / "web"
        html_text = (web_root / "index.html").read_text(encoding="utf-8")
        i18n_js = (web_root / "js" / "i18n.js").read_text(encoding="utf-8")
        app_css = (web_root / "css" / "app.css").read_text(encoding="utf-8")

        self.assertIn('STORAGE_KEY = "firered_vita_lang"', i18n_js)

        en_body = i18n_js.split("  en: {", 1)[1].split("  es: {", 1)[0]
        es_body = i18n_js.split("  es: {", 1)[1].split("});", 1)[0]
        en_keys = set(re.findall(r"^[ ]{4}([a-z0-9_]+):", en_body, flags=re.M))
        es_keys = set(re.findall(r"^[ ]{4}([a-z0-9_]+):", es_body, flags=re.M))
        self.assertEqual(en_keys, es_keys, f"EN/ES key mismatch: {en_keys ^ es_keys}")

        # Verify antipiracy legal notices exist in both EN and ES
        self.assertIn("piracy", en_body.lower())
        self.assertIn("pirater", es_body.lower())

        class Inspector(HTMLParser):
            def __init__(self) -> None:
                super().__init__()
                self.i18n_keys: list[str] = []
                self.capture_slot_count = 0

            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                ad = dict(attrs)
                if ad.get("data-i18n"):
                    self.i18n_keys.append(ad["data-i18n"] or "")
                cls = (ad.get("class") or "").split()
                if "vita-capture-slot" in cls:
                    self.capture_slot_count += 1

        ins = Inspector()
        ins.feed(html_text)
        self.assertEqual(ins.capture_slot_count, 7)
        for cap_rel in re.findall(r'assets/web/captures/[A-Za-z0-9_.-]+\.jpg', html_text):
            cap_bytes = (web_root / cap_rel).read_bytes()
            self.assertEqual(cap_bytes[:2], b"\xff\xd8", cap_rel)
        for key in ins.i18n_keys:
            self.assertIn(key, en_keys, f"HTML data-i18n={key!r} missing from i18n.js")

        # Verify --accent-pokeball is strictly isolated to invalid/error states
        for block in app_css.split("}"):
            if "--accent-pokeball" in block or "225, 29, 72" in block:
                selector = block.split("{", 1)[0].strip()
                self.assertTrue(
                    "invalid" in selector or "alert-error" in selector,
                    f"--accent-pokeball leaked outside error state: {selector!r}",
                )

    def test_worker_and_serve_web_contract(self) -> None:
        import serve_web as sw

        worker_js = (ROOT / "web" / "js" / "builder-worker.js").read_text(encoding="utf-8")
        self.assertIn('loadPackage("lzma")', worker_js)
        self.assertIn("FireRedVita-WebPayload.zip", worker_js)
        self.assertIn("web-manifest.json", worker_js)
        self.assertIn("pokefirered.vpk", worker_js)
        self.assertIn("prep.entrypoint.module", worker_js)
        self.assertIn("prep.entrypoint.function", worker_js)

        dummy = sw.WebBuilderRequestHandler.__new__(sw.WebBuilderRequestHandler)
        dummy.directory = str((ROOT / "web").resolve())
        dummy._dist_dir = (ROOT / "dist").resolve()

        self.assertEqual(Path(dummy.translate_path("/index.html")).resolve(), (ROOT / "web" / "index.html").resolve())
        self.assertEqual(Path(dummy.translate_path("/manifest.json")).resolve(), (ROOT / "web" / "manifest.json").resolve())
        if (ROOT / "dist" / "web-manifest.json").is_file():
            self.assertEqual(
                Path(dummy.translate_path("/web-manifest.json?v=1")).resolve(),
                (ROOT / "dist" / "web-manifest.json").resolve(),
            )
            wm.validate(json.loads((ROOT / "dist" / "web-manifest.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
