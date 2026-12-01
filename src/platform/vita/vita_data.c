#include "platform/vita/vita_data.h"
#include "platform/vita/vita_pak_format.h"
#include "platform/vita/vita_platform.h"

#include <psp2/kernel/threadmgr.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define VITA_REL_MAGIC "VITAREL\0"
#define VITA_REL_VERSION 2u
#define VITA_REL_HEADER_SIZE 36u

extern void AgbMain(void);
uint8_t __attribute__((section(".data"))) __vita_seg1_ref = 0u;

static struct VitaPak sPak;
static bool sPakOpen = false;
static bool sDataInit = false;
static SceKernelLwMutexWork sPakMutex;
static bool sPakMutexReady = false;
static char sPakPath[256];
static char sError[256];

static void SetError(const char *const msg)
{
    snprintf(sError, sizeof(sError), "%s", msg);
    VITA_LOG("[DATA] %s\n", sError);
}

static uint32_t ReadLe32(const uint8_t *const p)
{
    return (uint32_t)p[0]
         | ((uint32_t)p[1] << 8)
         | ((uint32_t)p[2] << 16)
         | ((uint32_t)p[3] << 24);
}

static bool ReadLooseFile(const char *const path, void *const outBuf, const size_t cap, size_t *const outSize)
{
    FILE *const fp = fopen(path, "rb");
    long fileSize;

    if (fp == NULL)
        return false;
    if (fseek(fp, 0, SEEK_END) != 0)
    {
        fclose(fp);
        return false;
    }
    fileSize = ftell(fp);
    if (fileSize < 0 || (size_t)fileSize > cap || fseek(fp, 0, SEEK_SET) != 0)
    {
        fclose(fp);
        return false;
    }
    if (fileSize > 0 && fread(outBuf, 1, (size_t)fileSize, fp) != (size_t)fileSize)
    {
        fclose(fp);
        return false;
    }
    fclose(fp);
    if (outSize != NULL)
        *outSize = (size_t)fileSize;
    return true;
}

static uint8_t *AllocLooseFile(const char *const relPath, size_t *const outSize)
{
    static const char *const prefixes[] = { "app0:", VITA_DATA_DIR, "" };
    char fullPath[256];

    for (size_t i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); i++)
    {
        FILE *fp;
        long fileSize;
        uint8_t *buf;

        snprintf(fullPath, sizeof(fullPath), "%s%s", prefixes[i], relPath);
        fp = fopen(fullPath, "rb");
        if (fp == NULL)
            continue;
        if (fseek(fp, 0, SEEK_END) != 0 || (fileSize = ftell(fp)) < 0 || fseek(fp, 0, SEEK_SET) != 0)
        {
            fclose(fp);
            continue;
        }
        buf = (uint8_t *)malloc((size_t)(fileSize > 0 ? fileSize : 1));
        if (buf == NULL)
        {
            fclose(fp);
            return NULL;
        }
        if (fileSize > 0 && fread(buf, 1, (size_t)fileSize, fp) != (size_t)fileSize)
        {
            free(buf);
            fclose(fp);
            continue;
        }
        fclose(fp);
        if (outSize != NULL)
            *outSize = (size_t)fileSize;
        return buf;
    }
    return NULL;
}

static bool StatLooseFile(const char *const relPath, size_t *const outSize)
{
    static const char *const prefixes[] = { "app0:", VITA_DATA_DIR, "" };
    char fullPath[256];

    for (size_t i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); i++)
    {
        FILE *fp;
        long fileSize;

        snprintf(fullPath, sizeof(fullPath), "%s%s", prefixes[i], relPath);
        fp = fopen(fullPath, "rb");
        if (fp == NULL)
            continue;
        if (fseek(fp, 0, SEEK_END) == 0 && (fileSize = ftell(fp)) >= 0)
        {
            fclose(fp);
            if (outSize != NULL)
                *outSize = (size_t)fileSize;
            return true;
        }
        fclose(fp);
    }
    return false;
}

static bool ReadLooseTo(const char *const relPath, void *const outBuf, const size_t cap, size_t *const outSize)
{
    static const char *const prefixes[] = { "app0:", VITA_DATA_DIR, "" };
    char fullPath[256];

    for (size_t i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); i++)
    {
        snprintf(fullPath, sizeof(fullPath), "%s%s", prefixes[i], relPath);
        if (ReadLooseFile(fullPath, outBuf, cap, outSize))
            return true;
    }
    return false;
}

