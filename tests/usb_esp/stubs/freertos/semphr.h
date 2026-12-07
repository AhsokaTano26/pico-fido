#include "FreeRTOS.h"
SemaphoreHandle_t xSemaphoreCreateMutexStatic(StaticSemaphore_t *storage);
BaseType_t xSemaphoreTake(SemaphoreHandle_t semaphore,uint32_t wait);
BaseType_t xSemaphoreGive(SemaphoreHandle_t semaphore);
