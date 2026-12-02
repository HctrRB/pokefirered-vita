#ifndef GUARD_PORT_ASSETS_H
#define GUARD_PORT_ASSETS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct MapLayout;

void Port_AssetPreload(void);
void Port_RecordMainLoopIteration(void);

bool Port_IsAssetStub(const void *ptr);
const void *Port_ResolveAssetPointer(const void *ptr);
const void *Port_ResolveAssetPointerSized(const void *ptr, uint32_t expectedSize);
uint32_t Port_GetAssetSize(const void *ptr);
uint32_t Port_GetAssetSizeExact(const void *ptr);
uint32_t Port_GetWholeStubAssetSize(const void *ptr);
bool Port_LoadAssetPointerToBuffer(const void *ptr, void *dest, uint32_t maxSize);
bool Port_LoadAssetPointerToBufferSized(const void *ptr, void *dest, uint32_t exactSize);
bool Port_LoadAssetRangeToBuffer(const void *ptr, uint32_t offset, void *dest, uint32_t size);
const char *Port_GetAssetPath(const void *ptr);

bool Port_IsValidLz77Header(const void *src);
uint32_t Port_GetDecompressedAssetSize(const void *ptr);
uint32_t Port_GetSpriteFrameSize(const void *tiles, uint32_t declaredSize);
const void *Port_ResolveSpriteFramePointer(const void *tiles, uint32_t frameBytes, uint32_t offsetBytes);

const struct MapLayout *Port_GetMapLayoutById(uint16_t layoutId);
const void *Port_ResolveMapAssetPointer(const void *ptr);

const uint8_t *Port_ResolveFontPointer(const void *ptr);
const uint8_t *Port_ResolveTextPointer(const void *ptr);

#ifdef __cplusplus
}
#endif

#endif // GUARD_PORT_ASSETS_H
