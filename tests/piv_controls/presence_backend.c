/* Test executable only: explicit, consumable hardware-presence fixtures.
 * No APDU command or input endpoint is added to the production application. */
#include <stdio.h>
#include <string.h>
#include "apdu.h"
#include "presence.h"

int piv_wait_for_presence(uint32_t epoch, uint64_t *confirmed_at) {
    (void)epoch;
    FILE *file = fopen("piv-presence-events", "rb");
    if (!file) return 1;
    char input[4096] = {0};
    size_t size = fread(input, 1, sizeof(input) - 1, file);
    fclose(file);
    char *next = memchr(input, '\n', size);
    if (!next) return 1;
    *next++ = 0;
    file = fopen("piv-presence-events", "wb");
    if (!file) return 1;
    size_t remaining = size - (size_t)(next - input);
    bool saved = fwrite(next, 1, remaining, file) == remaining;
    fclose(file);
    if (!saved) return 1;
    if (strcmp(input, "reset") == 0) { apdu_session_invalidate(); return 0; }
    if (strcmp(input, "approve") == 0) {
        if (confirmed_at) *confirmed_at = picokey_millis64();
        return 0;
    }
    return strcmp(input, "reject") == 0 ? 2 : 1;
}
