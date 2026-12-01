#include "platform/vita/vita_pak_format.h"

#include <stdlib.h>
#include <string.h>

#define VITA_PAK_MAX_ENTRIES (1u << 20)

static uint16_t ReadLe16(const uint8_t *p)
{
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t ReadLe32(const uint8_t *p)
{
    return (uint32_t)p[0]
         | ((uint32_t)p[1] << 8)
         | ((uint32_t)p[2] << 16)
         | ((uint32_t)p[3] << 24);
}

static uint64_t ReadLe64(const uint8_t *p)
{
    return (uint64_t)ReadLe32(p) | ((uint64_t)ReadLe32(p + 4) << 32);
}

static bool ReadExactAt(FILE *const fp, const uint64_t offset, void *const out, const size_t size)
{
    if (offset > (uint64_t)0x7FFFFFFFu)
        return false;
    if (fseek(fp, (long)offset, SEEK_SET) != 0)
        return false;
    return fread(out, 1, size, fp) == size;
}

uint32_t VitaPakFormat_Crc32(const void *const data, const size_t size, const uint32_t seed)
{
    const uint8_t *const bytes = (const uint8_t *)data;
    uint32_t crc = ~seed;

    for (size_t i = 0; i < size; i++)
    {
        crc ^= bytes[i];
        for (int bit = 0; bit < 8; bit++)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xEDB88320u : 0u);
    }
    return ~crc;
}

uint64_t VitaPakFormat_PathId(const char *const path)
{
    uint64_t value = 0xCBF29CE484222325ull;

    for (const uint8_t *p = (const uint8_t *)path; *p != '\0'; p++)
    {
        value ^= (uint64_t)(*p);
        value *= 0x100000001B3ull;
    }
    return value;
}

static void ParseHeader(const uint8_t *const raw, struct VitaPakHeader *const out)
{
    memcpy(out->magic, raw + 0, VITA_PAK_MAGIC_SIZE);
    out->schemaVersion = ReadLe32(raw + 8);
    out->engineAbi = ReadLe32(raw + 12);
    memcpy(out->romSha1, raw + 16, sizeof(out->romSha1));
    out->entryCount = ReadLe32(raw + 36);
    out->indexOffset = ReadLe64(raw + 40);
    out->dataOffset = ReadLe64(raw + 48);
    out->indexCrc32 = ReadLe32(raw + 56);
    out->headerCrc32 = ReadLe32(raw + 60);
    (void)ReadLe16;
}

bool VitaPakFormat_OpenPath(struct VitaPak *const pak, const char *const filePath, const uint32_t expectedAbi, const bool verifyHeaderCrc)
{
    uint8_t headerBuf[VITA_PAK_HEADER_SIZE];
    uint8_t *rawIndex = NULL;
    struct VitaPakEntry *entries = NULL;
    size_t indexBytes;

    memset(pak, 0, sizeof(*pak));
    pak->fp = fopen(filePath, "rb");
    if (pak->fp == NULL)
        return false;

    if (!ReadExactAt(pak->fp, 0, headerBuf, sizeof(headerBuf)))
        goto fail;

    ParseHeader(headerBuf, &pak->header);
    if (memcmp(pak->header.magic, VITA_PAK_MAGIC, VITA_PAK_MAGIC_SIZE) != 0)
        goto fail;
    if (pak->header.schemaVersion != VITA_PAK_SCHEMA_VERSION)
        goto fail;
    if (verifyHeaderCrc && VitaPakFormat_Crc32(headerBuf, VITA_PAK_HEADER_SIZE - 4u, 0) != pak->header.headerCrc32)
        goto fail;
    if (expectedAbi != 0u && pak->header.engineAbi != expectedAbi)
        goto fail;
    if (pak->header.entryCount == 0u || pak->header.entryCount > VITA_PAK_MAX_ENTRIES)
        goto fail;

    indexBytes = (size_t)pak->header.entryCount * VITA_PAK_ENTRY_SIZE;
    rawIndex = (uint8_t *)malloc(indexBytes);
    entries = (struct VitaPakEntry *)malloc((size_t)pak->header.entryCount * sizeof(*entries));
    if (rawIndex == NULL || entries == NULL)
        goto fail;

    if (!ReadExactAt(pak->fp, pak->header.indexOffset, rawIndex, indexBytes))
        goto fail;
    if (verifyHeaderCrc && VitaPakFormat_Crc32(rawIndex, indexBytes, 0) != pak->header.indexCrc32)
        goto fail;

    for (uint32_t i = 0; i < pak->header.entryCount; i++)
    {
        const uint8_t *const e = rawIndex + (size_t)i * VITA_PAK_ENTRY_SIZE;
        entries[i].id = ReadLe64(e + 0);
        entries[i].type = ReadLe32(e + 8);
        entries[i].flags = ReadLe32(e + 12);
        entries[i].offset = ReadLe64(e + 16);
        entries[i].storedSize = ReadLe32(e + 24);
        entries[i].rawSize = ReadLe32(e + 28);
        entries[i].crc32 = ReadLe32(e + 32);
        entries[i].reserved = ReadLe32(e + 36);
        if (i > 0u && entries[i].id <= entries[i - 1u].id)
            goto fail;
    }

    free(rawIndex);
    pak->entries = entries;
    return true;

fail:
    free(rawIndex);
    free(entries);
    if (pak->fp != NULL)
        fclose(pak->fp);
    memset(pak, 0, sizeof(*pak));
    return false;
}

void VitaPakFormat_Close(struct VitaPak *const pak)
{
    if (pak == NULL)
        return;
    free(pak->entries);
    if (pak->fp != NULL)
        fclose(pak->fp);
    memset(pak, 0, sizeof(*pak));
}

const struct VitaPakEntry *VitaPakFormat_Find(const struct VitaPak *const pak, const char *const path)
{
    uint64_t targetId;
    size_t lo;
    size_t hi;

    if (pak == NULL || pak->entries == NULL || path == NULL)
        return NULL;

    targetId = VitaPakFormat_PathId(path);
    lo = 0;
    hi = pak->header.entryCount;
    while (lo < hi)
    {
        const size_t mid = lo + (hi - lo) / 2u;
        const uint64_t id = pak->entries[mid].id;
        if (id == targetId)
            return &pak->entries[mid];
        if (id < targetId)
            lo = mid + 1u;
        else
            hi = mid;
    }
    return NULL;
}

bool VitaPakFormat_ReadPayload(const struct VitaPak *const pak, const struct VitaPakEntry *const entry, void *const outBuffer, const size_t outCapacity)
{
    if (pak == NULL || pak->fp == NULL || entry == NULL || outBuffer == NULL)
        return false;
    if ((entry->flags & VITA_PAK_FLAG_COMPRESSED) != 0u)
        return false;
    if (entry->rawSize > outCapacity || entry->storedSize != entry->rawSize)
        return false;
    if (!ReadExactAt(pak->fp, entry->offset, outBuffer, entry->storedSize))
        return false;
    if (VitaPakFormat_Crc32(outBuffer, entry->rawSize, 0) != entry->crc32)
        return false;
    return true;
}
