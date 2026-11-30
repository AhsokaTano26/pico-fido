#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "byte_array.h"
#include "compat/compat.h"
#define DEBUG_PAYLOAD(data,size) ((void)0)
#define MIN(a,b) ((a)<(b)?(a):(b))
#define PICOKEYS_OK 0
#define PICOKEYS_ERR_NULL_PARAM -1002
#define PICOKEYS_ERR_FILE_NOT_FOUND -1003
#define PICOKEYS_ERR_BLOCKED -1004
#define PICOKEYS_WRONG_LENGTH -1007
static inline uint16_t get_uint16_be(const uint8_t *p) { return (uint16_t)((p[0]<<8)|p[1]); }
static inline uint16_t make_uint16_be(uint8_t a,uint8_t b) { return (uint16_t)((a<<8)|b); }
static inline void put_uint16_be(uint16_t v,uint8_t *p) { p[0]=(uint8_t)(v>>8);p[1]=(uint8_t)v; }
uint32_t board_millis(void);
