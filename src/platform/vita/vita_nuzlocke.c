#include <stdio.h>
#include <string.h>

#include "platform/vita_controls.h"
#include "platform/vita_extras.h"
#include "platform/vita_nuzlocke.h"
#include "platform/vita/vita_platform.h"

#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wignored-qualifiers"
#include "global.h"
#include "battle.h"
#include "event_data.h"
#include "overworld.h"
#include "pokemon.h"
#pragma GCC diagnostic pop
#include "constants/flags.h"
#include "constants/species.h"

_Static_assert(sizeof(VitaNuzRecord) == 12U, "VitaNuzRecord size must stay 12 bytes for NUZ2 saves");

#define NUZ_MAGIC_V1 0x4B5A554Eu // "NUZK" (legacy 64-record blob)
#define NUZ_MAGIC    0x325A554Eu // "NUZ2" (128-record blob)
#define NUZ_V1_MAX   64U

typedef struct
{
    uint32_t magic;
    uint32_t count;
    VitaNuzRecord records[NUZ_V1_MAX];
} NuzlockeSaveBlobV1;

typedef struct
{
    uint32_t magic;
    uint32_t count;
    VitaNuzRecord records[VITA_NUZ_MAX_RECORDS];
} NuzlockeSaveBlob;

static NuzlockeSaveBlob sBlob;
static bool sLoaded;

// FireRed Kanto boss level caps matching Gym Leaders' ace levels + Champion ace.
static const uint8_t kKantoLevelCaps[9] = { 14, 21, 24, 29, 43, 43, 47, 50, 63 };
static const char *const kKantoBossNames[9] = {
    "BROCK", "MISTY", "LT. SURGE", "ERIKA",
    "KOGA", "SABRINA", "BLAINE", "GIOVANNI", "CHAMPION"
};

static void BuildNuzPath(char *out, const size_t outSize)
{
    snprintf(out, outSize, "%snuzlocke_slot%u.bin", VITA_DATA_DIR, (unsigned)VitaControls_GetSaveSlot());
}

void VitaNuzlocke_Init(void)
{
    char path[128];
    BuildNuzPath(path, sizeof(path));

    memset(&sBlob, 0, sizeof(sBlob));
    sBlob.magic = NUZ_MAGIC;
    sLoaded = true;

    FILE *fp = fopen(path, "rb");
    if (fp == NULL)
        return;

    NuzlockeSaveBlob disk;
    const size_t n = fread(&disk, 1, sizeof(disk), fp);
    fclose(fp);
    if (n == sizeof(disk) && disk.magic == NUZ_MAGIC && disk.count <= VITA_NUZ_MAX_RECORDS)
    {
        sBlob = disk;
    }
    else if (n == sizeof(NuzlockeSaveBlobV1) && disk.magic == NUZ_MAGIC_V1 && disk.count <= NUZ_V1_MAX)
    {
        sBlob.magic = NUZ_MAGIC;
        sBlob.count = disk.count;
        memcpy(sBlob.records, disk.records, disk.count * sizeof(VitaNuzRecord));
    }
}

void VitaNuzlocke_Save(void)
{
    if (!sLoaded)
        return;

    char path[128];
    char tmpPath[144];
    BuildNuzPath(path, sizeof(path));
    snprintf(tmpPath, sizeof(tmpPath), "%s.tmp", path);

    FILE *fp = fopen(tmpPath, "wb");
    if (fp == NULL)
        return;

    sBlob.magic = NUZ_MAGIC;
    const size_t written = fwrite(&sBlob, 1, sizeof(sBlob), fp);
    fclose(fp);
    if (written == sizeof(sBlob))
    {
        remove(path);
        rename(tmpPath, path);
    }
    else
    {
        remove(tmpPath);
    }
}

void VitaNuzlocke_Reset(void)
{
    memset(&sBlob, 0, sizeof(sBlob));
    sBlob.magic = NUZ_MAGIC;
    sLoaded = true;
}

uint8_t VitaNuzlocke_GetBadgesCount(void)
{
    uint8_t badges = 0;
    for (uint8_t i = 0; i < 8; i++)
    {
        if (FlagGet(FLAG_BADGE01_GET + i))
            badges++;
    }
    return badges;
}

uint8_t VitaNuzlocke_GetLevelCap(void)
{
    const uint8_t badges = VitaNuzlocke_GetBadgesCount();
    return kKantoLevelCaps[badges < 9 ? badges : 8];
}

const char *VitaNuzlocke_GetNextBossName(void)
{
    const uint8_t badges = VitaNuzlocke_GetBadgesCount();
    return kKantoBossNames[badges < 9 ? badges : 8];
}

static void EnsureInit(void)
{
    if (!sLoaded)
        VitaNuzlocke_Init();
}

static int32_t FindOwnedIndex(const uint32_t personality, const uint16_t species)
{
    for (uint32_t i = 0; i < sBlob.count; i++)
    {
        const VitaNuzRecord *const rec = &sBlob.records[i];
        if (rec->status == VITA_NUZ_MISSED)
            continue;
        if (personality != 0U)
        {
            if (rec->personality == personality)
                return (int32_t)i;
        }
        else if (rec->species == species)
        {
            return (int32_t)i;
        }
    }
    return -1;
}

static void AppendRecord(const uint16_t mapSec, const uint16_t species, const uint8_t level,
                         const uint32_t personality, const uint8_t status, const uint8_t flags)
{
    if (sBlob.count >= VITA_NUZ_MAX_RECORDS)
        return;

    VitaNuzRecord *const rec = &sBlob.records[sBlob.count++];
    rec->mapSec = mapSec;
    rec->species = species;
    rec->personality = personality;
    rec->level = level;
    rec->status = status;
    rec->flags = flags;
    rec->reserved = 0U;
    VitaNuzlocke_Save();
}

