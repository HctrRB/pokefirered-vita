#include "platform/vita/vita_assets.h"
#include "platform/port_assets.h"
#include "platform/vita/vita_data.h"
#include "platform/vita/vita_platform.h"

#include <psp2/kernel/threadmgr.h>
#include <stdlib.h>
#include <string.h>

#define VITA_ASSET_MAGIC "VAID"
#define VITA_ASSET_VERSION 1u
#define VITA_ASSET_HEADER_SIZE 24u
#define VITA_ASSET_RECORD_SIZE 20u
#define VITA_ASSET_PART_SIZE 8u
#define VITA_ASSET_LZ77_MAGIC 0x10u

extern uint8_t __vita_seg1_ref;
extern uint8_t __start_vita_gamedata[];
extern uint8_t __stop_vita_gamedata[];

struct VitaAssetRecord
{
    uint32_t stubRelSeg1;
    uint32_t stubSize;
    uint32_t partStart;
    uint16_t partCount;
    uint16_t flags;
    uint32_t totalRawSize;
};

struct VitaAssetPart
{
    uint32_t pathOffset;
    uint32_t size;
};

static struct VitaAssetRecord *sRecords = NULL;
static struct VitaAssetPart *sParts = NULL;
static char *sStrings = NULL;
static uint8_t **sPayloads = NULL;
static uint32_t sRecordCount = 0u;
static uint32_t sPartCount = 0u;
static uint32_t sStringsSize = 0u;
static size_t sCachedBytes = 0u;
static SceKernelLwMutexWork sCacheMutex;
static bool sCacheMutexReady = false;
static bool sInitialized = false;

