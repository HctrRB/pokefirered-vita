"""Reconstruct the 67 GBA UI sprites in `ui2/ui_atlas.bin` (`UIA3` v3) from ROM/pak assets.

Keeping ONLY clean fonts, white fill block, and original port icons
(`START_DEX`, `START_PARTY`, `START_BAG`, `START_CARD`, `START_SAVE`, `START_GEAR`,
`MEGA_KEY`, `CAT_PHYSICAL`, `CAT_SPECIAL`, `CAT_STATUS`, `GENDER_MALE`,
`GENDER_FEMALE`, `SHINY_STAR`) in `WebPayload`'s `ui_atlas_clean.bin` eliminates
all GBA artwork from the payload while reproducing the complete UIA3 v3 atlas
purely in Python without Pillow.
"""

from __future__ import annotations

import struct
import zlib
from typing import Callable

from .recipe import RecipeError, lz77_decompress

UIA3_MAGIC = b"UIA3"
UIA3_VERSION = 3
HEADER_FMT = "<4s7I"
HEADER_SIZE = 32
FONT_FMT = "<4BHHII"
FONT_SIZE = 16
GLYPH_SIZE = 16
SPRITE_FMT = "<4H"
SPRITE_SIZE = 8

BALLS = (
    ("BALL_POKE", "poke_ball", "poke_ball"),
    ("BALL_GREAT", "great_ball", "great_ball"),
    ("BALL_ULTRA", "ultra_ball", "ultra_ball"),
    ("BALL_MASTER", "master_ball", "master_ball"),
    ("BALL_SAFARI", "safari_ball", "safari_ball"),
    ("BALL_NET", "net_ball", "net_ball"),
    ("BALL_DIVE", "dive_ball", "dive_ball"),
    ("BALL_NEST", "nest_ball", "nest_ball"),
    ("BALL_REPEAT", "repeat_ball", "repeat_ball"),
    ("BALL_TIMER", "timer_ball", "repeat_ball"),
    ("BALL_LUXURY", "luxury_ball", "luxury_ball"),
    ("BALL_PREMIER", "premier_ball", "luxury_ball"),
)

CLEAN_HUB_ICONS = (
    "START_DEX",
    "START_PARTY",
    "START_BAG",
    "START_CARD",
    "START_SAVE",
    "START_GEAR",
    "MEGA_KEY",
    "CAT_PHYSICAL",
    "CAT_SPECIAL",
    "CAT_STATUS",
)

STATUS = ("PSN", "PAR", "SLP", "FRZ", "BRN", "PKRS", "FNT")

TYPE_ICON_ENTRIES = (
    ("TYPE_NORMAL", 0x20),
    ("TYPE_FIGHTING", 0x64),
    ("TYPE_FLYING", 0x60),
    ("TYPE_POISON", 0x80),
    ("TYPE_GROUND", 0x48),
    ("TYPE_ROCK", 0x44),
    ("TYPE_BUG", 0x6C),
    ("TYPE_GHOST", 0x68),
    ("TYPE_STEEL", 0x88),
    ("TYPE_MYSTERY", 0xA4),
    ("TYPE_FIRE", 0x24),
    ("TYPE_WATER", 0x28),
    ("TYPE_GRASS", 0x2C),
    ("TYPE_ELECTRIC", 0x40),
    ("TYPE_PSYCHIC", 0x84),
    ("TYPE_ICE", 0x4C),
    ("TYPE_DRAGON", 0xA0),
    ("TYPE_DARK", 0x8C),
)


