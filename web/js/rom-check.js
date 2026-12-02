/**
 * Fast client-side Pokémon FireRed GBA ROM validator (.gba / .zip).
 * Matches builder/pokefirered_vita_builder/rom.py byte-for-byte (including
 * 0xFF normalization of trimmed dumps) using native Web Crypto SHA-1.
 */

export const ROM_SIZE = 16 * 1024 * 1024;

export const ROM_PROFILES = Object.freeze({
  BPRE: "dd5945db9b930750cb39d00c84da8571feebf417",
  BPRS: "ab8f6bfe0ccdaf41188cd015c8c74c314d02296a"
});

export const KNOWN_CODES = Object.freeze({
  BPRE: "Pokémon FireRed (USA, Europe) (Rev 1)",
  BPRJ: "Pokémon FireRed (Japan)",
  BPRS: "Pokémon Edición Rojo Fuego (Spain)",
  BPRD: "Pokémon FireRed (Germany)",
  BPRF: "Pokémon FireRed (France)",
  BPRI: "Pokémon FireRed (Italy)",
  BPGE: "Pokémon LeafGreen",
  BPGJ: "Pokémon LeafGreen (Japan)",
  BPGS: "Pokémon LeafGreen (Spain)",
  BPGD: "Pokémon LeafGreen (Germany)",
  BPGF: "Pokémon LeafGreen (France)",
  BPGI: "Pokémon LeafGreen (Italy)",
  BPEE: "Pokémon Emerald (USA, Europe)",
  BPEJ: "Pokémon Emerald (Japan)",
  BPES: "Pokémon Edición Esmeralda (Spain)",
  AXVE: "Pokémon Ruby",
  AXPE: "Pokémon Sapphire"
});

const ZIP_EOCD_SIG = 0x06054b50;
const ZIP_CEN_SIG = 0x02014b50;
const ZIP_LOC_SIG = 0x04034b50;

function toHex(buffer) {
  const bytes = new Uint8Array(buffer);
  let out = "";
  for (let i = 0; i < bytes.length; i += 1) {
    out += bytes[i].toString(16).padStart(2, "0");
  }
  return out;
}

function readAscii(bytes, start, end) {
  let out = "";
  for (let i = start; i < end && i < bytes.length; i += 1) {
    const b = bytes[i];
    if (b === 0) {
      break;
    }
    out += b >= 0x20 && b <= 0x7e ? String.fromCharCode(b) : "?";
  }
  return out;
}

async function inflateRaw(compressed) {
  if (typeof DecompressionStream === "undefined") {
    throw new Error("DecompressionStream unavailable in this browser.");
  }
  const ds = new DecompressionStream("deflate-raw");
  const writer = ds.writable.getWriter();
  writer.write(compressed);
  writer.close();
  const res = new Response(ds.readable);
  const ab = await res.arrayBuffer();
  return new Uint8Array(ab);
}

async function extractSingleEntry(zipBytes, entryName = null) {
  const view = new DataView(zipBytes.buffer, zipBytes.byteOffset, zipBytes.byteLength);
  const minEocd = zipBytes.byteLength - 22;
  const maxCommentScan = Math.max(0, zipBytes.byteLength - 65557);
  let eocdOffset = -1;
  for (let pos = minEocd; pos >= maxCommentScan; pos -= 1) {
    if (view.getUint32(pos, true) === ZIP_EOCD_SIG) {
      eocdOffset = pos;
      break;
    }
  }
  if (eocdOffset < 0) {
    return {
      ok: false,
      code: "rom_unreadable",
      message: "The ZIP archive could not be read.",
      hint: "Extract the .gba file and drop it directly."
    };
  }

  const totalEntries = view.getUint16(eocdOffset + 10, true);
  const cdOffset = view.getUint32(eocdOffset + 16, true);
  const decoder = new TextDecoder("utf-8");
  const candidates = [];

  let cursor = cdOffset;
  for (let i = 0; i < totalEntries && cursor + 46 <= zipBytes.byteLength; i += 1) {
    if (view.getUint32(cursor, true) !== ZIP_CEN_SIG) {
      break;
    }
    const method = view.getUint16(cursor + 10, true);
    const compSize = view.getUint32(cursor + 20, true);
    const uncompSize = view.getUint32(cursor + 24, true);
    const nameLen = view.getUint16(cursor + 28, true);
    const extraLen = view.getUint16(cursor + 30, true);
    const commentLen = view.getUint16(cursor + 32, true);
    const localOff = view.getUint32(cursor + 42, true);
    const name = decoder.decode(zipBytes.subarray(cursor + 46, cursor + 46 + nameLen));
    const lower = name.toLowerCase();
    if (
      entryName
        ? name === entryName
        : !name.endsWith("/") && (lower.endsWith(".gba") || lower.endsWith(".agb") || lower.endsWith(".bin"))
    ) {
      candidates.push({ name, method, compSize, uncompSize, localOff });
    }
    cursor += 46 + nameLen + extraLen + commentLen;
  }

  if (candidates.length !== 1) {
    return {
      ok: false,
      code: "rom_zip_contents",
      message: entryName
        ? `The ZIP archive must contain ${entryName}.`
        : "The ZIP file must contain exactly one .gba file.",
      hint: `Found ${candidates.length} matching candidate(s) inside the archive.`
    };
  }

  const target = candidates[0];
  if (!entryName && target.uncompSize > ROM_SIZE) {
    return {
      ok: false,
      code: "rom_too_large",
      message: "This file is larger than a 16 MB GBA cartridge.",
      hint: "Select a clean Pokémon FireRed .gba dump."
    };
  }

  if (target.localOff + 30 > zipBytes.byteLength || view.getUint32(target.localOff, true) !== ZIP_LOC_SIG) {
    return {
      ok: false,
      code: "rom_unreadable",
      message: "Corrupted local header in ZIP archive.",
      hint: ""
    };
  }

  const locNameLen = view.getUint16(target.localOff + 26, true);
  const locExtraLen = view.getUint16(target.localOff + 28, true);
  const dataStart = target.localOff + 30 + locNameLen + locExtraLen;
  const slice = zipBytes.subarray(dataStart, dataStart + target.compSize);

  if (target.method === 0) {
    return { ok: true, bytes: slice };
  }
  if (target.method === 8) {
    const inflated = await inflateRaw(slice);
    return { ok: true, bytes: inflated };
  }
  return {
    ok: false,
    code: "rom_unreadable",
    message: `Unsupported ZIP compression method (${target.method}).`,
    hint: "Unzip the .gba file first and drop it directly."
  };
}