static bool ReadExpectedAbi(uint32_t *const outAbi)
{
    uint8_t abiBytes[4];
    size_t got = 0;

    if (!ReadLooseTo("engine/abi.bin", abiBytes, sizeof(abiBytes), &got) || got != 4u)
        return false;
    *outAbi = ReadLe32(abiBytes);
    return true;
}

static bool FileExists(const char *const path)
{
    FILE *const fp = fopen(path, "rb");
    if (fp == NULL)
        return false;
    fclose(fp);
    return true;
}

bool VitaData_Init(void)
{
    static const char *const pakCandidates[] = {
        "app0:fireredvita.pak",
        VITA_DATA_DIR "fireredvita.pak",
        "fireredvita.pak",
    };
    uint32_t expectedAbi = 0u;
    bool haveAbi;

    if (sDataInit)
        return sError[0] == '\0';

    sError[0] = '\0';
    if (!sPakMutexReady)
    {
        if (sceKernelCreateLwMutex(&sPakMutex, "VitaPakMutex", 0, 0, NULL) < 0)
        {
            SetError("Failed to create VitaPak mutex.");
            return false;
        }
        sPakMutexReady = true;
    }

    haveAbi = ReadExpectedAbi(&expectedAbi);
    for (size_t i = 0; i < sizeof(pakCandidates) / sizeof(pakCandidates[0]); i++)
    {
        if (!FileExists(pakCandidates[i]))
            continue;

        if (!VitaPakFormat_OpenPath(&sPak, pakCandidates[i], haveAbi ? expectedAbi : 0u, true))
        {
            char msg[256];
            snprintf(msg, sizeof(msg),
                     "Data pack '%s' failed validation (ABI/CRC mismatch with this build).",
                     pakCandidates[i]);
            SetError(msg);
            sDataInit = true;
            return false;
        }

        sPakOpen = true;
        snprintf(sPakPath, sizeof(sPakPath), "%s", pakCandidates[i]);
        VITA_LOG("[DATA] Mounted %s (%u entries, ABI %08x)\n",
                 sPakPath, (unsigned)sPak.header.entryCount, (unsigned)sPak.header.engineAbi);
        sDataInit = true;
        return true;
    }

    // Allow loose files in development mode only if gamedata/gamedata.bin is reachable.
    if (StatLooseFile("gamedata/gamedata.bin", NULL))
    {
        sPakPath[0] = '\0';
        VITA_LOG("[DATA] No fireredvita.pak found; using loose game data.\n");
        sDataInit = true;
        return true;
    }

    SetError("Missing fireredvita.pak (checked app0: and ux0:data/FRVITA/). Reinstall the VPK or copy fireredvita.pak.");
    sDataInit = true;
    return false;
}

void VitaData_Shutdown(void)
{
    if (sPakMutexReady)
        sceKernelLockLwMutex(&sPakMutex, 1, NULL);
    if (sPakOpen)
    {
        VitaPakFormat_Close(&sPak);
        sPakOpen = false;
    }
    if (sPakMutexReady)
    {
        sceKernelUnlockLwMutex(&sPakMutex, 1);
        sceKernelDeleteLwMutex(&sPakMutex);
        sPakMutexReady = false;
    }
    sDataInit = false;
    sPakPath[0] = '\0';
}

bool VitaData_HasPak(void)
{
    return sPakOpen;
}

const char *VitaData_PakPath(void)
{
    return sPakPath;
}

const char *VitaData_Error(void)
{
    return sError;
}

