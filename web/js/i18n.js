/**
 * Bilingual EN | ES controller for Pokémon FireRed Vita / Rojo Fuego Vita.
 * Persists selection in localStorage ('emerald_vita_lang') with initial
 * detection from navigator.language, updating lang, [data-i18n], and logos.
 */

export const STORAGE_KEY = "firered_vita_lang";
export const SUPPORTED_LANGS = Object.freeze(["en", "es"]);

export const DICTIONARY = Object.freeze({
  en: {
    doc_title: "Pokémon FireRed Vita — Kanto in 3D Voxels for PS Vita & Web VPK Builder",
    nav_builder: "Web Builder",
    nav_features: "Features",
    nav_gallery: "Captures",
    nav_install: "Install",
    nav_github: "GitHub",
    nav_cta: "Build VPK",
    nav_menu_open: "Open navigation menu",
    nav_menu_close: "Close navigation menu",
    port_switch_aria: "Switch between PS Vita ports",
    port_emerald: "Emerald",
    port_firered: "FireRed",
    logo_compact_alt: "FIRERED VITA compact logo",
    logo_hero_alt: "POKÉMON FIRERED VITA full logo",
    hero_badge_vita: "KANTO REIMAGINED IN 3D · PS VITA",
    hero_badge_clean: "100% LOCAL · NO ROM UPLOADS",
    hero_title: "Return to Kanto in Living 3D",
    hero_lead:
      "Explore Kanto and the Sevii Islands like never before: sunlit 3D voxel towns, walkable 3D interiors, roaming wild Pokémon, 48 Mega Evolutions, 3D battles, and your partner walking right behind you. Package your own English (BPRE) or Spanish (BPRS) cartridge into a PS Vita VPK right in your browser.",
    hero_cta_build: "Build Your VPK Now",
    hero_cta_features: "Explore Kanto",
    hero_step_1: "Drop your clean .gba / .zip",
    hero_step_2: "Build VPK in your browser",
    hero_step_3: "Install via VitaShell",
    showcase_pill: "KANTO · PS VITA",
    showcase_tag: "3D · HD-2D · 2D",
    hero_tab_hd2d: "HD-2D",
    hero_tab_voxel: "Voxel 3D",
    hero_tab_classic: "Classic 2D",
    hero_tab_ui: "Touch UI",
    hero_showcase_all: "All 7 captures →",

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

    feat_kicker: "THE KANTO EXPERIENCE · POKÉMON FIRERED",
    feat_title: "A Classic Adventure Rebuilt in 3D",
    feat_desc:
      "Every town, route, forest, cave, and island of Kanto & Sevii comes alive as a 3D voxel diorama—faithful to Pokémon FireRed at heart, enriched with 48 Mega Evolutions, expanded wild encounters, touch menus, and modern extras.",
    feat_1_tag: "VOXEL WORLD · KANTO",
    feat_1_title: "Kanto & Interiors Built in 3D",
    feat_1_desc:
      "Stroll through Pallet Town, Pewter City, and the Sevii Islands with real 3D relief, walkable interior rooms, shimmering water reflections, and smooth exploration—or switch anytime to Classic 2D widescreen.",
    feat_1_c1: "3D Voxel Cities",
    feat_1_c2: "3D Interiors",
    feat_1_c3: "Classic 2D Mode",
    feat_hd2d_tag: "HD-2D · ATMOSPHERE",
    feat_hd2d_title: "HD-2D Lighting & Diorama Camera",
    feat_hd2d_desc:
      "Warm sunlight streaming across routes, soft miniature depth of field, glowing Pokémon Center lights and street lamps at night, Viridian Forest fireflies, swaying grass, and a 25° tabletop camera angle.",
    feat_hd2d_c1: "Miniature DoF",
    feat_hd2d_c2: "Sun & Night Glow",
    feat_hd2d_c3: "25° / 35° Camera",
    feat_fly_tag: "48 MEGAS · 386 DEX",
    feat_fly_title: "48 Mega Evolutions & Complete 386 Dex",
    feat_fly_desc:
      "Catch 260 wild species across Kanto and Sevii to complete all 386 National Pokédex entries solo, unleash 48 Mega Evolutions in battle (including Legends: Z-A forms), and test your team against Renewed Gym Leaders and trainers.",
    feat_fly_c1: "48 Mega Evolutions",
    feat_fly_c2: "Complete 386 Solo",
    feat_fly_c3: "Renewed Trainers",
    feat_2_tag: "TOUCH MENUS · 6 THEMES",
    feat_2_title: "Redesigned Touch UI & 6 Skins",
    feat_2_desc:
      "Manage your Party, 9-habitat Kanto & National Pokédex, Bag, Bill's PC, Town & Fly Map, Marts, and Battle HUD with Mega Key Stone using touch or buttons—with 6 themes including the nostalgic GBA Classic skin.",
    feat_2_c1: "6 Visual Themes",
    feat_2_c2: "Touch + Buttons",
    feat_2_c3: "Bill's PC & HUD",
    feat_3_tag: "POKÉMON · 3D BATTLES",
    feat_3_title: "3D Battles, Aerial Fly & Followers",
    feat_3_desc:
      "Spot wild Pokémon roaming tall grass and water, glide into 3D battle stages built from your surroundings, soar above clouds when using HM Fly, and travel Kanto with 419 optional HeartGold/SoulSilver followers.",
    feat_3_c1: "3D Battle Stages",
    feat_3_c2: "Roaming Wilds",
    feat_3_c3: "419 Followers",
    feat_qol_tag: "DAY & NIGHT · EXTRAS",
    feat_qol_title: "Living Clock, Weather & Trainer Extras",
    feat_qol_desc:
      "Experience Kanto from dawn to starlit night with time-based encounters and ambient rain, wind, caves, and crickets—plus Physical/Special split, reusable TMs, field HMs, Fast-Forward, IV/EV pages, and Nuzlocke mode.",
    feat_qol_c1: "Ambient Sound",
    feat_qol_c2: "Phys/Spec Split",
    feat_qol_c3: "Nuzlocke & 3 Saves",

    gal_kicker: "POSTCARDS FROM KANTO",
    gal_title: "See Kanto in Action",
    gal_desc:
      "In-game screenshots comparing HD-2D, Voxel 3D, and Classic 2D visual modes alongside night lighting in Pewter City, 3D battles, and the redesigned touch menus.",
    gal_filter_all: "All (7)",
    gal_filter_modes: "Visual Modes (3)",
    gal_filter_world: "3D & Battles (2)",
    gal_filter_ui: "Touch UI (2)",
    gal_cap_1: "HD-2D · Sunlit Pewter City",
    gal_cap_2: "Voxel 3D · Pewter City & Follower",
    gal_cap_3: "Classic 2D · Widescreen View",
    gal_cap_4: "Day/Night · Pewter City After Dark",
    gal_cap_5: "3D Battle · Nighttime Wild Encounter",
    gal_cap_6: "START Hub · Party, Clock & Kanto Map",
    gal_cap_7: "Bag · Pockets, Key Items & Preview",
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
    doc_title: "Pokémon Rojo Fuego Vita — Kanto en Voxels 3D para PS Vita y Generador Web de VPK",
    nav_builder: "Generador Web",
    nav_features: "Características",
    nav_gallery: "Capturas",
    nav_install: "Instalación",
    nav_github: "GitHub",
    nav_cta: "Generar VPK",
    nav_menu_open: "Abrir menú de navegación",
    nav_menu_close: "Cerrar menú de navegación",
    port_switch_aria: "Cambiar entre ports de PS Vita",
    port_emerald: "Esmeralda",
    port_firered: "Rojo Fuego",
    logo_compact_alt: "Logo compacto ROJO FUEGO VITA en español",
    logo_hero_alt: "Logo completo POKÉMON ROJO FUEGO VITA en español",
    hero_badge_vita: "KANTO REIMAGINADO EN 3D · PS VITA",
    hero_badge_clean: "100% EN LOCAL · CERO SUBIDAS",
    hero_title: "Vuelve a Kanto en un Mundo 3D Vivo",
    hero_lead:
      "Recorre Kanto y las Islas Sete como nunca antes: pueblos voxel en 3D bañados por el sol, interiores 3D transitables, Pokémon salvajes libres por el campo, 48 Megaevoluciones, combates en 3D y tu compañero caminando detrás de ti. Empaqueta tu propio cartucho de Pokémon Rojo Fuego (BPRS o BPRE) en un VPK desde el navegador.",
    hero_cta_build: "Generar tu VPK Ahora",
    hero_cta_features: "Explorar Kanto",
    hero_step_1: "Arrastra tu .gba / .zip limpio",
    hero_step_2: "Genera el VPK en el navegador",
    hero_step_3: "Instala desde VitaShell",
    showcase_pill: "KANTO · PS VITA",
    showcase_tag: "3D · HD-2D · 2D",
    hero_tab_hd2d: "HD-2D",
    hero_tab_voxel: "Voxel 3D",
    hero_tab_classic: "2D Clásico",
    hero_tab_ui: "UI Táctil",
    hero_showcase_all: "Ver las 7 capturas →",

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

    feat_kicker: "LA EXPERIENCIA KANTO · POKÉMON ROJO FUEGO",
    feat_title: "Una Aventura Clásica Reconstruida en 3D",
    feat_desc:
      "Cada pueblo, ruta, bosque, cueva e isla de Kanto y las Islas Sete cobra vida como un diorama voxel en 3D: fiel al corazón de Pokémon Rojo Fuego, enriquecido con 48 Megaevoluciones, encuentros ampliados, menús táctiles y mejoras modernas.",
    feat_1_tag: "MUNDO VOXEL · KANTO",
    feat_1_title: "Kanto e Interiores en 3D Vivo",
    feat_1_desc:
      "Recorre Pueblo Paleta, Ciudad Plateada y las Islas Sete con relieve 3D real, interiores transitables, reflejos en el agua y exploración fluida, o cambia al instante al modo 2D clásico panorámico.",
    feat_1_c1: "Ciudades Voxel 3D",
    feat_1_c2: "Interiores 3D",
    feat_1_c3: "Modo 2D Clásico",
    feat_hd2d_tag: "HD-2D · ATMÓSFERA",
    feat_hd2d_title: "Iluminación HD-2D y Cámara Diorama",
    feat_hd2d_desc:
      "Luz cálida atravesando las rutas, enfoque de maqueta, ventanas y farolas encendidas al anochecer, luciérnagas en el Bosque Verde, hierba mecida por el viento y cámara inclinada a 25°.",
    feat_hd2d_c1: "Enfoque Maqueta",
    feat_hd2d_c2: "Luz Solar y Nocturna",
    feat_hd2d_c3: "Cámara 25° / 35°",
    feat_fly_tag: "48 MEGAS · 386 DEX",
    feat_fly_title: "48 Megaevoluciones y Pokédex de 386",
    feat_fly_desc:
      "Captura 260 especies salvajes por Kanto y las Islas Sete para completar los 386 Pokémon de la Pokédex Nacional en solitario, desata 48 Megaevoluciones en combate (incluyendo formas de Leyendas: Z-A) y desafía a Líderes y entrenadores renovados.",
    feat_fly_c1: "48 Megaevoluciones",
    feat_fly_c2: "386 en Solitario",
    feat_fly_c3: "Equipos Renovados",
    feat_2_tag: "MENÚS TÁCTILES · 6 TEMAS",
    feat_2_title: "Interfaz Táctil Rediseñada y 6 Temas",
    feat_2_desc:
      "Gestiona tu Equipo, la Pokédex de Kanto y Nacional con 9 hábitats, la Mochila, el PC de Bill, el Mapa de Kanto y Sete, las Tiendas y los combates con Piedra Activadora mediante toque o botones, con 6 estilos visuales.",
    feat_2_c1: "6 Temas Visuales",
    feat_2_c2: "Táctil + Botones",
    feat_2_c3: "PC de Bill y Combate",
    feat_3_tag: "POKÉMON · COMBATES 3D",
    feat_3_title: "Combates 3D, Vuelo Aéreo y Acompañantes",
    feat_3_desc:
      "Observa Pokémon salvajes moverse por la hierba y el agua, entra en arenas de combate 3D creadas desde el entorno, surca las nubes al usar MO Vuelo y recorre Kanto con hasta 419 acompañantes tras de ti.",
    feat_3_c1: "Arenas 3D y Vuelo",
    feat_3_c2: "Salvajes Libres",
    feat_3_c3: "419 Acompañantes",
    feat_qol_tag: "DÍA Y NOCHE · EXTRAS",
    feat_qol_title: "Ciclo Día/Noche, Clima y Extras",
    feat_qol_desc:
      "Vive Kanto del amanecer a la noche estrellada con encuentros por horario y sonido ambiental de lluvia, viento, cuevas y grillos, además de división físico/especial, MTs infinitas, avance rápido, ficha IV/EV y modo Nuzlocke.",
    feat_qol_c1: "Sonido Ambiental",
    feat_qol_c2: "Físico / Especial",
    feat_qol_c3: "Nuzlocke y 3 Ranuras",

    gal_kicker: "POSTALES DE KANTO",
    gal_title: "Descubre Kanto en Movimiento",
    gal_desc:
      "Capturas del juego comparando los modos HD-2D, Voxel 3D y 2D Clásico junto a Ciudad Plateada de noche, los combates en 3D y los nuevos menús táctiles.",
    gal_filter_all: "Todas (7)",
    gal_filter_modes: "Modos Visuales (3)",
    gal_filter_world: "3D y Combates (2)",
    gal_filter_ui: "Interfaz Táctil (2)",
    gal_cap_1: "HD-2D · Ciudad Plateada al Sol",
    gal_cap_2: "Voxel 3D · Ciudad Plateada y Acompañante",
    gal_cap_3: "2D Clásico · Vista Panorámica",
    gal_cap_4: "Día/Noche · Ciudad Plateada de Noche",
    gal_cap_5: "Combate 3D · Encuentro Nocturno",
    gal_cap_6: "Menú START · Equipo, Reloj y Mapa",
    gal_cap_7: "Mochila · Bolsillos y Vista Previa",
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
