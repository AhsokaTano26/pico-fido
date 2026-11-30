#include <assert.h>
#include <stdio.h>
#include "picokeys.h"
#include "button.h"
#include "presence.h"

static uint32_t now = 100, epoch = 7;
static unsigned int ticks, scenario;
static bool pending;
volatile bool cancel_button;
static void (*complete)(button_event_t);
uint32_t board_millis(void) { return now; }
int64_t esp_timer_get_time(void) { return (int64_t)now * 1000; }
uint32_t apdu_session_epoch(void) { return epoch; }
bool is_req_button_pending(void) { return pending; }
bool button_wait_start_callback(uint32_t timeout, void (*cb)(button_event_t)) {
    assert(timeout == 30 && !pending && cb);
    pending = true; complete = cb; cancel_button = false; return true;
}
void button_wait_poll(void) {
    if (pending && cancel_button) {
        pending = false; void (*cb)(button_event_t) = complete; complete = NULL;
        cb(BUTTON_EV_CANCELLED);
    }
}
void sleep_ms(uint32_t ms) {
    assert(ms > 0 && ticks++ < 32000); now += ms;
    if (scenario == 1 && ticks == 8) ++epoch;
    usb_presence_task();
    if (pending && ticks == 10 && scenario != 2) {
        if (scenario == 3) ++epoch;
        pending = false; void (*cb)(button_event_t) = complete; complete = NULL;
        cb(scenario == 4 ? BUTTON_EV_CANCELLED : BUTTON_EV_PRESSED);
        if (scenario == 5) now += 5000; // worker resumes well after physical release
    }
}
static void run(unsigned int test, int expected) {
    scenario = test; ticks = 0;
    assert(usb_wait_for_presence(30000, epoch) == expected);
    assert(!pending && complete == NULL);
    if (expected == 0) assert(usb_presence_confirmed_at() == (scenario == 5 ? now - 5000 : now));
}
int main(void) {
    assert(usb_wait_for_presence(30000, epoch - 1) == 2);
    run(0, 0); // actual approval only at explicit tick 10
    run(1, 2); // reset while active; cancellation acknowledged
    run(2, 1); // explicit absence through entire deadline
    run(3, 2); // reset races with approval
    run(4, 2); // cancellation
    now = 0xFFFFFFF0u; run(2, 1); // whole wait spans clock rollover
    run(0, 0); // fresh approval required after all failed requests
    run(5, 0); // cache begins at release rather than delayed worker resumption
    puts("PASS: owned presence approval, timeout, reset, cancel and wrap");
}