bool VitaNuzlocke_CanCatch(const uint16_t mapSec)
{
    EnsureInit();

    for (uint32_t i = 0; i < sBlob.count; i++)
    {
        const VitaNuzRecord *const rec = &sBlob.records[i];
        if ((rec->flags & VITA_NUZ_FLAG_EXEMPT_AREA) == 0U && rec->mapSec == mapSec)
            return false;
    }
    return true;
}

void VitaNuzlocke_RecordCatch(const uint16_t mapSec, const uint16_t species, const uint8_t level,
                              const uint32_t personality, const bool claimsArea)
{
    EnsureInit();
    if (species == SPECIES_NONE || species == SPECIES_EGG)
        return;
    if (claimsArea && !VitaNuzlocke_CanCatch(mapSec))
        return;
    if (personality != 0U && FindOwnedIndex(personality, species) >= 0)
        return;

    const uint8_t flags = claimsArea ? VITA_NUZ_FLAG_CLAIMS_AREA : VITA_NUZ_FLAG_EXEMPT_AREA;
    AppendRecord(mapSec, species, level, personality, VITA_NUZ_ALIVE, flags);
}

void VitaNuzlocke_RecordMiss(const uint16_t mapSec, const uint16_t species, const uint8_t level,
                             const uint32_t personality)
{
    EnsureInit();
    if (species == SPECIES_NONE || species == SPECIES_EGG)
        return;
    if (!VitaNuzlocke_CanCatch(mapSec))
        return;

    AppendRecord(mapSec, species, level, personality, VITA_NUZ_MISSED, VITA_NUZ_FLAG_CLAIMS_AREA);
}

void VitaNuzlocke_MarkDead(const uint32_t personality, const uint16_t species,
                           const uint16_t fallbackMapSec, const uint8_t fallbackLevel)
{
    EnsureInit();
    if (species == SPECIES_NONE || species == SPECIES_EGG)
        return;

    const int32_t idx = FindOwnedIndex(personality, species);
    if (idx >= 0)
    {
        VitaNuzRecord *const rec = &sBlob.records[idx];
        if (rec->status == VITA_NUZ_DEAD)
            return;
        rec->status = VITA_NUZ_DEAD;
        rec->species = species;
        if (fallbackLevel != 0U)
            rec->level = fallbackLevel;
        VitaNuzlocke_Save();
        return;
    }

    AppendRecord(fallbackMapSec, species, fallbackLevel, personality, VITA_NUZ_DEAD, VITA_NUZ_FLAG_EXEMPT_AREA);
}

bool VitaNuzlocke_IsDead(const uint32_t personality)
{
    if (personality == 0U)
        return false;
    EnsureInit();

    for (uint32_t i = 0; i < sBlob.count; i++)
    {
        const VitaNuzRecord *const rec = &sBlob.records[i];
        if (rec->status == VITA_NUZ_DEAD && rec->personality == personality)
            return true;
    }
    return false;
}

bool VitaNuzlocke_IsBlocked(const uint32_t personality)
{
    return VitaExtras_GetFast(FAST_EXTRA_NUZLOCKE) != 0 && VitaNuzlocke_IsDead(personality);
}

bool VitaNuzlocke_HasAlivePartyMon(void)
{
    for (uint32_t i = 0; i < PARTY_SIZE; i++)
    {
        struct Pokemon *const mon = &gPlayerParty[i];
        const uint16_t sp = (uint16_t)GetMonData(mon, MON_DATA_SPECIES_OR_EGG);
        if (sp == SPECIES_NONE)
            break;
        if (sp == SPECIES_EGG || GetMonData(mon, MON_DATA_IS_EGG) != 0)
            continue;
        if (GetMonData(mon, MON_DATA_HP) != 0 && !VitaNuzlocke_IsBlocked(GetMonData(mon, MON_DATA_PERSONALITY)))
            return true;
    }
    return false;
}

void VitaNuzlocke_OnWildBattleEnd(void)
{
    if (VitaExtras_GetFast(FAST_EXTRA_NUZLOCKE) == 0)
        return;
    // Do not lock Route 1 during the Oak's Parcel errand before the player receives Poke Balls.
    if (!FlagGet(FLAG_SYS_POKEDEX_GET))
        return;
    if (gBattleOutcome == B_OUTCOME_CAUGHT)
        return;
    if (gBattleTypeFlags & (BATTLE_TYPE_TRAINER | BATTLE_TYPE_LINK | BATTLE_TYPE_GHOST
                            | BATTLE_TYPE_OLD_MAN_TUTORIAL | BATTLE_TYPE_POKEDUDE
                            | BATTLE_TYPE_TRAINER_TOWER | BATTLE_TYPE_BATTLE_TOWER))
        return;

    const uint16_t mapSec = GetCurrentRegionMapSectionId();
    if (!VitaNuzlocke_CanCatch(mapSec))
        return;

    struct Pokemon *const enemy = &gEnemyParty[0];
    const uint16_t species = (uint16_t)GetMonData(enemy, MON_DATA_SPECIES);
    const uint8_t level = (uint8_t)GetMonData(enemy, MON_DATA_LEVEL);
    const uint32_t personality = GetMonData(enemy, MON_DATA_PERSONALITY);
    VitaNuzlocke_RecordMiss(mapSec, species, level, personality);
}

uint32_t VitaNuzlocke_GetRecordCount(void)
{
    EnsureInit();
    return sBlob.count;
}

const VitaNuzRecord *VitaNuzlocke_GetRecord(const uint32_t index)
{
    EnsureInit();
    if (index >= sBlob.count)
        return NULL;
    return &sBlob.records[index];
}