def sprite_id_names() -> list[str]:
    """Exact 80-sprite name list matching tools/ui2/build_atlas.py `UI_SPR_*` IDs."""
    names = [sym for sym, _, _ in BALLS]
    names += list(CLEAN_HUB_ICONS)
    names.append("START_MAP")
    for g in ("MALE", "FEMALE"):
        names += [f"BAG_{g}_{f}" for f in range(4)]
    names += ["GENDER_MALE", "GENDER_FEMALE", "SHINY_STAR"]
    names += ["MAP_KANTO", "MAP_SEVII_123", "MAP_SEVII_45", "MAP_SEVII_67"]
    names += ["HEAD_RED", "HEAD_LEAF"]
    names += [f"BADGE_{i}" for i in range(1, 9)]
    names += [f"STATUS_{s}" for s in STATUS]
    names += ["HOLD_ITEM", "HOLD_MAIL"]
    names += [sym for sym, _ in TYPE_ICON_ENTRIES]
    names += ["BATTLE_BALL_OK", "BATTLE_BALL_EMPTY", "BATTLE_BALL_STATUS", "BATTLE_BALL_FAINTED", "BATTLE_CAUGHT"]
    return names


SPRITE_NAMES = sprite_id_names()
CLEAN_PORT_SPRITES = frozenset(CLEAN_HUB_ICONS + ("GENDER_MALE", "GENDER_FEMALE", "SHINY_STAR"))


def _bgr555_to_rgba5551(colour: int) -> int:
    return ((colour & 31) << 11) | (((colour >> 5) & 31) << 6) | (((colour >> 10) & 31) << 1) | 1


def _pal16(gbapal: bytes, offset: int = 0) -> list[int]:
    cols = struct.unpack_from("<16H", gbapal, offset)
    return [0] + [_bgr555_to_rgba5551(c) for c in cols[1:]]


def _decode_4bpp_sheet(tiles: bytes, pal: list[int], sheet_w: int, x0: int, y0: int, w: int, h: int) -> list[int]:
    """Decode a rectangular crop `(x0, y0, w, h)` from a 4bpp tile sheet of width `sheet_w`."""
    tiles_per_row = sheet_w // 8
    out = [0] * (w * h)
    for dy in range(h):
        sy = y0 + dy
        tr = sy >> 3
        py = sy & 7
        for dx in range(w):
            sx = x0 + dx
            tc = sx >> 3
            px = sx & 7
            tb = (tr * tiles_per_row + tc) * 32
            b = tiles[tb + py * 4 + (px >> 1)]
            ci = (b >> 4) if (px & 1) else (b & 0xF)
            if ci:
                out[dy * w + dx] = pal[ci]
    return out


