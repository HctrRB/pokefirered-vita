#ifndef GUARD_VITA_PAK_FORMAT_H
#define GUARD_VITA_PAK_FORMAT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#define VITA_PAK_MAGIC "EM3DPAK\0"
#define VITA_PAK_MAGIC_SIZE 8u
#define VITA_PAK_SCHEMA_VERSION 1u
#define VITA_PAK_HEADER_SIZE 64u
#define VITA_PAK_ENTRY_SIZE 40u
#define VITA_PAK_FLAG_COMPRESSED (1u << 0)

struct VitaPakHeader
{
    uint8_t magic[VITA_PAK_MAGIC_SIZE];
    uint32_t schemaVersion;
    uint32_t engineAbi;
    uint8_t romSha1[20];
    uint32_t entryCount;
    uint64_t indexOffset;
    uint64_t dataOffset;
    uint32_t indexCrc32;
    uint32_t headerCrc32;
};

struct VitaPakEntry
{
    uint64_t id;
    uint32_t type;
    uint32_t flags;
    uint64_t offset;
    uint32_t storedSize;
    uint32_t rawSize;
    uint32_t crc32;
    uint32_t reserved;
};

struct VitaPak
{
    FILE *fp;
    struct VitaPakHeader header;
    struct VitaPakEntry *entries;
};

uint32_t VitaPakFormat_Crc32(const void *data, size_t size, uint32_t seed);
uint64_t VitaPakFormat_PathId(const char *path);

bool VitaPakFormat_OpenPath(struct VitaPak *pak, const char *filePath, uint32_t expectedAbi, bool verifyHeaderCrc);
void VitaPakFormat_Close(struct VitaPak *pak);
const struct VitaPakEntry *VitaPakFormat_Find(const struct VitaPak *pak, const char *path);
bool VitaPakFormat_ReadPayload(const struct VitaPak *pak, const struct VitaPakEntry *entry, void *outBuffer, size_t outCapacity);

#endif // GUARD_VITA_PAK_FORMAT_H
