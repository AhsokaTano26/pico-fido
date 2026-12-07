/* Real ESP worker lifecycle; only RTOS allocation/notification edges are fake. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <setjmp.h>
#include <stdio.h>
#include <string.h>
#include "freertos/task.h"
#include "freertos/semphr.h"
extern bool usb_card_worker_launch_esp(void *(*function)(void *),uint8_t interfaces);
extern bool usb_card_worker_flash_begin_esp(void);
extern bool usb_card_worker_flash_end_esp(void);
static bool locked,suspended;
SemaphoreHandle_t xSemaphoreCreateMutexStatic(StaticSemaphore_t *storage) {return storage;}
BaseType_t xSemaphoreTake(SemaphoreHandle_t semaphore,uint32_t wait) {(void)semaphore;assert(wait==portMAX_DELAY && !locked);locked=true;return pdTRUE;}
BaseType_t xSemaphoreGive(SemaphoreHandle_t semaphore) {(void)semaphore;assert(locked);locked=false;return pdTRUE;}
void vTaskSuspend(TaskHandle_t task) {assert(locked && task==(TaskHandle_t)(uintptr_t)0x1234 && !suspended);suspended=true;}
void vTaskResume(TaskHandle_t task) {assert(locked && task==(TaskHandle_t)(uintptr_t)0x1234 && suspended);suspended=false;}
TaskHandle_t xTaskGetCurrentTaskHandle(void) {return (TaskHandle_t)(uintptr_t)0x5678;}
TaskHandle_t hcore1;
static bool permit_allocation,refuse_notification,notification_ready,first_returned,second_ran;
static void (*entry_function)(void *);
static void *entry_argument;
static jmp_buf scheduler_stopped;
BaseType_t xTaskCreatePinnedToCore(void (*entry)(void *),const char *name,uint32_t stack,void *arg,int priority,TaskHandle_t *out,int core) {
    assert(!strcmp(name,"core1") && stack==32768 && priority==3);
#ifdef CONFIG_IDF_TARGET_ESP32S3
    assert(core==1);
#else
    assert(core==tskNO_AFFINITY);
#endif
    if(!permit_allocation)return pdFALSE;
    permit_allocation=false;entry_function=entry;entry_argument=arg;*out=(TaskHandle_t)(uintptr_t)0x1234;return pdPASS;
}
BaseType_t xTaskNotify(TaskHandle_t task,uint32_t value,eNotifyAction action) {
    assert(task==(TaskHandle_t)(uintptr_t)0x1234 && value==1 && action==eSetValueWithOverwrite);
    if(refuse_notification)return pdFALSE;
    notification_ready=true;return pdPASS;
}
BaseType_t xTaskNotifyWait(uint32_t entry,uint32_t exit,uint32_t *value,uint32_t wait) {
    assert(entry==0 && exit==UINT32_MAX && wait==portMAX_DELAY);
    if(!notification_ready){assert(second_ran);longjmp(scheduler_stopped,1);}
    notification_ready=false;*value=1;return pdTRUE;
}
static void *second(void *unused) { (void)unused;assert(first_returned);second_ran=true;return NULL; }
static void *first(void *unused) {
    (void)unused;
    // App ownership ends at ACK; the published OS task lives across handoffs.
    assert(hcore1==(TaskHandle_t)(uintptr_t)0x1234);
    assert(usb_card_worker_flash_begin_esp() && suspended);
    hcore1=NULL; // resume must use the exact handle it suspended
    assert(usb_card_worker_flash_end_esp() && !suspended);
    hcore1=(TaskHandle_t)(uintptr_t)0x1234;
    refuse_notification=true;assert(!usb_card_worker_launch_esp(second,4));assert(hcore1);
    refuse_notification=false;
    // No second stack allocation is possible while this callback still owns its stack.
    assert(usb_card_worker_launch_esp(second,4));assert(hcore1 && !second_ran);
    first_returned=true;return NULL;
}
int main(void) {
    assert(usb_card_worker_flash_begin_esp() && !suspended);
    assert(usb_card_worker_flash_end_esp() && !suspended);
    assert(!usb_card_worker_launch_esp(NULL,4));
    assert(!usb_card_worker_launch_esp(first,0));
    assert(!usb_card_worker_launch_esp(first,4));assert(!hcore1);
    permit_allocation=true;assert(usb_card_worker_launch_esp(first,4));assert(hcore1);
    if(!setjmp(scheduler_stopped))entry_function(entry_argument);
    assert(first_returned && second_ran);
    puts("PASS: ESP worker rejects allocation failure and reuses one stack after cleanup ACK");
}