static uint16_t ReadLe16(const uint8_t *const p)
{
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t ReadLe32(const uint8_t *const p)
{
    return (uint32_t)p[0]
         | ((uint32_t)p[1] << 8)
         | ((uint32_t)p[2] << 16)
         | ((uint32_t)p[3] << 24);
}

static const struct VitaAssetRecord *FindRecord(const void *const ptr, uint32_t *const outIndex, uint32_t *const outInterior)
{
    const uintptr_t addr = (uintptr_t)ptr;
    const uintptr_t segStart = (uintptr_t)__start_vita_gamedata;
    const uintptr_t segEnd = (uintptr_t)__stop_vita_gamedata;
    uint32_t key;
    size_t lo;
    size_t hi;

    if (!sInitialized || ptr == NULL || sRecordCount == 0u)
        return NULL;
    if (addr < segStart || addr >= segEnd)
        return NULL;

    key = (uint32_t)(addr - (uintptr_t)&__vita_seg1_ref);
    lo = 0u;
    hi = sRecordCount;
    while (lo < hi)
    {
        const size_t mid = lo + (hi - lo) / 2u;
        if (sRecords[mid].stubRelSeg1 <= key)
            lo = mid + 1u;
        else
            hi = mid;
    }

    if (lo == 0u)
        return NULL;

    const uint32_t idx = (uint32_t)(lo - 1u);
    const struct VitaAssetRecord *const rec = &sRecords[idx];
    const uint32_t interior = key - rec->stubRelSeg1;
    const uint32_t window = rec->stubSize > 0u ? rec->stubSize : 1u;

    if (interior >= window)
        return NULL;

    if (outIndex != NULL)
        *outIndex = idx;
    if (outInterior != NULL)
        *outInterior = interior;
    return rec;
}

static bool LoadRecordParts(const struct VitaAssetRecord *const rec, uint8_t *const dst)
{
    size_t cursor = 0u;

    for (uint32_t i = 0u; i < rec->partCount; i++)
    {
        const struct VitaAssetPart *const part = &sParts[rec->partStart + i];
        const char *const relPath = sStrings + part->pathOffset;
        size_t got = 0u;

        if (cursor + part->size > rec->totalRawSize)
            return false;
        if (!VitaData_ReadTo(relPath, dst + cursor, part->size, &got) || got != part->size)
        {
            VITA_LOG("[ASSETS] Failed to load %s (got %zu, expected %u)\n",
                     relPath, got, (unsigned)part->size);
            return false;
        }
        cursor += part->size;
    }
    return cursor == rec->totalRawSize;
}

static const uint8_t *EnsureCached(const uint32_t idx)
{
    const struct VitaAssetRecord *const rec = &sRecords[idx];
    uint8_t *payload = __atomic_load_n(&sPayloads[idx], __ATOMIC_ACQUIRE);

    if (payload != NULL)
        return payload;

    sceKernelLockLwMutex(&sCacheMutex, 1, NULL);
    payload = __atomic_load_n(&sPayloads[idx], __ATOMIC_RELAXED);
    if (payload == NULL)
    {
        uint8_t *const buf = (uint8_t *)malloc(rec->totalRawSize > 0u ? rec->totalRawSize : 1u);
        if (buf != NULL && LoadRecordParts(rec, buf))
        {
            __atomic_store_n(&sPayloads[idx], buf, __ATOMIC_RELEASE);
            sCachedBytes += rec->totalRawSize;
            payload = buf;
        }
        else
        {
            free(buf);
            payload = NULL;
        }
    }
    sceKernelUnlockLwMutex(&sCacheMutex, 1);
    return payload;
}

bool VitaAssets_Init(void)
{
    size_t blobSize = 0u;
    uint8_t *blob = NULL;
    uint32_t version;
    uint32_t recCount;
    uint32_t partCount;
    uint32_t strSize;
    uint64_t expectedSize;
    const uint8_t *cursor;

    if (sInitialized)
        return true;

    if (!sCacheMutexReady)
    {
        if (sceKernelCreateLwMutex(&sCacheMutex, "VitaAssetCacheMutex", 0, 0, NULL) < 0)
            return false;
        sCacheMutexReady = true;
    }

    blob = VitaData_LoadAlloc("assets/asset_index.bin", &blobSize);
    if (blob == NULL || blobSize < VITA_ASSET_HEADER_SIZE)
    {
        VITA_LOG("[ASSETS] Missing or truncated assets/asset_index.bin\n");
        free(blob);
        return false;
    }

    if (memcmp(blob, VITA_ASSET_MAGIC, 4) != 0)
    {
        VITA_LOG("[ASSETS] Invalid magic in assets/asset_index.bin\n");
        free(blob);
        return false;
    }

    version = ReadLe32(blob + 4);
    (void)ReadLe32(blob + 8); // seg1RefLinkAddr recorded for tooling audit
    recCount = ReadLe32(blob + 12);
    partCount = ReadLe32(blob + 16);
    strSize = ReadLe32(blob + 20);
    expectedSize = (uint64_t)VITA_ASSET_HEADER_SIZE
                 + (uint64_t)recCount * VITA_ASSET_RECORD_SIZE
                 + (uint64_t)partCount * VITA_ASSET_PART_SIZE
                 + (uint64_t)strSize;

    if (version != VITA_ASSET_VERSION || (uint64_t)blobSize != expectedSize || strSize == 0u)
    {
        VITA_LOG("[ASSETS] Malformed asset_index.bin header\n");
        free(blob);
        return false;
    }

    sRecords = (struct VitaAssetRecord *)calloc(recCount > 0u ? recCount : 1u, sizeof(*sRecords));
    sParts = (struct VitaAssetPart *)calloc(partCount > 0u ? partCount : 1u, sizeof(*sParts));
    sStrings = (char *)malloc(strSize);
    sPayloads = (uint8_t **)calloc(recCount > 0u ? recCount : 1u, sizeof(*sPayloads));
    if (sRecords == NULL || sParts == NULL || sStrings == NULL || sPayloads == NULL)
    {
        free(blob);
        VitaAssets_Shutdown();
        return false;
    }

    cursor = blob + VITA_ASSET_HEADER_SIZE;
    for (uint32_t i = 0u; i < recCount; i++, cursor += VITA_ASSET_RECORD_SIZE)
    {
        sRecords[i].stubRelSeg1 = ReadLe32(cursor + 0);
        sRecords[i].stubSize = ReadLe32(cursor + 4);
        sRecords[i].partStart = ReadLe32(cursor + 8);
        sRecords[i].partCount = ReadLe16(cursor + 12);
        sRecords[i].flags = ReadLe16(cursor + 14);
        sRecords[i].totalRawSize = ReadLe32(cursor + 16);
        if ((uint64_t)sRecords[i].partStart + sRecords[i].partCount > partCount)
        {
            free(blob);
            VitaAssets_Shutdown();
            return false;
        }
        if (i > 0u && sRecords[i].stubRelSeg1 < sRecords[i - 1u].stubRelSeg1)
        {
            free(blob);
            VitaAssets_Shutdown();
            return false;
        }
    }

    for (uint32_t i = 0u; i < partCount; i++, cursor += VITA_ASSET_PART_SIZE)
    {
        sParts[i].pathOffset = ReadLe32(cursor + 0);
        sParts[i].size = ReadLe32(cursor + 4);
        if (sParts[i].pathOffset >= strSize)
        {
            free(blob);
            VitaAssets_Shutdown();
            return false;
        }
    }

    memcpy(sStrings, cursor, strSize);
    sStrings[strSize - 1u] = '\0';

    sRecordCount = recCount;
    sPartCount = partCount;
    sStringsSize = strSize;
    sCachedBytes = 0u;
    sInitialized = true;

    free(blob);
    VITA_LOG("[ASSETS] Index ready: %u records, %u parts\n", (unsigned)recCount, (unsigned)partCount);
    return true;
}

void VitaAssets_Shutdown(void)
{
    if (sPayloads != NULL)
    {
        for (uint32_t i = 0u; i < sRecordCount; i++)
            free(sPayloads[i]);
        free(sPayloads);
        sPayloads = NULL;
    }
    free(sRecords);
    free(sParts);
    free(sStrings);
    sRecords = NULL;
    sParts = NULL;
    sStrings = NULL;
    sRecordCount = 0u;
    sPartCount = 0u;
    sStringsSize = 0u;
    sCachedBytes = 0u;
    sInitialized = false;

    if (sCacheMutexReady)
    {
        sceKernelDeleteLwMutex(&sCacheMutex);
        sCacheMutexReady = false;
    }
}

void Port_AssetPreload(void)
{
    (void)VitaAssets_Init();
}

void Port_RecordMainLoopIteration(void)
{
    /* All external INCBIN payloads combined are ~4.4 MiB, so retaining cached
     * entries in memory prevents any cross-core use-after-free while Core 0/2 run. */
}

bool Port_IsAssetStub(const void *const ptr)
{
    return FindRecord(ptr, NULL, NULL) != NULL;
}

const void *Port_ResolveAssetPointer(const void *const ptr)
{
    const void *const mapped = Port_ResolveMapAssetPointer(ptr);
    uint32_t idx = 0u;
    uint32_t interior = 0u;
    const struct VitaAssetRecord *rec;
    const uint8_t *payload;

    if (mapped != ptr)
        return mapped;

    rec = FindRecord(ptr, &idx, &interior);
    if (rec == NULL)
        return ptr;

    payload = EnsureCached(idx);
    if (payload == NULL || interior >= rec->totalRawSize)
        return ptr;
    return payload + interior;
}

const void *Port_ResolveAssetPointerSized(const void *const ptr, const uint32_t expectedSize)
{
    (void)expectedSize;
    return Port_ResolveAssetPointer(ptr);
}

uint32_t Port_GetAssetSize(const void *const ptr)
{
    return Port_GetAssetSizeExact(ptr);
}

uint32_t Port_GetAssetSizeExact(const void *const ptr)
{
    const void *const mapped = Port_ResolveMapAssetPointer(ptr);
    uint32_t interior = 0u;
    const struct VitaAssetRecord *rec;

    if (mapped != ptr)
        return ((const uint32_t *)ptr)[1];

    rec = FindRecord(ptr, NULL, &interior);
    if (rec == NULL || interior >= rec->totalRawSize)
        return 0u;
    return rec->totalRawSize - interior;
}

uint32_t Port_GetWholeStubAssetSize(const void *const ptr)
{
    uint32_t interior = 0u;
    const struct VitaAssetRecord *const rec = FindRecord(ptr, NULL, &interior);

    /* Expand sizeof(stub) == sizeof(u16) only when ptr is the exact base of a 1-element u16 stub. */
    if (rec == NULL || interior != 0u || rec->stubSize != sizeof(uint16_t))
        return 0u;
    return rec->totalRawSize;
}

bool Port_LoadAssetPointerToBuffer(const void *const ptr, void *const dest, const uint32_t maxSize)
{
    const uint32_t assetSize = Port_GetAssetSizeExact(ptr);
    uint32_t copyBytes;

    if (assetSize == 0u || dest == NULL || maxSize == 0u)
        return false;

    copyBytes = (assetSize < maxSize) ? assetSize : maxSize;
    return Port_LoadAssetRangeToBuffer(ptr, 0u, dest, copyBytes);
}

bool Port_LoadAssetPointerToBufferSized(const void *const ptr, void *const dest, const uint32_t exactSize)
{
    const uint32_t assetSize = Port_GetAssetSizeExact(ptr);

    if (assetSize == 0u || exactSize != assetSize || dest == NULL)
        return false;

    return Port_LoadAssetRangeToBuffer(ptr, 0u, dest, exactSize);
}

bool Port_LoadAssetRangeToBuffer(const void *const ptr, const uint32_t offset, void *const dest, const uint32_t size)
{
    const void *const mapped = Port_ResolveMapAssetPointer(ptr);
    uint32_t idx = 0u;
    uint32_t interior = 0u;
    const struct VitaAssetRecord *rec;
    uint8_t *cached;
    uint64_t relOffset;
    uint32_t remaining;
    uint8_t *out = (uint8_t *)dest;

    if (dest == NULL || size == 0u)
        return size == 0u;

    if (mapped != ptr)
    {
        const uint32_t mapSize = ((const uint32_t *)ptr)[1];
        if (offset > mapSize || size > mapSize - offset)
            return false;
        memcpy(dest, (const uint8_t *)mapped + offset, size);
        return true;
    }

    rec = FindRecord(ptr, &idx, &interior);
    if (rec == NULL)
        return false;

    relOffset = (uint64_t)interior + offset;
    if (relOffset > rec->totalRawSize || size > rec->totalRawSize - relOffset)
        return false;

    cached = __atomic_load_n(&sPayloads[idx], __ATOMIC_ACQUIRE);
    if (cached != NULL)
    {
        memcpy(dest, cached + relOffset, size);
        return true;
    }

    remaining = size;
    for (uint32_t i = 0u; i < rec->partCount && remaining > 0u; i++)
    {
        const struct VitaAssetPart *const part = &sParts[rec->partStart + i];
        if (relOffset >= part->size)
        {
            relOffset -= part->size;
            continue;
        }

        const uint32_t take = (remaining < (uint32_t)(part->size - relOffset))
                            ? remaining
                            : (uint32_t)(part->size - relOffset);
        if (!VitaData_ReadRange(sStrings + part->pathOffset, relOffset, out, take))
            return false;
        out += take;
        remaining -= take;
        relOffset = 0u;
    }

    return remaining == 0u;
}

const char *Port_GetAssetPath(const void *const ptr)
{
    const struct VitaAssetRecord *const rec = FindRecord(ptr, NULL, NULL);

    if (rec == NULL || rec->partCount == 0u)
        return NULL;
    return sStrings + sParts[rec->partStart].pathOffset;
}

bool Port_IsValidLz77Header(const void *const src)
{
    const uint8_t *const bytes = (const uint8_t *)src;
    uint32_t decompressedSize;

    if (bytes == NULL || bytes[0] != VITA_ASSET_LZ77_MAGIC)
        return false;

    decompressedSize = ((uint32_t)bytes[3] << 16) | ((uint32_t)bytes[2] << 8) | bytes[1];
    return decompressedSize != 0u;
}

uint32_t Port_GetDecompressedAssetSize(const void *const ptr)
{
    uint8_t header[4];

    if (Port_GetAssetSizeExact(ptr) < 4u)
        return 0u;
    if (!Port_LoadAssetRangeToBuffer(ptr, 0u, header, sizeof(header)))
        return 0u;

    return ((uint32_t)header[3] << 16) | ((uint32_t)header[2] << 8) | header[1];
}

uint32_t Port_GetSpriteFrameSize(const void *const tiles, const uint32_t declaredSize)
{
    const uint32_t assetSize = Port_GetAssetSizeExact(tiles);

    if (declaredSize < 32u && assetSize != 0u)
        return assetSize;
    return declaredSize;
}

const void *Port_ResolveSpriteFramePointer(const void *const tiles, const uint32_t frameBytes, const uint32_t offsetBytes)
{
    const uint8_t *const base = (const uint8_t *)Port_ResolveAssetPointer(tiles);
    const uint32_t assetSize = Port_GetAssetSizeExact(tiles);

    if (assetSize != 0u && ((uint64_t)offsetBytes + frameBytes > assetSize))
        return NULL;
    return base + offsetBytes;
}

const uint8_t *Port_ResolveFontPointer(const void *const ptr)
{
    return (const uint8_t *)Port_ResolveAssetPointer(ptr);
}

const uint8_t *Port_ResolveTextPointer(const void *const ptr)
{
    return (const uint8_t *)Port_ResolveAssetPointer(ptr);
}
