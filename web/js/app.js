/**
 * Main UI controller for the Pokémon FireRed Vita / Rojo Fuego Vita landing page
 * and browser-based VPK generator.
 */

import { applyLanguage, detectInitialLang, t } from "./i18n.js?v=20261202";
import { inspectRomFile, readPayloadManifest } from "./rom-check.js?v=20261202";

const DEFAULT_MANIFEST_URL = "./web-manifest.json";
const DEFAULT_PAYLOAD_URL = "./FireRedVita-WebPayload.zip";
const GITHUB_RELEASES_BASE = "https://github.com/HctrRB/pokefirered-vita/releases";
const GITHUB_LATEST_API = "https://api.github.com/repos/HctrRB/pokefirered-vita/releases/latest";
const GITHUB_RELEASES_API = "https://api.github.com/repos/HctrRB/pokefirered-vita/releases?per_page=10";
const STAGE_ORDER = Object.freeze(["rom", "data", "scenery", "verify"]);
const HERO_PREVIEW_MODES = Object.freeze({
  hd2d: {
    webp: "assets/web/captures/01-mode-3d-hd2d.webp",
    jpg: "assets/web/captures/01-mode-3d-hd2d.jpg",
    capKey: "gal_cap_1"
  },
  voxel: {
    webp: "assets/web/captures/02-mode-3d-normal.webp",
    jpg: "assets/web/captures/02-mode-3d-normal.jpg",
    capKey: "gal_cap_2"
  },
  classic: {
    webp: "assets/web/captures/03-mode-2d-classic.webp",
    jpg: "assets/web/captures/03-mode-2d-classic.jpg",
    capKey: "gal_cap_3"
  },
  ui: {
    webp: "assets/web/captures/07-ui-hub-route1.webp",
    jpg: "assets/web/captures/07-ui-hub-route1.jpg",
    capKey: "gal_cap_7"
  }
});

const state = {
  lang: "en",
  manifest: null,
  releaseVersion: null,
  releaseUrl: null,
  payloadBuffer: null,
  payloadSourceLabel: null,
  payloadReady: false,
  romInfo: null,
  building: false,
  worker: null,
  builtBlobUrl: null,
  builtFilename: "pokefirered.vpk",
  galleryFilter: "all",
  lightboxIndex: -1,
  heroMode: "hd2d"
};

const els = {
  navToggle: document.getElementById("nav-toggle"),
  mobileDrawer: document.getElementById("mobile-nav-drawer"),
  heroPreviewWebp: document.getElementById("hero-preview-webp"),
  heroPreviewImg: document.getElementById("hero-preview-img"),
  heroShowcaseCaption: document.getElementById("hero-showcase-caption"),
  releaseVersionBadge: document.getElementById("release-version-badge"),
  releaseSyncNote: document.getElementById("release-sync-note"),
  releaseLinkBtn: document.getElementById("release-link-btn"),
  payloadDot: document.getElementById("payload-dot"),
  payloadText: document.getElementById("payload-status-text"),
  payloadBtn: document.getElementById("payload-load-btn"),
  payloadInput: document.getElementById("payload-file-input"),
  dropzone: document.getElementById("rom-dropzone"),
  romInput: document.getElementById("rom-file-input"),
  romDetected: document.getElementById("rom-detected"),
  romDetectedCode: document.getElementById("rom-detected-code"),
  romDetectedLang: document.getElementById("rom-detected-lang"),
  romDetectedSha: document.getElementById("rom-detected-sha"),
  errorBox: document.getElementById("builder-error"),
  errorTitle: document.getElementById("builder-error-title"),
  errorMsg: document.getElementById("builder-error-msg"),
  errorHint: document.getElementById("builder-error-hint"),
  optFollowers: document.getElementById("opt-followers"),
  buildBtn: document.getElementById("btn-build"),
  downloadBtn: document.getElementById("btn-download-again"),
  progressPanel: document.getElementById("progress-panel"),
  progressLabel: document.getElementById("progress-label"),
  progressPct: document.getElementById("progress-pct"),
  progressFill: document.getElementById("progress-fill"),
  resultPanel: document.getElementById("result-panel"),
  statSize: document.getElementById("stat-size"),
  statLang: document.getElementById("stat-lang"),
  statAbi: document.getElementById("stat-abi"),
  statEntries: document.getElementById("stat-entries"),
  statFollowers: document.getElementById("stat-followers"),
  lightbox: document.getElementById("capture-lightbox"),
  lightboxImg: document.getElementById("lightbox-img"),
  lightboxCaption: document.getElementById("lightbox-caption"),
  lightboxPrev: document.getElementById("lightbox-prev"),
  lightboxNext: document.getElementById("lightbox-next"),
  lightboxClose: document.getElementById("lightbox-close")
};

