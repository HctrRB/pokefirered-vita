#ifndef GUARD_VITA_MAP_LOADER_H
#define GUARD_VITA_MAP_LOADER_H

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

// Loads maps/layouts.bin into resident memory so Port_ResolveMapAssetPointer
// and Port_GetMapLayoutById remain wait-free across Core 0, Core 1, and Core 2.
bool VitaMaps_Init(void);
void VitaMaps_Shutdown(void);

#ifdef __cplusplus
}
#endif

#endif // GUARD_VITA_MAP_LOADER_H
