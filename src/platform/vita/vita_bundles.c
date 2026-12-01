#include "platform/vita/vita_bundles.h"
#include "platform/vita/vita_data.h"

#include <stdint.h>

extern uint8_t __start_vita_gamedata[];
extern uint8_t __stop_vita_gamedata[];
extern uint8_t __vita_script_blob[];
extern uint8_t __vita_script_blob_end[];
extern uint8_t __vita_song_blob[];
extern uint8_t __vita_song_blob_end[];

struct VitaBundleSpec
{
    const char *label;
    const char *binPath;
    const char *relPath;
    uint8_t *start;
    const uint8_t *end;
};

bool VitaBundles_Init(void)
{
    const struct VitaBundleSpec specs[] = {
        { "gamedata", "gamedata/gamedata.bin", "gamedata/gamedata.rel", __start_vita_gamedata, __stop_vita_gamedata },
        { "scripts",  "scripts/scripts.bin",   "scripts/scripts.rel",   __vita_script_blob,    __vita_script_blob_end },
        { "songs",    "sound/songs.bin",       "sound/songs.rel",       __vita_song_blob,      __vita_song_blob_end },
    };

    for (size_t i = 0; i < sizeof(specs) / sizeof(specs[0]); i++)
    {
        const uintptr_t startAddr = (uintptr_t)specs[i].start;
        const uintptr_t endAddr = (uintptr_t)specs[i].end;
        const size_t size = (endAddr > startAddr) ? (size_t)(endAddr - startAddr) : 0u;

        if (!VitaData_LoadBundle(specs[i].binPath, specs[i].relPath, specs[i].start, size, specs[i].label))
            return false;
    }
    return true;
}
