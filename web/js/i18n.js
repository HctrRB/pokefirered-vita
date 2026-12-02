/**
 * Bilingual EN | ES controller for Pokémon FireRed Vita / Rojo Fuego Vita.
 * Persists selection in localStorage ('emerald_vita_lang') with initial
 * detection from navigator.language, updating lang, [data-i18n], and logos.
 */

export const STORAGE_KEY = "firered_vita_lang";
export const SUPPORTED_LANGS = Object.freeze(["en", "es"]);

export const DICTIONARY = Object.freeze({
  en: {
    doc_title: "Pokémon FireRed Vita — Native PS Vita 3D Port & Web VPK Builder",
    nav_builder: "Web Builder",
    nav_features: "Features",
    nav_gallery: "Captures",
    nav_install: "Install",
    nav_github: "GitHub",
    nav_cta: "Build VPK",
    nav_menu_open: "Open navigation menu",
    nav_menu_close: "Close navigation menu",
    port_switch_aria: "Switch between PS Vita ports",
    port_switch_label: "Ports",
    port_emerald: "Emerald",
    port_firered: "FireRed",
    logo_compact_alt: "FIRERED VITA compact logo",
    logo_hero_alt: "POKÉMON FIRERED VITA full logo",
    hero_badge_vita: "PS VITA HOMEBREW · 960×544",
    hero_badge_clean: "100% CLIENT-SIDE · ZERO ROM UPLOADS",
    hero_title: "Kanto in 3D, Natively on PlayStation Vita",
    hero_lead:
      "Build your installable PS Vita VPK directly in your browser from your own English (BPRE) or Spanish (BPRS) Pokémon FireRed cartridge dump. Explore Kanto & Sevii in 3D Voxel or HD-2D, with 48 Mega Evolutions, 260 wild species (full 386 National Dex obtainable solo), and a touch-first 960×544 UI.",
    hero_cta_build: "Build Your VPK Now",
    hero_cta_features: "Explore Features",
    hero_step_1: "Drop clean .gba / .zip",
    hero_step_2: "Pyodide packs VPK in RAM",
    hero_step_3: "Install via VitaShell",
    hero_tab_hd2d: "HD-2D",
    hero_tab_voxel: "Voxel 3D",
    hero_tab_classic: "2D 16:9",
    hero_tab_ui: "Touch UI",
    hero_showcase_all: "All 9 captures →",

    builder_kicker: "BROWSER VPK GENERATOR · PYODIDE WEB WORKER",
    builder_title: "Build pokefirered.vpk Locally",
    builder_desc:
      "Drop your unmodified Pokémon FireRed .gba (or .zip) dump below, legally obtained from a physical cartridge you own. Every asset is extracted, verified, and packaged locally inside your browser RAM — your ROM never leaves your device.",
    payload_loading: "Checking release payload manifest…",
    payload_ready: "Release payload ready ({version}) · EN + ES",
    payload_custom: "Custom payload loaded ({name})",
    payload_missing: "No hosted payload found on this origin — load FireRedVita-WebPayload.zip manually.",
    payload_load_btn: "Load Payload .zip",
    release_label: "CURRENT GAME RELEASE",
    release_syncing: "Synced with GitHub Releases",
    release_synced: "GitHub Release · EN + ES",
    release_btn: "View Release ↗",

    drop_title: "Drop your Pokémon FireRed .gba or .zip here",
    drop_sub: "Or click to browse · Clean 16 MB BPRE (USA/Europe) or BPRS (Spain)",
    rom_lang_en: "Builds English VPK",
    rom_lang_es: "Builds Spanish VPK",

    opt_followers_title: "Include HeartGold/SoulSilver Follower Pokémon (followers.pak)",
    opt_followers_sub:
      "Downloads and converts 419 pinned overworld follower sprites + localized dialogue directly from jsDelivr / GitHub.",
    btn_build_vpk: "Build pokefirered.vpk",
    btn_building: "Building VPK…",
    btn_download_again: "Download pokefirered.vpk",

    stage_rom: "1 · ROM",
    stage_data: "2 · Data Pak",
    stage_scenery: "3 · 3D & UI",
    stage_verify: "4 · VPK",

    result_ready_title: "pokefirered.vpk Ready to Install",
    stat_vpk_size: "VPK Size",
    stat_language: "Build Language",
    stat_data_abi: "Engine ABI",
    stat_pak_entries: "Pak Entries",
    stat_followers: "Followers",
    stat_followers_included: "{count} sprites",
    stat_followers_skipped: "Not included",

    side_roms_title: "Supported Cartridges",
    side_rom_en_label: "USA / Europe (English)",
    side_rom_es_label: "Spain (Español)",
    side_flow_title: "Local Packaging Pipeline",
    side_flow_1: "Verifies cartridge header & clean SHA-1 in your browser.",
    side_flow_2: "Extracts assets & rebuilds 3D scenery and UI inside Pyodide WASM.",
    side_flow_3: "Outputs an install-ready pokefirered.vpk for VitaShell.",
    side_privacy:
      "Zero Nintendo assets are hosted or transmitted. Your cartridge bytes stay strictly inside a local WebAssembly worker and are cleared from memory once your VPK finishes.",

    err_rom_wrong_game_title: "Unsupported Pokémon Cartridge",
    err_rom_modified_title: "Modified or Bad ROM Dump",
    err_rom_generic_title: "Cannot Build From This File",
    err_build_failed_title: "VPK Build Stopped",

    feat_kicker: "KANTO & SEVII · 3D & GAMEPLAY FEATURES",
    feat_title: "Kanto Reimagined for PlayStation Vita",
    feat_desc:
      "A native PS Vita port combining the Kanto 3D world, rooms, Mega Evolutions, and expanded Pokédex from Pokemon-FireRed-3DS with HD-2D visuals and a native 960×544 touch interface.",
    feat_1_tag: "3D VOXEL · ROOMS",
    feat_1_title: "Live 3D Voxel Kanto & Interior Rooms",
    feat_1_desc:
      "Real-time 3D relief, Kanto & Sevii buildings, walkable 3D interior rooms, water reflections, and smooth 30/60 FPS or instant Classic 2D 16:9 switching.",
    feat_1_c1: "30 / 60 FPS",
    feat_1_c2: "3D Interiors",
    feat_1_c3: "Classic 2D 16:9",
    feat_hd2d_tag: "HD-2D · VISUAL MODE",
    feat_hd2d_title: "HD-2D Post-Processing & 25° Camera",
    feat_hd2d_desc:
      "Optional HD-2D visual mode with tilt-shift depth of field, bloom, sun/moon light shafts, night street lamps, forest fireflies, swaying foliage, and 25° diorama tilt.",
    feat_hd2d_c1: "Tilt-Shift DoF",
    feat_hd2d_c2: "Bloom & Shafts",
    feat_hd2d_c3: "25° / 35° Camera",
    feat_fly_tag: "48 MEGAS · 386 DEX",
    feat_fly_title: "48 Mega Evolutions & Expanded Pokédex",
    feat_fly_desc:
      "Catch 260 wild species across Kanto & Sevii to complete the full 386 National Pokédex solo (Lv. 40 trade evolutions), battle with 48 Mega Evolutions (including Legends: Z-A forms), and challenge Renewed Trainer Teams.",
    feat_fly_c1: "48 Mega Evolutions",
    feat_fly_c2: "260 Wild / 386 Dex",
    feat_fly_c3: "Renewed Trainers",
    feat_2_tag: "960×544 TOUCH UI",
    feat_2_title: "Native 16:9 Touch UI & 6 Themes",
    feat_2_desc:
      "Full 16:9 touch & button UI for START Hub, Party, 9-habitat Pokédex, Bag, Bill's PC, Kanto/Sevii Town & Fly Map, Marts, and Battle HUD with Mega Key Stone and 6 hot-switchable skins.",
    feat_2_c1: "6 UI Themes",
    feat_2_c2: "Touch + Buttons",
    feat_2_c3: "PC & Battle HUD",
    feat_3_tag: "3D BATTLES · HGSS",
    feat_3_title: "3D Battles, Visible Wilds & Followers",
    feat_3_desc:
      "Dynamic 3D battle stages built from the surrounding map, 3D aerial Fly cinematic, wandering visible wild Pokémon in the overworld, and 419 optional HeartGold/SoulSilver followers.",
    feat_3_c1: "3D Arenas & Fly",
    feat_3_c2: "Visible Wilds",
    feat_3_c3: "419 Followers",
    feat_qol_tag: "CYCLE · QOL · EXTRAS",
    feat_qol_title: "Day/Night, Move Split & Modern QoL",
    feat_qol_desc:
      "Day/night lighting & lit windows, Physical/Special move split, reusable TMs, field HMs without move slots, Party EXP Share & EXP on catch, Fast-Forward, IV/EV pages, Nuzlocke tracker, and 3 save slots.",
    feat_qol_c1: "Phys/Spec Split",
    feat_qol_c2: "Reusable TMs/HMs",
    feat_qol_c3: "Nuzlocke & 3 Saves",

    gal_kicker: "GALLERY · 960×544",
    gal_title: "PS Vita Captures",
    gal_desc:
      "Direct 960×544 captures comparing 3D HD-2D, 3D Normal, and Classic 2D modes alongside the live 3D voxel overworld and native 16:9 touch menus.",
    gal_filter_all: "All (9)",
    gal_filter_modes: "Visual Modes (3)",
    gal_filter_world: "3D Overworld (3)",
    gal_filter_ui: "Touch UI (3)",
    gal_cap_1: "3D HD-2D · Pewter City Sun & DoF",
    gal_cap_2: "3D Normal · Pewter City Voxel",
    gal_cap_3: "Classic 2D · Native 16:9 View",
    gal_cap_4: "25° Camera · Water & Wild Tentacool",
    gal_cap_5: "Route 24 · Rain, Bridge & Waterfall",
    gal_cap_6: "Route 1 · 3D Forest & Wild Pokémon",
    gal_cap_7: "START Hub · Route 1 Overworld",
    gal_cap_8: "START Hub · Pewter City",
    gal_cap_9: "Pokémon Party · Profile & Moves",
    gal_cap_10: "Bag · Pockets & Item Preview",
    gal_cap_11: "Kanto & National Pokédex · Entry & Cry",
    gal_prev: "Previous capture",
    gal_next: "Next capture",
    gal_close: "Close viewer",

    inst_kicker: "SETUP & MEMORY CARD · PKFR00001",
    inst_title: "PS Vita Installation Guide",
    inst_desc:
      "Requires a PS Vita on HENkaku / Ensō with VitaShell and the libshacccg.suprx shader compiler.",
    step_1_title: "Verify libshacccg.suprx",
    step_1_desc:
      "Ensure ur0:data/libshacccg.suprx is installed on your console. If missing, run ShaRKBR33D once on your Vita before launching.",
    step_2_title: "Transfer & Install via VitaShell",
    step_2_desc:
      "Copy pokefirered.vpk over USB or FTP in VitaShell and press Cross (✕) to install (keep Enable unsafe homebrew active in HENkaku settings).",
    step_3_title: "Launch FireRed Vita",
    step_3_desc:
      "Open the FireRed Vita bubble from LiveArea. Saves, configuration, and optional logs are stored in ux0:data/FRVITA/.",
    tree_title: "Memory Card Layout",

    footer_legal:
      "Pokémon, Pokémon FireRed, Kanto, and Sevii Islands are trademarks and © of Nintendo Co., Ltd., Creatures Inc., and GAME FREAK inc. Unofficial non-commercial fan project; not affiliated with or endorsed by rights holders. No ROMs, extracted game graphics, audio, or prebuilt VPKs are hosted or distributed here. Use this builder only with a backup legally dumped from your own physical cartridge; this project does not condone piracy, provides no ROM links, and generated VPKs must not be shared or redistributed. Credits & Licences (see NOTICE.md): pret/pokefirered (decompilation base); NachoGonzalez2001/Pokemon-FireRed-3DS (MIT — Kanto 3D rooms/world, Mega Evolutions, Renewed & Visible Wilds, Move Split, QoL); HctrRB/pokeemerald-vita-3ds (MIT / CC BY-NC-SA 4.0 — PS Vita engine, HD-2D, Native 16:9 UI, Web Builder); ZallaxDev/emerald-3ds (CC BY-NC-SA 4.0 — 3D voxel, locale & recipe foundations); gradenGnostic/pokeemerald-multiplatform (MIT); marcoscodas/bravely-emerald & MinZe25/pokeemerald-rogue-vita (references); pret/pokeheartgold & abcboy101/Poké Corpus (HGSS followers); PokéCommunity Gen VI & Gen VII+ DS-Style 64×64 Sprite Resources (fan-made Mega Evolution sprites); VitaSDK, vitaGL (LGPL-2.1), and SDL2 (zlib)."
  },
  es: {
    doc_title: "Pokémon Rojo Fuego Vita — Port Nativo 3D para PS Vita y Generador Web de VPK",
    nav_builder: "Generador Web",
    nav_features: "Características",
    nav_gallery: "Capturas",
    nav_install: "Instalación",
    nav_github: "GitHub",
    nav_cta: "Generar VPK",
    nav_menu_open: "Abrir menú de navegación",
    nav_menu_close: "Cerrar menú de navegación",
    port_switch_aria: "Cambiar entre ports de PS Vita",
    port_switch_label: "Ports",
    port_emerald: "Esmeralda",
    port_firered: "Rojo Fuego",
    logo_compact_alt: "Logo compacto ROJO FUEGO VITA en español",
    logo_hero_alt: "Logo completo POKÉMON ROJO FUEGO VITA en español",
    hero_badge_vita: "PS VITA HOMEBREW · 960×544",
    hero_badge_clean: "100% EN NAVEGADOR · CERO SUBIDA DE ROM",
    hero_title: "Kanto en 3D, Nativo en PlayStation Vita",
    hero_lead:
      "Genera tu paquete instalable .vpk para PS Vita directamente en el navegador a partir del volcado limpio de tu cartucho de Pokémon Rojo Fuego en español (BPRS) o inglés (BPRE). Explora Kanto e Islas Sete en Voxel 3D o HD-2D, con 48 Megaevoluciones, 260 especies salvajes (los 386 Pokémon de la Pokédex Nacional capturables en solitario) e interfaz táctil 960×544.",
    hero_cta_build: "Generar tu VPK Ahora",
    hero_cta_features: "Explorar Funciones",
    hero_step_1: "Sube tu .gba / .zip limpio",
    hero_step_2: "Pyodide compila el VPK en RAM",
    hero_step_3: "Instala desde VitaShell",
    hero_tab_hd2d: "HD-2D",
    hero_tab_voxel: "Voxel 3D",
    hero_tab_classic: "2D 16:9",
    hero_tab_ui: "UI Táctil",
    hero_showcase_all: "Ver las 9 capturas →",

    builder_kicker: "GENERADOR WEB DE VPK · PYODIDE WEB WORKER",
    builder_title: "Construye pokefirered.vpk en Local",
    builder_desc:
      "Arrastra tu volcado limpio .gba (o .zip) de Pokémon Rojo Fuego, obtenido legalmente de un cartucho original de tu propiedad. Todos los datos se extraen, verifican y empaquetan localmente en la memoria de tu navegador: tu ROM jamás sale de tu dispositivo.",
    payload_loading: "Comprobando manifiesto del paquete base…",
    payload_ready: "Paquete base listo ({version}) · EN + ES",
    payload_custom: "Paquete manual cargado ({name})",
    payload_missing: "No hay paquete base alojado en este origen — carga FireRedVita-WebPayload.zip manualmente.",
    payload_load_btn: "Cargar Payload .zip",
    release_label: "VERSIÓN ACTUAL DEL JUEGO",
    release_syncing: "Sincronizado con GitHub Releases",
    release_synced: "Release en GitHub · EN + ES",
    release_btn: "Ver Release ↗",

    drop_title: "Arrastra aquí tu ROM .gba o .zip de Pokémon Rojo Fuego",
    drop_sub: "O haz clic para elegir archivo · Volcado limpio de 16 MB BPRS (España) o BPRE (EE. UU./Europa)",
    rom_lang_en: "Genera VPK en Inglés",
    rom_lang_es: "Genera VPK en Español",

    opt_followers_title: "Incluir acompañantes Pokémon de HeartGold/SoulSilver (followers.pak)",
    opt_followers_sub:
      "Descarga y convierte al vuelo los 419 sprites de acompañantes y diálogos traducidos desde jsDelivr / GitHub.",
    btn_build_vpk: "Generar pokefirered.vpk",
    btn_building: "Generando VPK…",
    btn_download_again: "Descargar pokefirered.vpk",

    stage_rom: "1 · ROM",
    stage_data: "2 · Datos Pak",
    stage_scenery: "3 · 3D e Interfaz",
    stage_verify: "4 · Paquete VPK",

    result_ready_title: "pokefirered.vpk Listo para Instalar",
    stat_vpk_size: "Tamaño VPK",
    stat_language: "Idioma del VPK",
    stat_data_abi: "ABI del Motor",
    stat_pak_entries: "Archivos Pak",
    stat_followers: "Acompañantes",
    stat_followers_included: "{count} sprites",
    stat_followers_skipped: "No incluidos",

    side_roms_title: "Cartuchos Soportados",
    side_rom_en_label: "EE. UU. / Europa (Inglés)",
    side_rom_es_label: "España (Español)",
    side_flow_title: "Cómo Funciona en Local",
    side_flow_1: "Verifica la cabecera y el SHA-1 limpio dentro del navegador.",
    side_flow_2: "Extrae recursos y reconstruye mundo 3D e interfaz en Pyodide WASM.",
    side_flow_3: "Genera un pokefirered.vpk listo para instalar en VitaShell.",
    side_privacy:
      "No se aloja ni transmite ningún recurso de Nintendo. Los bytes de tu cartucho se procesan exclusivamente dentro de un Worker WebAssembly local y se liberan al terminar.",

    err_rom_wrong_game_title: "Cartucho Pokémon No Soportado",
    err_rom_modified_title: "ROM Modificada o Volcado Incorrecto",
    err_rom_generic_title: "No Se Puede Usar Este Archivo",
    err_build_failed_title: "Generación de VPK Detenida",

    feat_kicker: "KANTO E ISLAS SETE · 3D Y CONTENIDO",
    feat_title: "Kanto Reimaginado para PlayStation Vita",
    feat_desc:
      "Port nativo para PS Vita que combina el mundo 3D, interiores, Megaevoluciones y Pokédex ampliada de Pokemon-FireRed-3DS con el modo HD-2D y la interfaz táctil nativa a 960×544.",
    feat_1_tag: "VOXEL 3D · INTERIORES",
    feat_1_title: "Kanto Voxel 3D e Interiores 3D en Vivo",
    feat_1_desc:
      "Relieve 3D en tiempo real, edificios de Kanto e Islas Sete, habitaciones interiores 3D transitables, reflejos en agua y selector instantáneo entre 30 FPS, 60 FPS o modo 2D clásico 16:9.",
    feat_1_c1: "30 / 60 FPS",
    feat_1_c2: "Interiores 3D",
    feat_1_c3: "Modo 2D 16:9",
    feat_hd2d_tag: "HD-2D · MODO VISUAL",
    feat_hd2d_title: "Postprocesado HD-2D y Cámara 25°",
    feat_hd2d_desc:
      "Modo visual HD-2D opcional con desenfoque tilt-shift, bloom, rayos de sol y luna, farolas nocturnas, luciérnagas en bosques, follaje animado y ángulo diorama a 25°.",
    feat_hd2d_c1: "Desenfoque Tilt-Shift",
    feat_hd2d_c2: "Bloom y Rayos",
    feat_hd2d_c3: "Cámara 25° / 35°",
    feat_fly_tag: "48 MEGAS · 386 DEX",
    feat_fly_title: "48 Megaevoluciones y Pokédex Ampliada",
    feat_fly_desc:
      "Captura 260 especies salvajes en Kanto e Islas Sete para completar los 386 Pokémon de la Pokédex Nacional sin intercambios (evoluciones al Nv. 40), combate con 48 Megaevoluciones (incluyendo formas de Leyendas: Z-A) y enfréntate a Equipos Renovados.",
    feat_fly_c1: "48 Megaevoluciones",
    feat_fly_c2: "260 Salvajes / 386 Dex",
    feat_fly_c3: "Equipos Renovados",
    feat_2_tag: "INTERFAZ TÁCTIL 960×544",
    feat_2_title: "Interfaz Táctil 16:9 y 6 Temas",
    feat_2_desc:
      "Menús 16:9 táctiles y con botones para menú START, Equipo, Pokédex de 9 hábitats, Mochila, PC de Bill, Mapa de Kanto/Sete, Tiendas y Combate con Piedra Activadora y 6 temas cambiables al vuelo.",
    feat_2_c1: "6 Temas Visuales",
    feat_2_c2: "Táctil + Botones",
    feat_2_c3: "PC y HUD Combate",
    feat_3_tag: "COMBATES 3D · HGSS",
    feat_3_title: "Combates 3D, Salvajes y Acompañantes",
    feat_3_desc:
      "Arenas de combate 3D generadas desde el terreno actual, cinemática aérea de Vuelo 3D, Pokémon salvajes visibles caminando por el mapa y los 419 acompañantes opcionales de HeartGold/SoulSilver.",
    feat_3_c1: "Arenas 3D y Vuelo",
    feat_3_c2: "Salvajes Visibles",
    feat_3_c3: "419 Acompañantes",
    feat_qol_tag: "CICLO · QOL · EXTRAS",
    feat_qol_title: "Día/Noche, División Físico/Especial y QoL",
    feat_qol_desc:
      "Ciclo día/noche con ventanas iluminadas, división físico/especial, MTs reutilizables, MOs sin ocupar hueco, Repartir Exp. de equipo y al capturar, avance rápido, ficha IV/EV, Nuzlocke y 3 ranuras de guardado.",
    feat_qol_c1: "Físico / Especial",
    feat_qol_c2: "MTs y MOs Modernas",
    feat_qol_c3: "Nuzlocke y 3 Ranuras",

    gal_kicker: "GALERÍA · 960×544",
    gal_title: "Capturas en PS Vita",
    gal_desc:
      "Capturas directas a resolución nativa 960×544 comparando los modos 3D HD-2D, 3D Normal y 2D Clásico junto al mundo voxel 3D y la interfaz táctil 16:9.",
    gal_filter_all: "Todas (9)",
    gal_filter_modes: "Modos Visuales (3)",
    gal_filter_world: "Mundo 3D (3)",
    gal_filter_ui: "Interfaz Táctil (3)",
    gal_cap_1: "3D HD-2D · Ciudad Plateada e Iluminación",
    gal_cap_2: "3D Normal · Ciudad Plateada Voxel",
    gal_cap_3: "2D Clásico · Vista Panorámica 16:9",
    gal_cap_4: "Cámara 25° · Reflejos y Salvajes en Agua",
    gal_cap_5: "Ruta 24 · Lluvia, Puente y Cascada",
    gal_cap_6: "Ruta 1 · Bosque 3D y Pokémon Salvajes",
    gal_cap_7: "Menú START y Hub · Ruta 1",
    gal_cap_8: "Menú START y Hub · Ciudad Plateada",
    gal_cap_9: "Equipo Pokémon · Perfil y Movimientos",
    gal_cap_10: "Mochila · Bolsillos y Vista Previa",
    gal_cap_11: "Pokédex de Kanto y Nacional · Ficha y Grito",
    gal_prev: "Captura anterior",
    gal_next: "Siguiente captura",
    gal_close: "Cerrar visor",

    inst_kicker: "INSTALACIÓN Y TARJETA DE MEMORIA · PKFR00001",
    inst_title: "Guía de Instalación en PS Vita",
    inst_desc:
      "Requiere una PS Vita con HENkaku / Ensō, VitaShell y el compilador de shaders libshacccg.suprx.",
    step_1_title: "Verifica libshacccg.suprx",
    step_1_desc:
      "Comprueba que existe ur0:data/libshacccg.suprx en tu consola. Si falta, ejecuta ShaRKBR33D una sola vez antes de abrir el juego.",
    step_2_title: "Copia e Instala con VitaShell",
    step_2_desc:
      "Transfiere pokefirered.vpk por USB o FTP desde VitaShell y pulsa Equis (✕) para instalarlo (con Enable unsafe homebrew activado en HENkaku).",
    step_3_title: "Inicia FireRed Vita",
    step_3_desc:
      "Abre la burbuja FireRed Vita desde LiveArea. Las partidas guardadas y ajustes se almacenan en ux0:data/FRVITA/.",
    tree_title: "Estructura en Tarjeta de Memoria",

    footer_legal:
      "Pokémon, Pokémon Edición Rojo Fuego, Kanto e Islas Sete son marcas registradas y © de Nintendo Co., Ltd., Creatures Inc. y GAME FREAK inc. Proyecto fan no comercial sin afiliación ni respaldo de los titulares. No se alojan ni distribuyen ROMs, gráficos extraídos, audio ni archivos VPK precompilados. Usa este generador únicamente con una copia de seguridad volcada legalmente de tu propio cartucho original; este proyecto no promueve ni facilita la piratería, no ofrece enlaces a ROMs y el VPK generado no debe compartirse ni redistribuirse. Créditos y licencias (ver NOTICE.md): pret/pokefirered (base de descompilación); NachoGonzalez2001/Pokemon-FireRed-3DS (MIT — mundo e interiores 3D de Kanto, Megaevoluciones, salvajes visibles, equipos renovados, división físico/especial y mejoras QoL); HctrRB/pokeemerald-vita-3ds (MIT / CC BY-NC-SA 4.0 — motor PS Vita, HD-2D, interfaz táctil 16:9 y Web Builder); ZallaxDev/emerald-3ds (CC BY-NC-SA 4.0 — base voxel 3D, localización y recetas); gradenGnostic/pokeemerald-multiplatform (MIT); marcoscodas/bravely-emerald y MinZe25/pokeemerald-rogue-vita (referencias); pret/pokeheartgold y abcboy101/Poké Corpus (acompañantes HGSS); PokéCommunity Gen VI y Gen VII+ DS-Style 64×64 Sprite Resources (sprites fan-made de Megaevoluciones); VitaSDK, vitaGL (LGPL-2.1) y SDL2 (zlib)."
  }
});

