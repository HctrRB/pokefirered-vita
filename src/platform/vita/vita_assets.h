#ifndef GUARD_VITA_ASSETS_H
#define GUARD_VITA_ASSETS_H

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

// Loads assets/asset_index.bin into memory so Port_ResolveAssetPointer and
// related helpers can stream and cache external INCBIN payloads on demand.
bool VitaAssets_Init(void);
void VitaAssets_Shutdown(void);

#ifdef __cplusplus
}
#endif

#endif // GUARD_VITA_ASSETS_H
