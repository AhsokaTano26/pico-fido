/* Execute the production parser with an injectable allocator boundary. */
#include <stdlib.h>
extern void *usb_test_command_malloc(size_t);
#define malloc usb_test_command_malloc
#include "../../pico-keys-sdk/src/apdu.c"