function formatMiB(bytes) {
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function clearError() {
  els.errorBox.hidden = true;
  els.errorTitle.textContent = "";
  els.errorMsg.textContent = "";
  els.errorHint.textContent = "";
  els.errorHint.hidden = true;
}

function showError(titleKey, message, hint = "") {
  els.errorBox.hidden = false;
  els.errorTitle.textContent = t(state.lang, titleKey);
  els.errorMsg.textContent = message;
  if (hint) {
    els.errorHint.textContent = hint;
    els.errorHint.hidden = false;
  } else {
    els.errorHint.textContent = "";
    els.errorHint.hidden = true;
  }
}

function allowedSha1sFromManifest(manifest) {
  if (!manifest) {
    return null;
  }
  const out = [];
  if (Array.isArray(manifest.supportedRoms)) {
    for (const r of manifest.supportedRoms) {
      if (r && r.sha1) {
        out.push(r.sha1);
      }
    }
  }
  if (Array.isArray(manifest.variants)) {
    for (const v of manifest.variants) {
      if (v && v.rom && v.rom.sha1) {
        out.push(v.rom.sha1);
      }
    }
  }
  return out.length > 0 ? out : null;
}

function releaseTagUrl(version) {
  if (typeof version === "string") {
    const clean = version.trim();
    if (/^[0-9A-Za-z._-]+$/.test(clean)) {
      return `${GITHUB_RELEASES_BASE}/tag/${encodeURIComponent(clean)}`;
    }
  }
  return `${GITHUB_RELEASES_BASE}/latest`;
}

function refreshReleasePanel() {
  if (!els.releaseVersionBadge || !els.releaseLinkBtn) {
    return;
  }
  const version = state.releaseVersion || (state.manifest && state.manifest.version) || null;
  els.releaseVersionBadge.textContent = version || "—";
  els.releaseLinkBtn.setAttribute("href", state.releaseUrl || releaseTagUrl(version));
  if (els.releaseSyncNote) {
    els.releaseSyncNote.textContent = t(state.lang, version ? "release_synced" : "release_syncing");
  }
}

async function probeLatestGitHubRelease() {
  const headers = { Accept: "application/vnd.github+json" };
  try {
    let data = null;
    const resp = await fetch(GITHUB_LATEST_API, { headers, cache: "no-cache" });
    if (resp.ok) {
      data = await resp.json();
    } else {
      const listResp = await fetch(GITHUB_RELEASES_API, { headers, cache: "no-cache" });
      if (listResp.ok) {
        const list = await listResp.json();
        if (Array.isArray(list)) {
          data =
            list.find((r) => r && !r.draft && !r.prerelease && r.target_commitish === "main") ||
            list.find((r) => r && !r.draft) ||
            null;
        }
      }
    }
    if (data && typeof data.tag_name === "string" && data.tag_name.trim()) {
      state.releaseVersion = data.tag_name.trim();
      state.releaseUrl =
        typeof data.html_url === "string" && data.html_url.startsWith("https://github.com/")
          ? data.html_url
          : releaseTagUrl(state.releaseVersion);
      refreshReleasePanel();
    }
  } catch (_err) {
    // Keep fallback releases/latest link when offline or rate-limited.
  }
}

function refreshPayloadBar() {
  if (state.payloadBuffer && state.payloadSourceLabel) {
    els.payloadDot.className = "status-dot";
    els.payloadText.textContent = t(state.lang, "payload_custom", { name: state.payloadSourceLabel });
  } else if (state.manifest) {
    els.payloadDot.className = "status-dot";
    els.payloadText.textContent = t(state.lang, "payload_ready", { version: state.manifest.version });
  } else if (state.payloadReady === false) {
    els.payloadDot.className = "status-dot offline";
    els.payloadText.textContent = t(state.lang, "payload_missing");
  } else {
    els.payloadDot.className = "status-dot pending";
    els.payloadText.textContent = t(state.lang, "payload_loading");
  }
}

function refreshRomBadge() {
  if (!state.romInfo) {
    els.romDetected.hidden = true;
    return;
  }
  els.romDetected.hidden = false;
  els.romDetectedCode.textContent = `${state.romInfo.code} · ${state.romInfo.name}`;
  els.romDetectedLang.textContent =
    state.romInfo.language === "es" ? t(state.lang, "rom_lang_es") : t(state.lang, "rom_lang_en");
  els.romDetectedSha.textContent = `SHA-1 ${state.romInfo.sha1}`;
}

function refreshBuildButton() {
  const hasPayload = Boolean(state.payloadBuffer || state.manifest);
  const canBuild = Boolean(!state.building && state.romInfo && hasPayload);
  els.buildBtn.disabled = !canBuild;
  els.buildBtn.textContent = state.building
    ? t(state.lang, "btn_building")
    : t(state.lang, "btn_build_vpk");
}

function updateStagePills(activeStage, doneAll = false) {
  const activeIdx = STAGE_ORDER.indexOf(activeStage);
  for (let i = 0; i < STAGE_ORDER.length; i += 1) {
    const pill = document.querySelector(`[data-stage-pill="${STAGE_ORDER[i]}"]`);
    if (!pill) {
      continue;
    }
    pill.classList.remove("active", "done");
    if (doneAll || (activeIdx > i && activeIdx !== -1)) {
      pill.classList.add("done");
    } else if (activeIdx === i) {
      pill.classList.add("active");
    }
  }
}

async function probeHostedManifest() {
  try {
    const resp = await fetch(`${DEFAULT_MANIFEST_URL}?ts=${Date.now()}`, { cache: "no-store" });
    if (!resp.ok) {
      state.payloadReady = false;
      refreshPayloadBar();
      refreshBuildButton();
      refreshReleasePanel();
      probeLatestGitHubRelease();
      return;
    }
    const json = await resp.json();
    if (json && json.kind === "fireredvita-web-payload") {
      state.manifest = json;
      state.payloadReady = true;
      if (typeof json.version === "string" && json.version.trim()) {
        state.releaseVersion = json.version.trim();
        state.releaseUrl = releaseTagUrl(state.releaseVersion);
      }
    } else {
      state.payloadReady = false;
    }
  } catch (_err) {
    state.payloadReady = false;
  }
  refreshPayloadBar();
  refreshBuildButton();
  refreshReleasePanel();
  probeLatestGitHubRelease();
}

async function handlePayloadFile(file) {
  if (!file) {
    return;
  }
  clearError();
  try {
    const ab = await file.arrayBuffer();
    const manifest = await readPayloadManifest(ab);
    state.payloadBuffer = ab;
    state.manifest = manifest;
    state.payloadSourceLabel = file.name;
    state.payloadReady = true;
    if (typeof manifest.version === "string" && manifest.version.trim() && !state.releaseVersion) {
      state.releaseVersion = manifest.version.trim();
      state.releaseUrl = releaseTagUrl(state.releaseVersion);
    }
    const allowed = allowedSha1sFromManifest(manifest);
    if (state.romInfo && allowed && !allowed.includes(state.romInfo.sha1)) {
      state.romInfo = null;
      els.dropzone.classList.remove("valid");
      refreshRomBadge();
    }
  } catch (err) {
    showError("err_build_failed_title", err instanceof Error ? err.message : String(err));
  }
  refreshReleasePanel();
  refreshPayloadBar();
  refreshBuildButton();
}

async function handleRomSelection(file) {
  if (!file || state.building) {
    return;
  }
  clearError();
  els.resultPanel.hidden = true;

  const check = await inspectRomFile(file, allowedSha1sFromManifest(state.manifest));
  if (!check.ok) {
    state.romInfo = null;
    els.dropzone.classList.remove("valid");
    els.dropzone.classList.add("invalid");
    refreshRomBadge();
    refreshBuildButton();

    const titleKey =
      check.code === "rom_wrong_game"
        ? "err_rom_wrong_game_title"
        : check.code === "rom_modified"
          ? "err_rom_modified_title"
          : "err_rom_generic_title";
    showError(titleKey, check.message, check.hint || "");
    return;
  }

  state.romInfo = check;
  els.dropzone.classList.remove("invalid");
  els.dropzone.classList.add("valid");
  refreshRomBadge();
  refreshBuildButton();
}

async function fetchPayloadBufferIfNeeded() {
  if (state.payloadBuffer) {
    if (!state.manifest) {
      state.manifest = await readPayloadManifest(state.payloadBuffer);
    }
    return state.payloadBuffer.slice(0);
  }
  els.progressLabel.textContent = "Downloading FireRedVita-WebPayload.zip…";
  const versionTag =
    (state.manifest && state.manifest.version) || state.releaseVersion || "";
  const query = versionTag ? `?v=${encodeURIComponent(versionTag)}` : `?ts=${Date.now()}`;
  const resp = await fetch(`${DEFAULT_PAYLOAD_URL}${query}`, { cache: "no-store" });
  if (!resp.ok) {
    throw new Error(`Could not fetch ${DEFAULT_PAYLOAD_URL} (HTTP ${resp.status}).`);
  }
  const ab = await resp.arrayBuffer();
  state.manifest = await readPayloadManifest(ab);
  state.payloadBuffer = ab;
  return ab.slice(0);
}

function triggerBlobDownload(blobUrl, filename) {
  const link = document.createElement("a");
  link.href = blobUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
}

function getWorker() {
  if (!state.worker) {
    state.worker = new Worker("js/builder-worker.js?v=20261202");
  }
  return state.worker;
}

function trackAnalyticsEvent(eventName, data) {
  try {
    if (window.umami && typeof window.umami.track === "function") {
      window.umami.track(eventName, data);
    }
  } catch (_err) {
    // Ignore blocked or unavailable analytics scripts.
  }
}

async function startBuild() {
  if (state.building || !state.romInfo) {
    return;
  }
  clearError();
  els.resultPanel.hidden = true;
  els.downloadBtn.hidden = true;
  if (state.builtBlobUrl) {
    URL.revokeObjectURL(state.builtBlobUrl);
    state.builtBlobUrl = null;
  }

  state.building = true;
  refreshBuildButton();
  els.progressPanel.hidden = false;
  els.progressFill.style.width = "1%";
  els.progressPct.textContent = "1%";
  updateStagePills("rom", false);

  let payloadCopy;
  try {
    payloadCopy = await fetchPayloadBufferIfNeeded();
  } catch (err) {
    state.building = false;
    els.progressPanel.hidden = true;
    refreshBuildButton();
    showError(
      "err_build_failed_title",
      err && err.message ? err.message : String(err),
      t(state.lang, "payload_missing")
    );
    return;
  }

  const romCopy = state.romInfo.normalizedBytes.slice().buffer;
  const worker = getWorker();

  worker.onmessage = (event) => {
    const msg = event.data;
    if (!msg) {
      return;
    }
    if (msg.type === "progress") {
      const pct = Math.round(msg.fraction * 100);
      els.progressFill.style.width = `${pct}%`;
      els.progressPct.textContent = `${pct}%`;
      els.progressLabel.textContent = msg.message || "";
      updateStagePills(msg.stage || "data", false);
      return;
    }
    if (msg.type === "error") {
      state.building = false;
      refreshBuildButton();
      const err = msg.error || {};
      trackAnalyticsEvent("vpk_build_error", { code: err.code || "unknown" });
      showError("err_build_failed_title", err.message || "Build failed.", err.hint || "");
      return;
    }
    if (msg.type === "done") {
      state.building = false;
      refreshBuildButton();
      els.progressFill.style.width = "100%";
      els.progressPct.textContent = "100%";
      updateStagePills("verify", true);

      const res = msg.result;
      const blob = new Blob([msg.vpkBuffer], { type: "application/octet-stream" });
      state.builtBlobUrl = URL.createObjectURL(blob);
      state.builtFilename = "pokefirered.vpk";

      els.statSize.textContent = formatMiB(res.vpkBytes);
      els.statLang.textContent = (res.language || state.romInfo.language).toUpperCase();
      els.statAbi.textContent = res.abi;
      els.statEntries.textContent = String(res.entries);
      if (res.followers && res.followers.sprites > 0) {
        els.statFollowers.textContent = t(state.lang, "stat_followers_included", {
          count: res.followers.sprites
        });
      } else {
        els.statFollowers.textContent = t(state.lang, "stat_followers_skipped");
      }

      els.resultPanel.hidden = false;
      els.downloadBtn.hidden = false;
      trackAnalyticsEvent("vpk_built", {
        language: (res.language || state.romInfo.language || "en").toUpperCase(),
        followers: Boolean(res.followers && res.followers.sprites > 0),
        version: (state.manifest && state.manifest.version) || "custom"
      });
      triggerBlobDownload(state.builtBlobUrl, state.builtFilename);
    }
  };

  worker.onerror = (err) => {
    state.building = false;
    refreshBuildButton();
    showError(
      "err_build_failed_title",
      err && err.message ? err.message : "Unhandled worker failure.",
      ""
    );
  };

  trackAnalyticsEvent("vpk_build_start", {
    language: (state.romInfo.language || "en").toUpperCase(),
    followers: Boolean(els.optFollowers.checked)
  });

  worker.postMessage(
    {
      type: "build",
      romBytes: romCopy,
      payloadBytes: payloadCopy,
      language: state.romInfo.language,
      fetchFollowers: Boolean(els.optFollowers.checked)
    },
    [romCopy, payloadCopy]
  );
}

function visibleCaptureFigures() {
  return Array.from(document.querySelectorAll(".capture-figure")).filter((fig) => !fig.hidden);
}

function refreshLightboxCaption() {
  if (!els.lightbox || !els.lightbox.open || state.lightboxIndex < 0) {
    return;
  }
  const items = visibleCaptureFigures();
  const fig = items[state.lightboxIndex];
  if (!fig) {
    return;
  }
  const key = fig.getAttribute("data-capture-key") || "";
  const label = key ? t(state.lang, key) : "";
  els.lightboxCaption.textContent = label;
  els.lightboxImg.setAttribute("alt", label);
}

function showLightboxAt(index) {
  const items = visibleCaptureFigures();
  if (!els.lightbox || items.length === 0) {
    return;
  }
  const wrapped = ((index % items.length) + items.length) % items.length;
  state.lightboxIndex = wrapped;
  const fig = items[wrapped];
  const src = fig.getAttribute("data-capture-full") || "";
  els.lightboxImg.setAttribute("src", src);
  if (!els.lightbox.open) {
    els.lightbox.showModal();
  }
  refreshLightboxCaption();
}

function bindGalleryEvents() {
  const filterBtns = document.querySelectorAll("[data-gallery-filter]");
  const allFigures = document.querySelectorAll(".capture-figure");

  for (const btn of filterBtns) {
    btn.addEventListener("click", () => {
      const cat = btn.getAttribute("data-gallery-filter") || "all";
      state.galleryFilter = cat;
      for (const b of filterBtns) {
        b.setAttribute("aria-pressed", b === btn ? "true" : "false");
      }
      for (const fig of allFigures) {
        const figCat = fig.getAttribute("data-capture-cat");
        fig.hidden = cat !== "all" && figCat !== cat;
      }
    });
  }

  for (const fig of allFigures) {
    const openThis = () => {
      const items = visibleCaptureFigures();
      const idx = items.indexOf(fig);
      if (idx !== -1) {
        showLightboxAt(idx);
      }
    };
    fig.addEventListener("click", openThis);
    fig.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        openThis();
      }
    });
  }

  if (els.lightbox) {
    els.lightboxPrev.addEventListener("click", () => showLightboxAt(state.lightboxIndex - 1));
    els.lightboxNext.addEventListener("click", () => showLightboxAt(state.lightboxIndex + 1));
    els.lightboxClose.addEventListener("click", () => els.lightbox.close());
    els.lightbox.addEventListener("click", (ev) => {
      if (ev.target === els.lightbox) {
        els.lightbox.close();
      }
    });
    els.lightbox.addEventListener("keydown", (ev) => {
      if (ev.key === "ArrowLeft") {
        ev.preventDefault();
        showLightboxAt(state.lightboxIndex - 1);
      } else if (ev.key === "ArrowRight") {
        ev.preventDefault();
        showLightboxAt(state.lightboxIndex + 1);
      }
    });
  }
}

