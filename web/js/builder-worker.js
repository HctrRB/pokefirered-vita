/* global importScripts, loadPyodide */
/**
 * Dedicated Web Worker running Pyodide to build `pokefirered.vpk` 100% locally.
 * Validates `FireRedVita-WebPayload.zip` against `web-manifest.json`, prefetches
 * pinned HGSS follower assets concurrently over HTTP/2, and invokes
 * `pokefirered_vita_builder.web.run_web_build` (`ENTRYPOINT` apiVersion 2).
 */

const PYODIDE_INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/";
const PYODIDE_SCRIPT_URL = `${PYODIDE_INDEX_URL}pyodide.js`;
const FOLLOWER_CONCURRENCY = 16;

let pyodidePromise = null;
const followerByteCache = new Map();

function toHex(buffer) {
  const bytes = new Uint8Array(buffer);
  let out = "";
  for (let i = 0; i < bytes.length; i += 1) {
    out += bytes[i].toString(16).padStart(2, "0");
  }
  return out;
}

function postProgress(stage, fraction, message) {
  self.postMessage({
    type: "progress",
    stage,
    fraction: Math.max(0, Math.min(1, fraction)),
    message
  });
}

async function ensurePyodide() {
  if (!pyodidePromise) {
    pyodidePromise = (async () => {
      importScripts(PYODIDE_SCRIPT_URL);
      const pyodide = await loadPyodide({ indexURL: PYODIDE_INDEX_URL });
      await pyodide.loadPackage("lzma");
      return pyodide;
    })();
  }
  return pyodidePromise;
}

async function fetchVerifiedEntry(entry) {
  for (const url of [entry.jsdelivrUrl, entry.rawUrl]) {
    try {
      const resp = await fetch(url, { mode: "cors", credentials: "omit" });
      if (!resp.ok) {
        continue;
      }
      const ab = await resp.arrayBuffer();
      if (ab.byteLength !== entry.size) {
        continue;
      }
      const digest = toHex(await crypto.subtle.digest("SHA-256", ab));
      if (digest === entry.sha256) {
        return new Uint8Array(ab);
      }
    } catch (_err) {
      // Fall through to backup CDN or offline fallback.
    }
  }
  return null;
}

async function prefetchFollowerAssets(entries, onProgress) {
  followerByteCache.clear();
  if (!entries || entries.length === 0) {
    return 0;
  }

  let cursor = 0;
  let completed = 0;
  let downloaded = 0;

  async function workerLoop() {
    while (cursor < entries.length) {
      const idx = cursor;
      cursor += 1;
      const item = entries[idx];
      const verified = await fetchVerifiedEntry(item);
      if (verified) {
        followerByteCache.set(item.jsdelivrUrl, verified);
        downloaded += 1;
      }
      completed += 1;
      if (completed % 12 === 0 || completed === entries.length) {
        onProgress(completed / entries.length, completed, entries.length);
      }
    }
  }

  const workers = [];
  const count = Math.min(FOLLOWER_CONCURRENCY, entries.length);
  for (let i = 0; i < count; i += 1) {
    workers.push(workerLoop());
  }
  await Promise.all(workers);
  return downloaded;
}

