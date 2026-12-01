"""HeartGold/SoulSilver follower sprites and texts packed into `followers/followers.pak` (`PKF1`).

Fetches raw pinned NSBTX models and poke-corpus banks from jsDelivr / GitHub,
verifies every file size and SHA-256 against `followers_sources.py`, converts
sprites to GBA 4bpp (`FMN1`) and texts to GBA charmapped strings (`FMT1`), and
packs them into a deterministic uncompressed `PKF1` archive matching
`tools/pack_followers.py`. Adapted from Emerald 3DS followers.py (CC BY-NC-SA 4.0).
"""

from __future__ import annotations

import hashlib
import os
import re
import struct
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

FMN1_MAGIC = b"FMN1"
FMT1_MAGIC = b"FMT1"
PKF1_MAGIC = b"PKF1"
PKF1_VERSION = 1
PKF1_HEADER_STRUCT = struct.Struct("<4sIII")
PKF1_ENTRY_STRUCT = struct.Struct("<24sII")
MAX_KEY_BYTES = 23

TEXT_BANK = 265
TEXT_COUNT = 759
LANGUAGES = ("en", "es", "fr", "it", "de")
ROM_LANGUAGES = {"E": "en", "S": "es", "F": "fr", "I": "it", "D": "de"}
FRAMES = 8
HOSTS = (
    "https://raw.githubusercontent.com/{repo}/{commit}/{path}",
    "https://cdn.jsdelivr.net/gh/{repo}@{commit}/{path}",
)

_CHARS = {
    " ": 0x00,
    "Ç": 0x04,
    "È": 0x05,
    "à": 0x16,
    "á": 0x17,
    "ç": 0x19,
    "è": 0x1A,
    "é": 0x1B,
    "ê": 0x1C,
    "î": 0x20,
    "ò": 0x22,
    "ó": 0x23,
    "ô": 0x24,
    "œ": 0x25,
    "ù": 0x26,
    "ú": 0x27,
    "û": 0x28,
    "ñ": 0x29,
    "¿": 0x51,
    "¡": 0x52,
    "â": 0x68,
    "í": 0x6F,
    "!": 0xAB,
    "?": 0xAC,
    ".": 0xAD,
    "-": 0xAE,
    "'": 0xB4,
    "’": 0xB4,
    ",": 0xB8,
    ":": 0xF0,
    "ü": 0xF6,
    "ß": 0x15,
    "Ä": 0xF1,
    "Ö": 0xF2,
    "Ü": 0xF3,
    "ä": 0xF4,
    "ö": 0xF5,
}
_VARS = {"0101": b"\xFD\x02", "0103": b"\xFD\x01", "0108": b"\xFD\x03", "0200": b""}
_TOKEN = re.compile(r"\[VAR ([0-9A-F]{4})\([^\]]*\)\]|\\(.)|(.)", re.S)


class FollowersError(Exception):
    pass


def load_sources() -> dict:
    from .followers_sources import SOURCES

    return SOURCES


def sprite_files(sources: dict) -> list[dict]:
    return [f for f in sources["files"] if f.get("key")]


def text_files(sources: dict, languages: tuple[str, ...] = LANGUAGES) -> list[dict]:
    return [f for f in sources["files"] if f.get("language") in languages]


def urls(sources: dict, entry: dict, hosts: tuple[str, ...] = HOSTS) -> list[str]:
    src = sources["sources"][entry["source"]]
    return [h.format(repo=src["repo"], commit=src["commit"], path=entry["path"]) for h in hosts]


def check(entry: dict, data: bytes) -> bool:
    return len(data) == entry["size"] and hashlib.sha256(data).hexdigest() == entry["sha256"]


def _dictionary(buf: bytes, off: int) -> list[tuple[str, bytes]]:
    _, count, _ = struct.unpack_from("<BBH", buf, off)
    p = off + 4 + 8 + 4 * count
    size, _ = struct.unpack_from("<HH", buf, p)
    p += 4
    entries = [buf[p + i * size : p + (i + 1) * size] for i in range(count)]
    p += size * count
    names = [buf[p + i * 16 : p + (i + 1) * 16].rstrip(b"\0").decode("latin-1") for i in range(count)]
    return list(zip(names, entries))