def _render_region_map(tiles_raw: bytes, pal_raw: bytes, map_raw: bytes) -> tuple[int, int, list[int]]:
    entries = struct.unpack("<600H", map_raw)
    tx0, tx1 = 2, 28
    ty0, ty1 = 2, 20
    w = (tx1 - tx0) * 8
    h = (ty1 - ty0) * 8
    pals = [_pal16(pal_raw, b * 32) for b in range(len(pal_raw) // 32)]
    out = [0] * (w * h)
    for ty in range(ty0, ty1):
        for tx in range(tx0, tx1):
            entry = entries[ty * 30 + tx]
            tile_idx = entry & 0x3FF
            hflip = (entry >> 10) & 1
            vflip = (entry >> 11) & 1
            pal_bank = (entry >> 12) & 0xF
            tile_off = tile_idx * 32
            if tile_off + 32 > len(tiles_raw):
                continue
            pal = pals[pal_bank]
            for py in range(8):
                sy = (7 - py) if vflip else py
                for px in range(8):
                    sx = (7 - px) if hflip else px
                    b = tiles_raw[tile_off + sy * 4 + (sx >> 1)]
                    ci = (b >> 4) if (sx & 1) else (b & 0xF)
                    if ci:
                        out[((ty - ty0) * 8 + py) * w + ((tx - tx0) * 8 + px)] = pal[ci]
    return w, h, out


def _parse_header(atlas: bytes) -> tuple[int, int, int, list[tuple[int, int, int, int]]]:
    if len(atlas) < HEADER_SIZE or atlas[:4] != UIA3_MAGIC:
        raise RecipeError("Invalid UIA3 atlas header")
    ver, tw, th, fc, sc, _wx, _wy = struct.unpack_from("<7I", atlas, 4)
    if ver != UIA3_VERSION:
        raise RecipeError(f"Unsupported UIA3 atlas version {ver}")
    fonts_at = HEADER_SIZE
    gc = 0
    for i in range(fc):
        _face, _px, _asc, _lh, gcount, _pad, _first, _pad2 = struct.unpack_from(FONT_FMT, atlas, fonts_at + i * FONT_SIZE)
        gc += gcount
    sprites_at = fonts_at + fc * FONT_SIZE + gc * GLYPH_SIZE
    pixels_at = sprites_at + sc * SPRITE_SIZE
    if pixels_at + tw * th * 2 > len(atlas):
        raise RecipeError("Truncated UIA3 atlas payload")
    rects = [struct.unpack_from(SPRITE_FMT, atlas, sprites_at + i * SPRITE_SIZE) for i in range(sc)]
    return tw, th, pixels_at, rects


def strip_ui_atlas(atlas: bytes) -> bytes:
    """Zero out the 67 GBA UI sprites in a UIA3 v3 atlas, keeping fonts and clean port icons."""
    tw, _th, pixels_at, rects = _parse_header(atlas)
    buf = bytearray(atlas)
    for sid, (x, y, w, h) in enumerate(rects):
        if SPRITE_NAMES[sid] in CLEAN_PORT_SPRITES:
            continue
        zero_row = b"\x00" * (w * 2)
        for row in range(h):
            off = pixels_at + ((y + row) * tw + x) * 2
            buf[off : off + w * 2] = zero_row
    return bytes(buf)


def _decode_gba_sprites(get_asset: Callable[[str], bytes]) -> dict[str, tuple[int, int, list[int]]]:
    """Decode all 67 fixed GBA UI sprites directly from packaged asset blobs."""

    def read_plain(path: str) -> bytes:
        raw = get_asset(path)
        return lz77_decompress(raw, 0) if path.endswith(".lz") else raw

    out: dict[str, tuple[int, int, list[int]]] = {}

    for sym, gfx_stem, pal_stem in BALLS:
        bt = read_plain(f"graphics/items/icons/{gfx_stem}.4bpp.lz")
        bp = _pal16(read_plain(f"graphics/items/icon_palettes/{pal_stem}.gbapal.lz"))
        out[sym] = (16, 16, _decode_4bpp_sheet(bt, bp, 24, 4, 4, 16, 16))

    tm_tiles = read_plain("graphics/items/icons/town_map.4bpp.lz")
    tm_pal = _pal16(read_plain("graphics/items/icon_palettes/town_map.gbapal.lz"))
    out["START_MAP"] = (24, 24, _decode_4bpp_sheet(tm_tiles, tm_pal, 24, 0, 0, 24, 24))

    bag_pal = _pal16(read_plain("graphics/interface/bag.gbapal.lz"))
    for gender, path in (("MALE", "graphics/interface/bag_male.4bpp.lz"), ("FEMALE", "graphics/interface/bag_female.4bpp.lz")):
        bt = read_plain(path)
        for f_idx in range(4):
            out[f"BAG_{gender}_{f_idx}"] = (64, 64, _decode_4bpp_sheet(bt, bag_pal, 64, 0, f_idx * 64, 64, 64))

    rm_tiles = read_plain("graphics/region_map/region_map.4bpp.lz")
    rm_pal = read_plain("graphics/region_map/region_map.gbapal")
    for sym, path in (
        ("MAP_KANTO", "graphics/region_map/kanto.bin.lz"),
        ("MAP_SEVII_123", "graphics/region_map/sevii_123.bin.lz"),
        ("MAP_SEVII_45", "graphics/region_map/sevii_45.bin.lz"),
        ("MAP_SEVII_67", "graphics/region_map/sevii_67.bin.lz"),
    ):
        out[sym] = _render_region_map(rm_tiles, rm_pal, read_plain(path))

    for sym, stem in (("HEAD_RED", "player_icon_red"), ("HEAD_LEAF", "player_icon_leaf")):
        ht = read_plain(f"graphics/region_map/{stem}.4bpp.lz")
        hp = _pal16(read_plain(f"graphics/region_map/{stem}.gbapal"))
        out[sym] = (16, 16, _decode_4bpp_sheet(ht, hp, 16, 0, 0, 16, 16))

    badge_tiles = read_plain("graphics/trainer_card/badges.4bpp.lz")
    badge_pal = _pal16(read_plain("graphics/trainer_card/badges.gbapal"))
    for i in range(8):
        out[f"BADGE_{i + 1}"] = (16, 16, _decode_4bpp_sheet(badge_tiles, badge_pal, 128, i * 16, 0, 16, 16))

    st_tiles = read_plain("graphics/summary_screen/status_ailment_icons.4bpp.lz")
    st_pal = _pal16(read_plain("graphics/summary_screen/status_ailment_icons.gbapal"))
    for idx, name in enumerate(STATUS):
        out[f"STATUS_{name}"] = (32, 8, _decode_4bpp_sheet(st_tiles, st_pal, 32, 0, idx * 8, 32, 8))

    hold_tiles = read_plain("graphics/party_menu/hold_icons.4bpp")
    hold_pal = _pal16(read_plain("graphics/party_menu/hold_icons.gbapal"))
    out["HOLD_ITEM"] = (8, 8, _decode_4bpp_sheet(hold_tiles, hold_pal, 8, 0, 0, 8, 8))
    out["HOLD_MAIL"] = (8, 8, _decode_4bpp_sheet(hold_tiles, hold_pal, 8, 0, 8, 8, 8))

    type_tiles = read_plain("graphics/interface/menu_info.4bpp")
    type_pal = _pal16(read_plain("graphics/interface/pokemon_types.gbapal"))
    for sym, off in TYPE_ICON_ENTRIES:
        tx = (off % 16) * 8
        ty = (off // 16) * 8
        out[sym] = (32, 12, _decode_4bpp_sheet(type_tiles, type_pal, 128, tx, ty, 32, 12))

    hb_tiles = read_plain("graphics/battle_interface/healthbox_elements.4bpp")
    hb_pal = _pal16(read_plain("graphics/battle_interface/healthbar.gbapal"))
    for sym, tile_idx in (
        ("BATTLE_BALL_OK", 66),
        ("BATTLE_BALL_EMPTY", 67),
        ("BATTLE_BALL_STATUS", 68),
        ("BATTLE_BALL_FAINTED", 69),
        ("BATTLE_CAUGHT", 70),
    ):
        tx = (tile_idx % 40) * 8
        ty = (tile_idx // 40) * 8
        out[sym] = (8, 8, _decode_4bpp_sheet(hb_tiles, hb_pal, 320, tx, ty, 8, 8))

    return out


def rebuild_ui_atlas(
    clean_atlas: bytes,
    get_asset: Callable[[str], bytes],
    expected_crc32: int | None = None,
) -> bytes:
    """Populate the 67 GBA sprites into `ui_atlas_clean.bin` and verify exact CRC-32."""
    tw, _th, pixels_at, rects = _parse_header(clean_atlas)
    sprites = _decode_gba_sprites(get_asset)
    buf = bytearray(clean_atlas)

    for sid, (x, y, w, h) in enumerate(rects):
        name = SPRITE_NAMES[sid]
        if name in CLEAN_PORT_SPRITES:
            continue
        sw, sh, texels = sprites[name]
        if sw != w or sh != h:
            raise RecipeError(f"ui_atlas: sprite {name} size {sw}x{sh} != rect {w}x{h}")
        for row in range(h):
            off = pixels_at + ((y + row) * tw + x) * 2
            struct.pack_into(f"<{w}H", buf, off, *texels[row * w : (row + 1) * w])

    result = bytes(buf)
    if expected_crc32 is not None:
        got = zlib.crc32(result) & 0xFFFFFFFF
        if got != expected_crc32:
            raise RecipeError(f"ui_atlas: rebuilt CRC32 {got:08x} != expected {expected_crc32:08x}")
    return result
