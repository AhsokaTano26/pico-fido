/* SPDX-License-Identifier: AGPL-3.0-or-later */
#include "piv_policy.h"

void piv_policy_clear(piv_policy_t *policy) {
    policy->valid = false;
    policy->started = policy->epoch = 0;
}

bool piv_policy_needs_touch(piv_policy_t *policy, uint8_t slot, bool strict,
                           uint64_t now, uint32_t epoch) {
    if (policy->valid && (policy->epoch != epoch ||
                         (uint64_t)(now - policy->started) >= 15000u)) {
        piv_policy_clear(policy);
    }
    if (strict || slot == 0x9C) return true;
    if (slot == 0x9E) return false;
    if (slot != 0x9A && slot != 0x9D) return true;
    return !policy->valid;
}

void piv_policy_touched(piv_policy_t *policy, uint8_t slot, bool strict,
                        uint64_t now, uint32_t epoch) {
    if (strict || (slot != 0x9A && slot != 0x9D)) return;
    policy->started = now;
    policy->epoch = epoch;
    policy->valid = true;
}