async function handleBuild(msg) {
  const { romBytes, payloadBytes, language, fetchFollowers } = msg;
  postProgress("rom", 0.02, "Loading Python WebAssembly runtime…");

  const pyodide = await ensurePyodide();
  postProgress("rom", 0.07, "Verifying release payload archive…");

  try {
    pyodide.FS.mkdirTree("/work");
  } catch (_err) {
    // Directory already exists.
  }

  pyodide.FS.writeFile("/work/FireRedVita-WebPayload.zip", new Uint8Array(payloadBytes));
  pyodide.FS.writeFile("/work/rom.gba", new Uint8Array(romBytes));

  const prepJson = pyodide.runPython(`
import hashlib, json, os, shutil, sys, zipfile

for old in ("/work/python", "/work/web-manifest.json", "/work/pokefirered.vpk"):
    if os.path.isdir(old):
        shutil.rmtree(old, ignore_errors=True)
    elif os.path.exists(old):
        os.remove(old)

with zipfile.ZipFile("/work/FireRedVita-WebPayload.zip", "r") as zf:
    names = set(zf.namelist())
    if "web-manifest.json" not in names:
        raise RuntimeError("FireRedVita-WebPayload.zip does not contain web-manifest.json")
    zf.extract("web-manifest.json", "/work")
    for member in zf.infolist():
        if not member.is_dir() and member.filename.startswith("python/"):
            zf.extract(member, "/work")

if "/work/python" in sys.path:
    sys.path.remove("/work/python")
sys.path.insert(0, "/work/python")

for mod_name in [k for k in list(sys.modules) if k == "pokefirered_vita_builder" or k.startswith("pokefirered_vita_builder.")]:
    del sys.modules[mod_name]

from pokefirered_vita_builder import followers, webmanifest

manifest = webmanifest.validate(json.loads(open("/work/web-manifest.json", encoding="utf-8").read()))

with zipfile.ZipFile("/work/FireRedVita-WebPayload.zip", "r") as zf:
    for item in manifest["files"]:
        raw = zf.read(item["path"])
        if len(raw) != item["size"] or hashlib.sha256(raw).hexdigest() != item["sha256"]:
            raise RuntimeError(f"Payload integrity check failed on {item['path']}")

sources = followers.load_sources()
lang_code = (${JSON.stringify(language || "en")}).split("_")[0]
needed = [next(f for f in sources["files"] if f["path"].endswith("tp_param.csv"))]
needed.extend(followers.sprite_files(sources))
needed.extend(followers.text_files(sources, (lang_code,)))

entries_out = []
for e in needed:
    src = sources["sources"][e["source"]]
    entries_out.append({
        "jsdelivrUrl": followers.HOSTS[1].format(repo=src["repo"], commit=src["commit"], path=e["path"]),
        "rawUrl": followers.HOSTS[0].format(repo=src["repo"], commit=src["commit"], path=e["path"]),
        "sha256": e["sha256"],
        "size": e["size"],
    })

json.dumps({
    "entrypoint": manifest["entrypoint"],
    "followerEntries": entries_out,
})
`);

  const prep = JSON.parse(prepJson);
  let prefetchedCount = 0;
  const baseFrac = fetchFollowers ? 0.34 : 0.1;

  if (fetchFollowers) {
    postProgress("scenery", 0.09, `Downloading follower assets (0/${prep.followerEntries.length})…`);
    prefetchedCount = await prefetchFollowerAssets(prep.followerEntries, (ratio, done, total) => {
      postProgress(
        "scenery",
        0.09 + ratio * 0.24,
        `Downloading follower assets (${done}/${total})…`
      );
    });
  } else {
    followerByteCache.clear();
  }

  pyodide.globals.set("_js_progress", (stage, frac, message) => {
    const scaled = baseFrac + (1 - baseFrac) * Number(frac || 0);
    postProgress(String(stage || "data"), scaled, String(message || ""));
  });

  pyodide.globals.set("_js_pop_follower", (url) => {
    const key = String(url);
    const hit = followerByteCache.get(key);
    if (!hit) {
      return null;
    }
    followerByteCache.delete(key);
    return hit;
  });

  pyodide.globals.set("_js_allow_sync_xhr", Boolean(fetchFollowers && prefetchedCount > 0));

  const rawResponse = pyodide.runPython(`
import importlib
from pokefirered_vita_builder import followers

_orig_xhr_fetch = followers.xhr_fetch

def _fast_worker_fetch(url: str) -> bytes:
    cached = _js_pop_follower(url)
    if cached is not None:
        return cached.to_bytes() if hasattr(cached, "to_bytes") else bytes(cached.to_py())
    if not _js_allow_sync_xhr:
        raise OSError("Follower CDN unreachable")
    return _orig_xhr_fetch(url)

followers.xhr_fetch = _fast_worker_fetch

mod = importlib.import_module(${JSON.stringify(prep.entrypoint.module)})
fn = getattr(mod, ${JSON.stringify(prep.entrypoint.function)})
fn(
    "/work/rom.gba",
    "/work/FireRedVita-WebPayload.zip",
    "/work/pokefirered.vpk",
    progress_callback=_js_progress,
    manifest_path="/work/web-manifest.json",
    language=${JSON.stringify(language || null)},
    fetch_followers=${fetchFollowers ? "True" : "False"},
)
`);

  followerByteCache.clear();
  const parsed = JSON.parse(rawResponse);

  if (!parsed.ok) {
    cleanupWorkDir(pyodide);
    self.postMessage({
      type: "error",
      error: parsed.error || {
        code: "internal_error",
        message: "The builder returned an unknown error.",
        hint: ""
      }
    });
    return;
  }

  const vpkUint8 = pyodide.FS.readFile("/work/pokefirered.vpk");
  const vpkCopy = vpkUint8.slice();
  const vpkSha256 = toHex(await crypto.subtle.digest("SHA-256", vpkCopy));
  cleanupWorkDir(pyodide);

  self.postMessage(
    {
      type: "done",
      result: {
        ...parsed.result,
        vpkSha256
      },
      vpkBuffer: vpkCopy.buffer
    },
    [vpkCopy.buffer]
  );
}

function cleanupWorkDir(pyodide) {
  try {
    pyodide.runPython(`
import os, shutil
for p in ("/work/rom.gba", "/work/FireRedVita-WebPayload.zip", "/work/pokefirered.vpk", "/work/web-manifest.json"):
    if os.path.exists(p):
        os.remove(p)
if os.path.isdir("/work/python"):
    shutil.rmtree("/work/python", ignore_errors=True)
`);
  } catch (_err) {
    // Best-effort memory cleanup.
  }
}

self.addEventListener("message", async (event) => {
  const data = event.data;
  if (!data || data.type !== "build") {
    return;
  }
  try {
    await handleBuild(data);
  } catch (err) {
    followerByteCache.clear();
    self.postMessage({
      type: "error",
      error: {
        code: "worker_exception",
        message: err && err.message ? err.message : String(err),
        hint: "Verify network access for Pyodide WASM and reload the page."
      }
    });
  }
});
