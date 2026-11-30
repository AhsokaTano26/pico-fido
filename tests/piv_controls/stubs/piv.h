#ifndef TEST_PIV_STORE_H
#define TEST_PIV_STORE_H
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#define PIV_STORE_SETTINGS 12u
#define PICOKEYS_OK 0
#define PICOKEYS_ERR_FILE_NOT_FOUND -1
#define PICOKEYS_WRONG_DATA -2
int piv_store_read(uint8_t id, uint8_t *data, size_t capacity, size_t *size);
int piv_store_write(uint8_t id, const uint8_t *data, size_t size);
#endif