function refreshHeroShowcase() {
  const spec = HERO_PREVIEW_MODES[state.heroMode] || HERO_PREVIEW_MODES.hd2d;
  if (els.heroPreviewWebp) {
    els.heroPreviewWebp.setAttribute("srcset", spec.webp);
  }
  const label = t(state.lang, spec.capKey);
  if (els.heroPreviewImg) {
    els.heroPreviewImg.setAttribute("src", spec.jpg);
    els.heroPreviewImg.setAttribute("alt", label);
  }
  if (els.heroShowcaseCaption) {
    els.heroShowcaseCaption.setAttribute("data-i18n", spec.capKey);
    els.heroShowcaseCaption.textContent = label;
  }
  for (const tab of document.querySelectorAll("[data-hero-mode]")) {
    const isSelected = tab.getAttribute("data-hero-mode") === state.heroMode;
    tab.setAttribute("aria-selected", isSelected ? "true" : "false");
  }
}

function bindHeroShowcaseEvents() {
  for (const tab of document.querySelectorAll("[data-hero-mode]")) {
    tab.addEventListener("click", () => {
      const mode = tab.getAttribute("data-hero-mode");
      if (mode && HERO_PREVIEW_MODES[mode]) {
        state.heroMode = mode;
        refreshHeroShowcase();
      }
    });
  }
}