def parse_nsbtx(buf: bytes) -> tuple[list[dict], list[list[int]]]:
    if buf[:4] != b"BTX0":
        raise FollowersError("not a BTX0 file")
    t = struct.unpack_from("<I", buf, 0x10)[0]
    if buf[t : t + 4] != b"TEX0":
        raise FollowersError("no TEX0 block")
    tex_info = struct.unpack_from("<H", buf, t + 0x0E)[0]
    tex_data = struct.unpack_from("<I", buf, t + 0x14)[0]
    pal_size = struct.unpack_from("<I", buf, t + 0x30)[0] << 3
    pal_info = struct.unpack_from("<I", buf, t + 0x34)[0]
    pal_data = struct.unpack_from("<I", buf, t + 0x38)[0]

    textures: list[dict] = []
    for _, e in _dictionary(buf, t + tex_info):
        param = struct.unpack_from("<I", e, 0)[0]
        w, h = 8 << ((param >> 20) & 7), 8 << ((param >> 23) & 7)
        start = t + tex_data + ((param & 0xFFFF) << 3)
        textures.append(
            {
                "w": w,
                "h": h,
                "fmt": (param >> 26) & 7,
                "t0": (param >> 29) & 1,
                "data": buf[start : start + w * h // 2],
            }
        )

    palettes: list[list[int]] = []
    for _, e in _dictionary(buf, t + pal_info):
        start = t + pal_data + (struct.unpack_from("<H", e, 0)[0] << 3)
        raw = buf[start : t + pal_data + pal_size]
        if len(raw) < 32:
            raise FollowersError("short palette")
        palettes.append([c & 0x7FFF for c in struct.unpack_from("<16H", raw, 0)])
    return textures, palettes


def gba_tiles(linear: bytes, w: int, h: int) -> bytes:
    row = w // 2
    out = bytearray()
    for ty in range(0, h, 8):
        for tx in range(0, row, 4):
            for y in range(ty, ty + 8):
                out += linear[y * row + tx : y * row + tx + 4]
    return bytes(out)


def convert(nsbtx: bytes, flags: int = 0) -> bytes:
    textures, palettes = parse_nsbtx(nsbtx)
    if len(textures) != FRAMES or len(palettes) < 2:
        raise FollowersError(f"{len(textures)} textures, {len(palettes)} palettes")
    w, h = textures[0]["w"], textures[0]["h"]
    for tex in textures:
        if (tex["w"], tex["h"], tex["fmt"], tex["t0"]) != (w, h, 3, 1) or len(tex["data"]) != w * h // 2:
            raise FollowersError(f"unexpected texture {tex['w']}x{tex['h']} fmt {tex['fmt']}")
    head = FMN1_MAGIC + bytes((w, h, FRAMES, flags))
    return (
        head
        + struct.pack("<16H", *palettes[0])
        + struct.pack("<16H", *palettes[1])
        + b"".join(gba_tiles(tex["data"], w, h) for tex in textures)
    )


def param_flags(csv_text: str) -> list[int]:
    flags: list[int] = []
    for line in csv_text.splitlines()[1:]:
        cols = line.strip().split(",")
        if len(cols) >= 5:
            flags.append(int(cols[2] == "true") | (int(cols[3] == "true") << 1) | (int(cols[4] == "true") << 2))
    return flags


def encode_message(text: str) -> bytes:
    out = bytearray()
    for var, esc, ch in _TOKEN.findall(text):
        if var:
            if var not in _VARS:
                raise FollowersError(f"unknown text variable {var}")
            out += _VARS[var]
        elif esc:
            out.append(0xFB if esc == "c" else 0x00)
        elif "0" <= ch <= "9":
            out.append(0xA1 + ord(ch) - ord("0"))
        elif "A" <= ch <= "Z":
            out.append(0xBB + ord(ch) - ord("A"))
        elif "a" <= ch <= "z":
            out.append(0xD5 + ord(ch) - ord("a"))
        else:
            out.append(_CHARS.get(ch, 0xAC))
    data = re.sub(rb"\x00*\xFB\x00*", b"\xFB", bytes(out))
    data = re.sub(rb"\x00{2,}", b"\x00", data).strip(b"\x00")
    return data + b"\xFF"


def bank_messages(corpus: str, bank: int = TEXT_BANK) -> list[str]:
    lines = corpus.replace("\r\n", "\n").split("\n")
    try:
        start = lines.index(f"Text File : {bank}") + 2
    except ValueError as exc:
        raise FollowersError(f"bank {bank} not found in text corpus") from exc
    end = start
    while end < len(lines) and not lines[end].startswith("~~~"):
        end += 1
    return lines[start:end]


def convert_texts(corpus: str) -> bytes:
    messages = bank_messages(corpus)
    if len(messages) != TEXT_COUNT:
        raise FollowersError(f"bank {TEXT_BANK} has {len(messages)} messages, expected {TEXT_COUNT}")
    blobs = [encode_message(m) for m in messages]
    offsets: list[int] = []
    at = 8 + 4 * len(blobs)
    for b in blobs:
        offsets.append(at)
        at += len(b)
    return FMT1_MAGIC + struct.pack("<HH", len(blobs), 0) + struct.pack(f"<{len(blobs)}I", *offsets) + b"".join(blobs)


def xhr_fetch(url: str) -> bytes:
    """Synchronous GET from a Pyodide Web Worker."""
    from js import XMLHttpRequest  # type: ignore[import-not-found]

    req = XMLHttpRequest.new()
    req.open("GET", url, False)
    req.responseType = "arraybuffer"
    req.send(None)
    if req.status != 200:
        raise OSError(f"HTTP {req.status}")
    return bytes(req.response.to_py())


def urllib_fetch(url: str) -> bytes:
    import urllib.request

    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()


class Fetcher:
    """Fetch pinned follower assets from local cache or CDN, validating SHA-256."""

    def __init__(
        self,
        sources: dict,
        local: tuple[Path, ...] | list[Path] = (),
        cache: Path | None = None,
        fetch: Callable[[str], bytes] = urllib_fetch,
        network: bool = True,
        workers: int = 8,
        hosts: tuple[str, ...] = HOSTS,
    ) -> None:
        self.sources = sources
        self.local = [Path(p) for p in local]
        self.cache = cache
        self.fetch = fetch
        self.network = network
        self.workers = workers
        self.hosts = hosts
        self.downloaded = 0
        self._lock = threading.Lock()

    def get(self, entry: dict) -> bytes | None:
        for root in self.local:
            path = root / entry["source"] / entry["path"]
            if path.is_file():
                data = path.read_bytes()
                if check(entry, data):
                    return data
        cached = self.cache / entry["sha256"] if self.cache else None
        if cached is not None and cached.is_file():
            data = cached.read_bytes()
            if check(entry, data):
                return data
        if not self.network:
            return None
        for url in urls(self.sources, entry, self.hosts):
            try:
                data = self.fetch(url)
            except Exception:
                continue
            if check(entry, data):
                with self._lock:
                    self.downloaded += 1
                if cached is not None:
                    try:
                        cached.parent.mkdir(parents=True, exist_ok=True)
                        tmp = cached.with_suffix(".tmp")
                        tmp.write_bytes(data)
                        tmp.replace(cached)
                    except OSError:
                        pass
                return data
        return None


def _collect_sprite(entry: dict, data: bytes | None, flags: list[int], files: dict[str, bytes], missing: list[str]) -> None:
    if data is None:
        missing.append(entry["key"])
        return
    idx = entry["follower_index"]
    try:
        files[f"mon/{entry['key']}.bin"] = convert(data, flags[idx] if idx < len(flags) else 0)
    except (FollowersError, struct.error):
        missing.append(entry["key"])


def pack_followers_pak(files: dict[str, bytes]) -> bytes:
    """Serialize `{key: bytes}` (e.g. `mon/025.bin`, `text/es.bin`) into a `PKF1` archive."""
    entries = sorted(
        (key, data)
        for key, data in files.items()
        if key.startswith(("mon/", "text/")) and key.endswith(".bin")
    )
    if not entries:
        raise FollowersError("No follower binary entries to pack")

    def align4(v: int) -> int:
        return (v + 3) & ~3

    data_offset = align4(PKF1_HEADER_STRUCT.size + PKF1_ENTRY_STRUCT.size * len(entries))
    toc = bytearray()
    payloads: list[bytes] = []
    cursor = data_offset

    for key, raw in entries:
        kb = key.encode("ascii")
        if len(kb) > MAX_KEY_BYTES:
            raise FollowersError(f"Follower key too long: {key}")
        toc.extend(PKF1_ENTRY_STRUCT.pack(kb, cursor, len(raw)))
        payloads.append(raw)
        cursor = align4(cursor + len(raw))

    out = bytearray(PKF1_HEADER_STRUCT.pack(PKF1_MAGIC, PKF1_VERSION, len(entries), 0))
    out.extend(toc)
    if len(out) < data_offset:
        out.extend(b"\x00" * (data_offset - len(out)))
    for raw in payloads:
        out.extend(raw)
        rem = align4(len(raw)) - len(raw)
        if rem:
            out.extend(b"\x00" * rem)
    return bytes(out)


def build_followers_pak(
    fetcher: Fetcher,
    progress: Callable[[float], None] | None = None,
    languages: tuple[str, ...] = LANGUAGES,
) -> tuple[bytes | None, dict]:
    """Fetch follower assets, convert them, and return `(pkf1_bytes_or_none, stats)`."""
    sources = fetcher.sources
    params = next(f for f in sources["files"] if f["path"].endswith("tp_param.csv"))
    csv = fetcher.get(params)
    flags = param_flags(csv.decode("utf-8")) if csv else []
    entries = sprite_files(sources)
    files: dict[str, bytes] = {}
    missing: list[str] = []

    if fetcher.workers > 1:
        with ThreadPoolExecutor(fetcher.workers) as pool:
            for done, (entry, data) in enumerate(pool.map(lambda e: (e, fetcher.get(e)), entries), 1):
                _collect_sprite(entry, data, flags, files, missing)
                if progress and done % 20 == 0:
                    progress(done / len(entries))
    else:
        for done, entry in enumerate(entries, 1):
            _collect_sprite(entry, fetcher.get(entry), flags, files, missing)
            if progress and done % 20 == 0:
                progress(done / len(entries))

    texts = 0
    for entry in text_files(sources, languages):
        data = fetcher.get(entry)
        try:
            if data is None:
                raise FollowersError("not fetched")
            files[f"text/{entry['language']}.bin"] = convert_texts(data.decode("utf-8"))
            texts += 1
        except (FollowersError, UnicodeDecodeError):
            missing.append(f"text_{entry['language']}")

    pak_bytes = pack_followers_pak(files) if files else None
    info = {
        "sprites": len(files) - texts,
        "texts": texts,
        "missing": missing,
        "downloaded": fetcher.downloaded,
    }
    return pak_bytes, info
