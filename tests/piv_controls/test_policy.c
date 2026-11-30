#include "piv_policy.h"
#include <assert.h>
#include <stdio.h>

int main(void) {
    piv_policy_t policy = {0};
    assert(piv_policy_needs_touch(&policy, 0x9A, false, 100, 7));
    piv_policy_touched(&policy, 0x9A, false, 100, 7);
    assert(!piv_policy_needs_touch(&policy, 0x9D, false, 100, 7));
    assert(!piv_policy_needs_touch(&policy, 0x9A, false, 15099, 7));
    assert(piv_policy_needs_touch(&policy, 0x9D, false, 15100, 7));
    assert(piv_policy_needs_touch(&policy, 0x9A, false, 15101, 7));
    piv_policy_touched(&policy, 0x9D, false, 100, 7);
    assert(piv_policy_needs_touch(&policy, 0x9A, false, 101, 8));
    assert(piv_policy_needs_touch(&policy, 0x9A, false, 102, 7));
    for (unsigned int slot = 0x9A; slot <= 0x9E; ++slot) {
        if (slot == 0x9B) continue;
        piv_policy_touched(&policy, (uint8_t)slot, true, 100, 7);
        assert(piv_policy_needs_touch(&policy, (uint8_t)slot, true, 101, 7));
    }
    piv_policy_clear(&policy);
    piv_policy_touched(&policy, 0x9C, false, 100, 7);
    assert(piv_policy_needs_touch(&policy, 0x9A, false, 101, 7));
    piv_policy_touched(&policy, 0x9E, false, 100, 7);
    assert(piv_policy_needs_touch(&policy, 0x9D, false, 101, 7));
    assert(!piv_policy_needs_touch(&policy, 0x9E, false, 101, 7));
    piv_policy_touched(&policy, 0x9A, false, 0xFFFFFFF0u, 7);
    assert(!piv_policy_needs_touch(&policy, 0x9D, false, 0x100003A87ull, 7));
    assert(piv_policy_needs_touch(&policy, 0x9A, false, 0x100003A88ull, 7));
    piv_policy_touched(&policy, 0x9A, false, 100, 7);
    assert(piv_policy_needs_touch(&policy, 0x9A, false, 0x100000065ull, 7));
    piv_policy_touched(&policy, 0x9A, false, 50, 7);
    piv_policy_clear(&policy);
    assert(piv_policy_needs_touch(&policy, 0x9D, false, 51, 7));
    puts("PASS: PIV cache deadline, scope, strict mode and clock wrap");
}