export async function readPayloadManifest(buffer) {
  const entry = await extractSingleEntry(new Uint8Array(buffer), "web-manifest.json");
  if (!entry.ok) {
    throw new Error("Missing or unreadable web-manifest.json inside FireRedVita-WebPayload.zip.");
  }
  const manifest = JSON.parse(new TextDecoder().decode(entry.bytes));
  if (!manifest || manifest.kind !== "fireredvita-web-payload") {
    throw new Error("Invalid FireRed Vita web payload manifest.");
  }
  return manifest;
}

export async function inspectRomFile(file, allowedSha1s = null) {
  const rawBuffer = await file.arrayBuffer();
  const rawBytes = new Uint8Array(rawBuffer);
  const isZip = file.name.toLowerCase().endsWith(".zip");

  let romBytes = rawBytes;
  if (isZip) {
    const unzipped = await extractSingleEntry(rawBytes);
    if (!unzipped.ok) {
      return unzipped;
    }
    romBytes = unzipped.bytes;
  }

  if (romBytes.byteLength > ROM_SIZE) {
    return {
      ok: false,
      code: "rom_too_large",
      message: "This file is larger than a 16 MB GBA cartridge.",
      hint: "Only unmodified Pokémon FireRed (BPRE v1.1 / BPRS) dumps are supported."
    };
  }

  let normalized = romBytes;
  if (romBytes.byteLength < ROM_SIZE) {
    normalized = new Uint8Array(ROM_SIZE);
    normalized.set(romBytes, 0);
    normalized.fill(0xff, romBytes.byteLength);
  }

  const title = normalized.byteLength >= 0xc0 ? readAscii(normalized, 0xa0, 0xac) : "";
  const code = normalized.byteLength >= 0xc0 ? readAscii(normalized, 0xac, 0xb0) : "";
  const digest = await crypto.subtle.digest("SHA-1", normalized);
  const sha1 = toHex(digest);

  const allowed = allowedSha1s && allowedSha1s.length > 0 ? allowedSha1s : Object.values(ROM_PROFILES);
  if (!allowed.includes(sha1)) {
    const supportedCodes = Object.entries(ROM_PROFILES)
      .filter(([, h]) => allowed.includes(h))
      .map(([c]) => c);
    const expectedNames = supportedCodes.map((c) => KNOWN_CODES[c] || c).join(" or ");
    const knownName = KNOWN_CODES[code];

    if (knownName && !supportedCodes.includes(code)) {
      return {
        ok: false,
        code: "rom_wrong_game",
        message: `Detected ${knownName} (${code}). Only ${expectedNames} is supported.`,
        hint: `SHA-1: ${sha1}`
      };
    }
    if (supportedCodes.includes(code)) {
      return {
        ok: false,
        code: "rom_modified",
        message: `This is a ${knownName} (${code}) cartridge, but it is not a supported clean revision.`,
        hint: `Expected clean SHA-1 ${ROM_PROFILES[code]} (got ${sha1}). ROM hacks, v1.0 dumps, and bad dumps are not supported.`
      };
    }
    return {
      ok: false,
      code: "rom_unsupported",
      message: "This file is not a supported Pokémon FireRed GBA ROM.",
      hint: `Expected ${expectedNames}. Got SHA-1 ${sha1}.`
    };
  }

  const language = code === "BPRS" ? "es" : "en";
  return {
    ok: true,
    code,
    title,
    sha1,
    language,
    name: KNOWN_CODES[code] || title || code,
    normalizedBytes: normalized
  };
}
