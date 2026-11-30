/* Link the production app lifecycle without running its hardware startup. */
int picokeys_firmware_main(void);
#define main picokeys_firmware_main
#include "../../pico-keys-sdk/src/main.c"
