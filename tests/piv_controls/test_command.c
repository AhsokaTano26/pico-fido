#include <assert.h>
#include <stdio.h>
#include "command.h"
static uint32_t epoch=1;
uint32_t apdu_session_epoch(void) { return epoch; }
void apdu_session_invalidate(void) { ++epoch; }
int main(void) {
    assert(!usb_command_busy());
    assert(usb_command_begin(0,1));
    assert(usb_command_busy() && usb_command_owner()==0 && usb_command_epoch()==1);
    assert(!usb_command_begin(1,1));
    assert(!usb_command_finish(0)); // no completion has been published
    assert(usb_command_busy());
    usb_command_completed(1);
    assert(!usb_command_finish(1) && usb_command_busy()); // wrong interface
    epoch=2;
    assert(!usb_command_finish(0) && !usb_command_busy()); // stale result released, never delivered
    assert(!usb_command_begin(0,1));
    assert(usb_command_begin(1,2));
    usb_command_completed(1);
    assert(!usb_command_finish(1) && usb_command_busy()); // old worker cannot release current owner
    usb_command_completed(2);
    assert(usb_command_finish(1) && !usb_command_busy());
    assert(usb_command_begin(0,2));
    usb_command_abandon(1); assert(usb_command_busy());
    usb_command_abandon(0); assert(!usb_command_busy());
    epoch=0xFFFFFFFFu;
    assert(usb_command_begin(0,epoch));
    assert(!usb_command_finish(0) && usb_command_busy());
    usb_command_completed(epoch);
    assert(usb_command_finish(0));
    puts("PASS: USB command owner, tagged completion, reset and exit isolation");
}