function setMobileDrawerOpen(isOpen) {
  if (!els.navToggle || !els.mobileDrawer) {
    return;
  }
  els.mobileDrawer.hidden = !isOpen;
  els.navToggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
  els.navToggle.setAttribute(
    "aria-label",
    t(state.lang, isOpen ? "nav_menu_close" : "nav_menu_open")
  );
}

function bindNavDrawerEvents() {
  if (!els.navToggle || !els.mobileDrawer) {
    return;
  }
  els.navToggle.addEventListener("click", () => {
    const nextOpen = els.mobileDrawer.hidden;
    setMobileDrawerOpen(nextOpen);
  });
  for (const link of els.mobileDrawer.querySelectorAll("[data-drawer-link]")) {
    link.addEventListener("click", () => setMobileDrawerOpen(false));
  }
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !els.mobileDrawer.hidden) {
      setMobileDrawerOpen(false);
    }
  });
  window.addEventListener("resize", () => {
    if (window.innerWidth > 1140 && !els.mobileDrawer.hidden) {
      setMobileDrawerOpen(false);
    }
  });
}

function refreshPortLinks() {
  for (const link of document.querySelectorAll("[data-port-url]")) {
    const baseUrl = link.getAttribute("data-port-url");
    if (!baseUrl) {
      continue;
    }
    const url = new URL(baseUrl);
    url.searchParams.set("lang", state.lang);
    link.setAttribute("href", url.toString());
  }
}

