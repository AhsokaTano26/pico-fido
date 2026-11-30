/* Session-bound PIV presence policy. SPDX-License-Identifier: AGPL-3.0-or-later */
#ifndef PIV_POLICY_H
#define PIV_POLICY_H
#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool valid;
    uint64_t started;
    uint32_t epoch;
} piv_policy_t;

void piv_policy_clear(piv_policy_t *policy);
bool piv_policy_needs_touch(piv_policy_t *policy, uint8_t slot, bool strict,
                           uint64_t now, uint32_t epoch);
void piv_policy_touched(piv_policy_t *policy, uint8_t slot, bool strict,
                        uint64_t now, uint32_t epoch);
#endif
