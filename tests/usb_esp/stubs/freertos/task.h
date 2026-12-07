#include "FreeRTOS.h"
BaseType_t xTaskCreatePinnedToCore(void (*entry)(void *),const char *name,uint32_t stack,void *arg,int priority,TaskHandle_t *out,int core);
BaseType_t xTaskNotify(TaskHandle_t task,uint32_t value,eNotifyAction action);
BaseType_t xTaskNotifyWait(uint32_t clear_entry,uint32_t clear_exit,uint32_t *value,uint32_t wait);
void vTaskSuspend(TaskHandle_t task);
void vTaskResume(TaskHandle_t task);
TaskHandle_t xTaskGetCurrentTaskHandle(void);
