#ifndef GUARD_VITA_BUNDLES_H
#define GUARD_VITA_BUNDLES_H

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

// Loads and relocates .vita_gamedata, scripts, and songs from emeraldvita.pak.
// Must run before VitaReset_TakeBootSnapshot and AgbMain startup.
bool VitaBundles_Init(void);

#ifdef __cplusplus
}
#endif

#endif // GUARD_VITA_BUNDLES_H