uint8_t *VitaData_LoadAlloc(const char *const relPath, size_t *const outSize)
{
    if (outSize != NULL)
        *outSize = 0;
    if (relPath == NULL || relPath[0] == '\0')
        return NULL;

    if (sPakOpen && sPakMutexReady)
    {
        const struct VitaPakEntry *const entry = VitaPakFormat_Find(&sPak, relPath);
        if (entry != NULL)
        {
            uint8_t *const buf = (uint8_t *)malloc(entry->rawSize > 0u ? entry->rawSize : 1u);
            bool ok;

            if (buf == NULL)
                return NULL;
            sceKernelLockLwMutex(&sPakMutex, 1, NULL);
            ok = VitaPakFormat_ReadPayload(&sPak, entry, buf, entry->rawSize);
            sceKernelUnlockLwMutex(&sPakMutex, 1);
            if (!ok)
            {
                free(buf);
                return NULL;
            }
            if (outSize != NULL)
                *outSize = entry->rawSize;
            return buf;
        }
    }

    return AllocLooseFile(relPath, outSize);
}

bool VitaData_ReadTo(const char *const relPath, void *const outBuffer, const size_t outCapacity, size_t *const outSize)
{
    if (outSize != NULL)
        *outSize = 0;
    if (relPath == NULL || outBuffer == NULL)
        return false;

    if (sPakOpen && sPakMutexReady)
    {
        const struct VitaPakEntry *const entry = VitaPakFormat_Find(&sPak, relPath);
        if (entry != NULL)
        {
            bool ok;
            if (entry->rawSize > outCapacity)
                return false;
            sceKernelLockLwMutex(&sPakMutex, 1, NULL);
            ok = VitaPakFormat_ReadPayload(&sPak, entry, outBuffer, outCapacity);
            sceKernelUnlockLwMutex(&sPakMutex, 1);
            if (ok && outSize != NULL)
                *outSize = entry->rawSize;
            return ok;
        }
    }

    return ReadLooseTo(relPath, outBuffer, outCapacity, outSize);
}

bool VitaData_ReadRange(const char *const relPath, const uint64_t offset, void *const outBuffer, const size_t len)
{
    static const char *const prefixes[] = { "app0:", VITA_DATA_DIR, "" };
    char fullPath[256];

    if (relPath == NULL || outBuffer == NULL || len == 0u)
        return len == 0u;

    if (sPakOpen && sPakMutexReady)
    {
        const struct VitaPakEntry *const entry = VitaPakFormat_Find(&sPak, relPath);
        if (entry != NULL)
        {
            uint64_t absOffset;
            bool ok = false;

            if ((entry->flags & VITA_PAK_FLAG_COMPRESSED) != 0u || entry->storedSize != entry->rawSize)
                return false;
            if (offset > entry->rawSize || len > (size_t)(entry->rawSize - offset))
                return false;
            absOffset = entry->offset + offset;
            if (absOffset > (uint64_t)0x7FFFFFFFu)
                return false;

            sceKernelLockLwMutex(&sPakMutex, 1, NULL);
            if (fseek(sPak.fp, (long)absOffset, SEEK_SET) == 0)
                ok = (fread(outBuffer, 1, len, sPak.fp) == len);
            sceKernelUnlockLwMutex(&sPakMutex, 1);
            return ok;
        }
    }

    for (size_t i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); i++)
    {
        FILE *fp;
        bool ok = false;

        snprintf(fullPath, sizeof(fullPath), "%s%s", prefixes[i], relPath);
        fp = fopen(fullPath, "rb");
        if (fp == NULL)
            continue;
        if (offset <= (uint64_t)0x7FFFFFFFu && fseek(fp, (long)offset, SEEK_SET) == 0)
            ok = (fread(outBuffer, 1, len, fp) == len);
        fclose(fp);
        if (ok)
            return true;
    }
    return false;
}

bool VitaData_Stat(const char *const relPath, size_t *const outSize)
{
    if (outSize != NULL)
        *outSize = 0;
    if (relPath == NULL)
        return false;

    if (sPakOpen)
    {
        const struct VitaPakEntry *const entry = VitaPakFormat_Find(&sPak, relPath);
        if (entry != NULL)
        {
            if (outSize != NULL)
                *outSize = entry->rawSize;
            return true;
        }
    }

    return StatLooseFile(relPath, outSize);
}

static bool ApplyRelocList(uint8_t *const base, const size_t payloadSize, const uint8_t *const entries, const uint32_t count, const uint32_t delta)
{
    for (uint32_t i = 0; i < count; i++)
    {
        const uint32_t off = ReadLe32(entries + (size_t)i * 4u);
        uint32_t word = 0u;

        if ((size_t)off + 4u > payloadSize)
            return false;
        memcpy(&word, base + off, sizeof(word));
        word += delta;
        memcpy(base + off, &word, sizeof(word));
    }
    return true;
}

