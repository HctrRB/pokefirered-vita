#ifndef GUARD_VITA_DATA_H
#define GUARD_VITA_DATA_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Initializes the external data pack reader (app0:fireredvita.pak or ux0:data/FRVITA/fireredvita.pak)
// and validates engine/abi.bin when present. Returns false on missing/corrupt pack (see VitaData_Error()).
bool VitaData_Init(void);
void VitaData_Shutdown(void);

// Returns true if game assets are loaded from fireredvita.pak (false if loose files only).
bool VitaData_HasPak(void);
const char *VitaData_PakPath(void);
const char *VitaData_Error(void);

// Loads an asset payload into a newly malloc'd buffer (caller frees). Returns NULL if absent or invalid.
uint8_t *VitaData_LoadAlloc(const char *relPath, size_t *outSize);

// Reads a verified full payload into caller buffer (preferred over LoadAlloc when max capacity is known).
bool VitaData_ReadTo(const char *relPath, void *outBuffer, size_t outCapacity, size_t *outSize);

// Reads an arbitrary byte range [offset, offset + len) from a pack entry or loose file. Thread-safe.
bool VitaData_ReadRange(const char *relPath, uint64_t offset, void *outBuffer, size_t len);

// Returns payload size without allocating if the file exists in pack or loose storage.
bool VitaData_Stat(const char *relPath, size_t *outSize);

// Loads a linked blob (gamedata.bin, scripts.bin, songs.bin) into its reserved NOLOAD/BSS buffer
// and applies internal + Segment 0 / Segment 1 ASLR relocations from its .rel companion.
bool VitaData_LoadBundle(const char *binRelPath, const char *relRelPath, void *targetBase, size_t targetSize, const char *label);

#ifdef __cplusplus
}
#endif

#endif // GUARD_VITA_DATA_H
