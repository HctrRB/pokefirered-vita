#include "platform/vita/vita_map_loader.h"
#include "platform/port_assets.h"
#include "platform/vita/vita_data.h"
#include "platform/vita/vita_platform.h"

#include <stdlib.h>

#define VITA_MAP_LAYOUT_COUNT 383u

extern const uint32_t gPortMapAssetsStart[];
extern const uint32_t gPortMapAssetsEnd[];
extern const struct MapLayout *const gMapLayouts[];

static uint8_t *sLayoutsBlob = NULL;
static size_t sLayoutsSize = 0u;

bool VitaMaps_Init(void)
{
    if (sLayoutsBlob != NULL)
        return true;

    sLayoutsBlob = VitaData_LoadAlloc("maps/layouts.bin", &sLayoutsSize);
    if (sLayoutsBlob == NULL)
    {
        VITA_LOG("[MAPS] Failed to load maps/layouts.bin\n");
        return false;
    }

    VITA_LOG("[MAPS] Loaded maps/layouts.bin (%zu bytes)\n", sLayoutsSize);
    return true;
}

void VitaMaps_Shutdown(void)
{
    free(sLayoutsBlob);
    sLayoutsBlob = NULL;
    sLayoutsSize = 0u;
}

const void *Port_ResolveMapAssetPointer(const void *const ptr)
{
    const uintptr_t addr = (uintptr_t)ptr;
    const uintptr_t start = (uintptr_t)gPortMapAssetsStart;
    const uintptr_t end = (uintptr_t)gPortMapAssetsEnd;
    const uint32_t *desc;
    uint32_t offset;
    uint32_t size;

    if (ptr == NULL || sLayoutsBlob == NULL)
        return ptr;
    if (addr < start || addr >= end)
        return ptr;
    if ((addr - start) % 12u != 0u || addr + 12u > end)
        return ptr;

    desc = (const uint32_t *)ptr;
    offset = desc[0];
    size = desc[1];
    if ((size_t)offset > sLayoutsSize || (size_t)size > sLayoutsSize - (size_t)offset)
        return ptr;

    return sLayoutsBlob + offset;
}

const struct MapLayout *Port_GetMapLayoutById(const uint16_t layoutId)
{
    if (layoutId >= 1u && layoutId <= VITA_MAP_LAYOUT_COUNT)
        return gMapLayouts[layoutId - 1u];
    return NULL;
}