bool VitaData_LoadBundle(const char *const binRelPath, const char *const relRelPath, void *const targetBase, const size_t targetSize, const char *const label)
{
    size_t binReadSize = 0;
    size_t relSize = 0;
    uint8_t *relBlob = NULL;
    uint32_t version;
    uint32_t payloadSize;
    uint32_t seg0RefLinkAddr;
    uint32_t seg1RefLinkAddr;
    uint32_t internalCount;
    uint32_t seg0ExternalCount;
    uint32_t seg1ExternalCount;
    uint64_t expectedRelSize;
    uint32_t internalDelta;
    uint32_t seg0Delta;
    uint32_t seg1Delta;
    const uint8_t *cursor;
    uint8_t *const baseBytes = (uint8_t *)targetBase;

    if (targetSize == 0u)
        return true;
    if (targetBase == NULL)
    {
        SetError("Null target buffer for bundle.");
        return false;
    }

    if (!VitaData_ReadTo(binRelPath, targetBase, targetSize, &binReadSize) || binReadSize != targetSize)
    {
        char msg[256];
        snprintf(msg, sizeof(msg), "%s payload '%s' size mismatch (got %zu, expected %zu).",
                 label, binRelPath, binReadSize, targetSize);
        SetError(msg);
        return false;
    }

    relBlob = VitaData_LoadAlloc(relRelPath, &relSize);
    if (relBlob == NULL || relSize < VITA_REL_HEADER_SIZE)
    {
        free(relBlob);
        char msg[256];
        snprintf(msg, sizeof(msg), "%s relocations '%s' missing or truncated.", label, relRelPath);
        SetError(msg);
        return false;
    }

    if (memcmp(relBlob, VITA_REL_MAGIC, 8) != 0)
    {
        free(relBlob);
        SetError("Invalid relocation header magic.");
        return false;
    }

    version = ReadLe32(relBlob + 8);
    payloadSize = ReadLe32(relBlob + 12);
    seg0RefLinkAddr = ReadLe32(relBlob + 16);
    seg1RefLinkAddr = ReadLe32(relBlob + 20);
    internalCount = ReadLe32(relBlob + 24);
    seg0ExternalCount = ReadLe32(relBlob + 28);
    seg1ExternalCount = ReadLe32(relBlob + 32);

    expectedRelSize = (uint64_t)VITA_REL_HEADER_SIZE
                    + ((uint64_t)internalCount + seg0ExternalCount + seg1ExternalCount) * 4ull;
    if (version != VITA_REL_VERSION || payloadSize != targetSize || (uint64_t)relSize != expectedRelSize)
    {
        free(relBlob);
        char msg[256];
        snprintf(msg, sizeof(msg), "%s relocation table header mismatch (ver=%u payload=%u expected=%zu).",
                 label, (unsigned)version, (unsigned)payloadSize, targetSize);
        SetError(msg);
        return false;
    }

    internalDelta = (uint32_t)(uintptr_t)baseBytes;
    seg0Delta = (uint32_t)((uintptr_t)&AgbMain - seg0RefLinkAddr);
    seg1Delta = (uint32_t)((uintptr_t)&__vita_seg1_ref - seg1RefLinkAddr);
    cursor = relBlob + VITA_REL_HEADER_SIZE;

    if (!ApplyRelocList(baseBytes, targetSize, cursor, internalCount, internalDelta)
     || !ApplyRelocList(baseBytes, targetSize, cursor + (size_t)internalCount * 4u, seg0ExternalCount, seg0Delta)
     || !ApplyRelocList(baseBytes, targetSize, cursor + ((size_t)internalCount + seg0ExternalCount) * 4u, seg1ExternalCount, seg1Delta))
    {
        free(relBlob);
        SetError("Out-of-bounds relocation entry.");
        return false;
    }

    free(relBlob);
    VITA_LOG("[DATA] Loaded %s (%zu bytes, rel=%u/%u/%u)\n",
             label, targetSize, (unsigned)internalCount, (unsigned)seg0ExternalCount, (unsigned)seg1ExternalCount);
    return true;
}