export function detectInitialLang() {
  try {
    const queryLang = new URLSearchParams(window.location.search).get("lang");
    if (queryLang && SUPPORTED_LANGS.includes(queryLang)) {
      return queryLang;
    }
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved && SUPPORTED_LANGS.includes(saved)) {
      return saved;
    }
  } catch (_err) {
    // Ignore restricted storage environments.
  }
  const nav = (navigator.language || (navigator.languages && navigator.languages[0]) || "en").toLowerCase();
  return nav.startsWith("es") ? "es" : "en";
}

export function t(lang, key, vars = null) {
  const table = DICTIONARY[lang] || DICTIONARY.en;
  let str = table[key] ?? DICTIONARY.en[key] ?? key;
  if (vars) {
    for (const [k, v] of Object.entries(vars)) {
      str = str.replaceAll(`{${k}}`, String(v));
    }
  }
  return str;
}

function updateBrandLogos(lang) {
  const safeLang = SUPPORTED_LANGS.includes(lang) ? lang : "en";
  for (const kind of ["compact", "full"]) {
    const webpEls = document.querySelectorAll(`[data-logo-source="${kind}-webp"]`);
    for (const el of webpEls) {
      el.setAttribute("srcset", `assets/web/logos/logo-${kind}-${safeLang}.webp`);
    }
    const imgEls = document.querySelectorAll(`[data-logo-img="${kind}"]`);
    for (const img of imgEls) {
      img.setAttribute("src", `assets/web/logos/logo-${kind}-${safeLang}.png`);
      img.setAttribute("alt", t(safeLang, kind === "compact" ? "logo_compact_alt" : "logo_hero_alt"));
    }
  }
}

export function applyLanguage(lang, onChanged = null) {
  const next = SUPPORTED_LANGS.includes(lang) ? lang : "en";
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch (_err) {
    // Ignore storage write errors in private contexts.
  }

  document.documentElement.lang = next;
  document.title = t(next, "doc_title");

  for (const node of document.querySelectorAll("[data-i18n]")) {
    const key = node.getAttribute("data-i18n");
    if (key) {
      node.textContent = t(next, key);
    }
  }

  for (const node of document.querySelectorAll("[data-i18n-alt]")) {
    const key = node.getAttribute("data-i18n-alt");
    if (key) {
      node.setAttribute("alt", t(next, key));
    }
  }

  for (const node of document.querySelectorAll("[data-i18n-aria]")) {
    const key = node.getAttribute("data-i18n-aria");
    if (key) {
      node.setAttribute("aria-label", t(next, key));
    }
  }

  for (const btn of document.querySelectorAll("[data-lang-btn]")) {
    const isSelected = btn.getAttribute("data-lang-btn") === next;
    btn.setAttribute("aria-pressed", isSelected ? "true" : "false");
  }

  updateBrandLogos(next);

  if (typeof onChanged === "function") {
    onChanged(next);
  }
  return next;
}
