#pragma once
#include <stdint.h>
#include <stdbool.h>
typedef void *tNeopixelContext;
typedef struct { uint32_t index, rgb; } tNeopixel;
#define NP_RGB(r,g,b) (((uint32_t)(r)<<16)|((uint32_t)(g)<<8)|(uint32_t)(b))
tNeopixelContext *neopixel_Init(uint32_t pixels, int dout_pin);
bool neopixel_SetPixel(tNeopixelContext ctx, tNeopixel *pixel, uint32_t count);