function bindEvents() {
  for (const btn of document.querySelectorAll("[data-lang-btn]")) {
    btn.addEventListener("click", () => {
      const targetLang = btn.getAttribute("data-lang-btn") || "en";
      applyLanguage(targetLang, (nextLang) => {
        state.lang = nextLang;
        refreshPortLinks();
        refreshReleasePanel();
        refreshPayloadBar();
        refreshRomBadge();
        refreshBuildButton();
        refreshLightboxCaption();
        refreshHeroShowcase();
        setMobileDrawerOpen(Boolean(els.mobileDrawer && !els.mobileDrawer.hidden));
      });
    });
  }

  bindNavDrawerEvents();
  bindHeroShowcaseEvents();
  bindGalleryEvents();

  els.payloadBtn.addEventListener("click", () => els.payloadInput.click());
  els.payloadInput.addEventListener("change", (ev) => {
    const file = ev.target.files && ev.target.files[0];
    if (file) {
      handlePayloadFile(file);
    }
  });

  els.dropzone.addEventListener("click", () => {
    if (!state.building) {
      els.romInput.click();
    }
  });
  els.dropzone.addEventListener("keydown", (ev) => {
    if ((ev.key === "Enter" || ev.key === " ") && !state.building) {
      ev.preventDefault();
      els.romInput.click();
    }
  });

  els.romInput.addEventListener("change", (ev) => {
    const file = ev.target.files && ev.target.files[0];
    if (file) {
      handleRomSelection(file);
    }
  });

  els.dropzone.addEventListener("dragover", (ev) => {
    ev.preventDefault();
    if (!state.building) {
      els.dropzone.classList.add("drag-over");
    }
  });
  els.dropzone.addEventListener("dragleave", () => {
    els.dropzone.classList.remove("drag-over");
  });
  els.dropzone.addEventListener("drop", (ev) => {
    ev.preventDefault();
    els.dropzone.classList.remove("drag-over");
    if (state.building) {
      return;
    }
    const file = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
    if (file) {
      handleRomSelection(file);
    }
  });

  els.buildBtn.addEventListener("click", () => startBuild());
  els.downloadBtn.addEventListener("click", () => {
    if (state.builtBlobUrl) {
      triggerBlobDownload(state.builtBlobUrl, state.builtFilename);
    }
  });
}

function init() {
  state.lang = applyLanguage(detectInitialLang());
  refreshPortLinks();
  bindEvents();
  refreshHeroShowcase();
  refreshReleasePanel();
  refreshPayloadBar();
  refreshBuildButton();
  probeHostedManifest();
}

init();
