/* Real CCID RX/TX and APDU continuation code; only vendor FIFO/task edges
 * are replaced. No TCP or virtual APDU transport participates. */
#include <assert.h>
#include "picokeys.h"
#include "command.h"
#undef ENABLE_EMULATION
#include "apdu.c"
#define ENABLE_EMULATION 1
#include "ccid.c"

uint8_t ITF_SC_CCID=0,ITF_SC_WCID=255,ITF_CCID=0,ITF_WCID=255,ITF_SC_TOTAL=1;
uint8_t ITF_HID_CTAP=0;
volatile bool cancel_button;
bool hid_transport_idle(void) { return true; }
static unsigned int unexpected_hid_frames;
void driver_exec_finished_cont_hid(uint8_t itf,uint16_t size,uint16_t offset) {
    (void)itf;(void)size;(void)offset;++unexpected_hid_frames;
}
int usb_to_card_q,card_to_usb_q;
volatile uint16_t finished_data_size;
uint32_t timeout;
static const uint8_t atr[]={2,0x3B,0};
const uint8_t *ccid_atr=atr;
static uint32_t now;
static bool gate=true,ble_busy;
static uint8_t input[2048],output[4096];
static size_t input_size,input_offset,output_size;
static uint32_t write_limit=64;
static size_t object_size;
static bool exit_test,unloaded,exit_ack;
uint32_t board_millis(void) { return now; }
bool picokey_transport_usb_begin(void) { return gate; }
void picokey_transport_usb_end(void) { }
void picokey_transport_usb_request(void) { }
bool picokey_transport_busy(void) { return ble_busy; }
void usb_set_timeout_counter(uint8_t itf,uint32_t value) { assert(itf==0 && value==1500); }
int card_status(uint8_t itf) { assert(itf==0);return PICOKEYS_ERR_FILE_NOT_FOUND; }
void card_init_core1(void) { }
void timeout_stop(void) { timeout=0; }
void queue_remove_blocking(int *q,uint32_t *v) { (void)q;if(exit_test){*v=EV_EXIT;return;}abort(); }
void queue_add_blocking(int *q,uint32_t *v) {
    (void)q;
    if(exit_test){assert(*v==EV_EXIT+1 && unloaded && current_app==NULL);exit_ack=true;return;}
    abort();
}
void led_set_mode(uint32_t mode) { (void)mode; }
int select_app(const_byte_array_t aid) { (void)aid;return PICOKEYS_ERR_FILE_NOT_FOUND; }
uint32_t tud_vendor_n_available(uint8_t itf) { assert(itf==0);return (uint32_t)(input_size-input_offset); }
uint32_t tud_vendor_n_read(uint8_t itf,void *data,uint32_t size) {
    assert(itf==0);if(size>input_size-input_offset)size=(uint32_t)(input_size-input_offset);
    memcpy(data,input+input_offset,size);input_offset+=size;return size;
}
uint32_t tud_vendor_n_write(uint8_t itf,const void *data,uint32_t size) {
    assert(itf==0);if(size>write_limit)size=write_limit;
    assert(output_size+size<=sizeof(output));memcpy(output+output_size,data,size);output_size+=size;return size;
}
void tud_vendor_n_write_flush(uint8_t itf) { assert(itf==0); }
static uint8_t pattern(size_t position) { return (uint8_t)(position*17u+3u); }
static int command(void) {
    if(INS(apdu)!=0xCB) return set_res_sw(0x6D,0);
    for(size_t i=0;i<object_size;++i)res_APDU[i]=pattern(i);
    res_APDU_size=(uint16_t)object_size;return SW_OK();
}
static int unload_app(void) { unloaded=true;return 0; }
static app_t app={.process_apdu=command,.unload=unload_app};
app_t *current_app=&app;
static void receive_command(uint8_t seq,const uint8_t *data,size_t size,bool defer) {
    memset(input,0,10);input[0]=0x6F;input[1]=(uint8_t)size;input[2]=(uint8_t)(size>>8);input[6]=seq;
    memcpy(input+10,data,size);input_size=10+size;input_offset=0;output_size=0;
    tud_vendor_rx_cb(0,NULL,0);
    if(defer)return;
    if(ccid_tx[0].w_ptr==ccid_tx[0].r_ptr && !output_size) {
        process_apdu();apdu_finish();driver_exec_finished_ccid(0,apdu_next());
    }
    for(unsigned int i=0;i<100 && !ccid_transport_idle();++i) { now+=2;ccid_task(); }
    assert(ccid_transport_idle());
    assert(output_size>=12 && output[0]==0x80 && output[6]==seq && output[7]==0 && output[8]==0 && output[9]==0);
    assert(output_size==10u+output[1]+((uint32_t)output[2]<<8));
}
static void roundtrip(size_t size,uint8_t chunk) {
    object_size=size;size_t consumed=0;uint8_t seq=1;
    uint8_t request[]={0,0xCB,0x3F,0xFF,chunk};
    receive_command(seq++,request,sizeof(request),false);
    for(;;) {
        size_t bytes=output_size-12;
        for(size_t i=0;i<bytes;++i)assert(output[10+i]==pattern(consumed+i));
        consumed+=bytes;
        uint8_t sw1=output[output_size-2],sw2=output[output_size-1];
        if(sw1==0x90) { assert(sw2==0 && consumed==size);break; }
        assert(sw1==0x61 && consumed<size);
        uint8_t more[]={0,0xC0,0,0,chunk};receive_command(seq++,more,sizeof(more),false);
    }
}
int main(int argc,char **argv) {
    ccid_init();ccid_status=0;
    if(argc>1 && !strcmp(argv[1],"exit")) {
        exit_test=true;apdu_thread(NULL);assert(exit_ack && unloaded);
        puts("PASS: worker teardown completes before EXIT acknowledgement");return 0;
    }
    if(argc>1 && !strcmp(argv[1],"owner")) {
        object_size=32;uint8_t owned[]={0,0xCB,0x3F,0xFF,1,0x42,0};
        receive_command(7,owned,sizeof(owned),true);
        uint32_t accepted=apdu_session_epoch();assert(usb_command_begin(0,accepted));
        uint8_t intruder[]={0,0xFD,0,0,0};receive_command(8,intruder,sizeof(intruder),true);
        assert(INS(apdu)==0xCB && apdu.nc==1 && apdu.data[0]==0x42);
        for(unsigned int i=0;i<5;++i){now+=2;ccid_task();}
        assert(output_size==10 && output[6]==8 && output[7]==0x40);
        output_size=0;process_apdu();apdu_finish();
        usb_command_completed(accepted);assert(usb_command_finish(0));
        driver_exec_finished_ccid(0,apdu_next());
        for(unsigned int i=0;i<10 && !ccid_transport_idle();++i){now+=2;ccid_task();}
        assert(output_size==44 && output[6]==7 && output[7]==0);
        puts("PASS: active CCID input, output and sequence retain their owner");return 0;
    }
    if(argc>1 && !strcmp(argv[1],"stale")) {
        object_size=465;uint8_t request[]={0,0xCB,0x3F,0xFF,0};
        receive_command(1,request,sizeof(request),true);
        process_apdu();apdu_finish();driver_exec_finished_ccid(0,apdu_next());
        apdu_session_invalidate();
        for(unsigned int i=0;i<20 && !ccid_transport_idle();++i){now+=2;ccid_task();}
        assert(output_size==0 && ccid_transport_idle());
        puts("PASS: stale queued CCID completion discarded");return 0;
    }
    if(argc>1 && !strcmp(argv[1],"reset")) {
        object_size=465;uint8_t request[]={0,0xCB,0x3F,0xFF,0};
        receive_command(1,request,sizeof(request),true);
        process_apdu();apdu_finish();driver_exec_finished_ccid(0,apdu_next());
        now+=2;ccid_task();assert(output_size==64);
        ccid_transport_reset();output_size=0;
        for(unsigned int i=0;i<20;++i){now+=2;ccid_task();}
        assert(output_size==0 && ccid_transport_idle());
        uint32_t epoch=apdu_session_epoch();
        memset(input,0,10);input[0]=0x62;input[6]=2;input_size=10;input_offset=0;
        tud_vendor_rx_cb(0,NULL,0);
        assert(apdu_session_epoch()!=epoch);
        for(unsigned int i=0;i<10;++i){now+=2;ccid_task();}
        assert(output_size==12 && output[6]==2);
        epoch=apdu_session_epoch();assert(!ccid_control_abort(0,1,7));assert(apdu_session_epoch()==epoch);
        assert(ccid_control_abort(0,0,7));assert(apdu_session_epoch()!=epoch);
        output_size=0;
        memset(input,0,10);input[0]=0x72;input[6]=8;input_size=10;input_offset=0;
        tud_vendor_rx_cb(0,NULL,0);for(unsigned int i=0;i<10;++i){now+=2;ccid_task();}
        assert(output_size==10 && output[7]&0x40);
        output_size=0;input[6]=7;input_offset=0;tud_vendor_rx_cb(0,NULL,0);
        for(unsigned int i=0;i<10;++i){now+=2;ccid_task();}
        assert(output_size==10 && output[6]==7 && output[7]==0);
        // An incomplete pre-reset packet may never prefix the next command.
        memcpy(input,"\x6f\x05\0",3);input_size=3;input_offset=0;tud_vendor_rx_cb(0,NULL,0);
        ccid_transport_reset();
        memset(input,0,10);input[0]=0x65;input[6]=9;input_size=10;input_offset=0;output_size=0;
        tud_vendor_rx_cb(0,NULL,0);for(unsigned int i=0;i<10;++i){now+=2;ccid_task();}
        assert(output_size==10 && output[6]==9);
        puts("PASS: warm reset, partial TX/RX reset and two-stage CCID ABORT");return 0;
    }
    if(argc>1 && !strcmp(argv[1],"abort")) {
        object_size=465;uint8_t request[]={0,0xCB,0x3F,0xFF,0};
        receive_command(1,request,sizeof(request),true);
        process_apdu();apdu_finish();driver_exec_finished_ccid(0,apdu_next());
        now+=2;ccid_task();assert(output_size==64);
        assert(ccid_control_abort(0,0,77));
        memset(input,0,10);input[0]=0x72;input[6]=77;input_size=10;input_offset=0;
        tud_vendor_rx_cb(0,NULL,0);
        for(unsigned int i=0;i<20;++i){now+=2;ccid_task();}
        assert(output_size==278 && output[266]==0x61 && output[268]==0x81 && output[274]==77);
        puts("PASS: ABORT finishes an already-started frame before its paired acknowledgement");return 0;
    }
    if(argc>1 && !strcmp(argv[1],"pressure")) {
        write_limit=0;memset(input,0,100);
        for(unsigned int i=0;i<10;++i){input[i*10]=0x65;input[i*10+6]=(uint8_t)i;}
        input_size=100;input_offset=0;tud_vendor_rx_cb(0,NULL,0);
        write_limit=64;for(unsigned int i=0;i<50;++i){now+=2;ccid_task();}
        assert(output_size==100 && ccid_transport_idle());
        for(unsigned int i=0;i<10;++i)assert(output[i*10]==0x81 && output[i*10+6]==i);
        puts("PASS: full queue retains every complete CCID response");return 0;
    }
    roundtrip(465,0);assert(unexpected_hid_frames==0);
    roundtrip(1800,17);roundtrip(1800,1);
    write_limit=13;roundtrip(465,0);
    // Status must be queued behind a partially written data frame, with an
    // independent cursor; it must neither interleave bytes nor skip payload.
    write_limit=64;object_size=465;
    uint8_t pending[]={0,0xCB,0x3F,0xFF,0};
    receive_command(10,pending,sizeof(pending),true);
    process_apdu();apdu_finish();driver_exec_finished_ccid(0,apdu_next());
    now+=2;ccid_task();assert(output_size==64);
    memset(input,0,10);input[0]=0x65;input[6]=11;input_size=10;input_offset=0;
    tud_vendor_rx_cb(0,NULL,0);
    for(unsigned int i=0;i<20 && !ccid_transport_idle();++i){now+=2;ccid_task();}
    assert(output_size==278 && output[0]==0x80 && output[6]==10);
    for(size_t i=0;i<256;++i)assert(output[10+i]==pattern(i));
    assert(output[266]==0x61 && output[267]==209);
    assert(output[268]==0x81 && output[274]==11);
    // A valid GET RESPONSE arriving during ordinary USB polling contention
    // must remain in the vendor FIFO, rather than become a BLE-busy error.
    write_limit=64;object_size=465;
    uint8_t first[]={0,0xCB,0x3F,0xFF,0};receive_command(1,first,sizeof(first),false);
    uint8_t more[]={0,0xC0,0,0,209};
    gate=false;receive_command(2,more,sizeof(more),true);
    assert(output_size==0 && tud_vendor_n_available(0)==15);
    gate=true;now+=2;ccid_task();
    for(unsigned int i=0;i<20 && !ccid_transport_idle();++i){now+=2;ccid_task();}
    assert(output_size==221 && output[6]==2 && output[7]==0);
    for(size_t i=0;i<209;++i)assert(output[10+i]==pattern(256+i));
    receive_command(3,first,sizeof(first),false);
    apdu_session_invalidate();
    receive_command(4,more,sizeof(more),false);
    assert(output_size==12 && output[10]==0x6D && output[11]==0);
    receive_command(5,first,sizeof(first),false);
    gate=false;ble_busy=true;receive_command(6,more,sizeof(more),true);
    assert(output_size==10 && output[6]==6 && output[7]==0x40 && output[8]==0xE0);
    assert(tud_vendor_n_available(0)==0);
    gate=true;ble_busy=false;
    uint8_t owned[]={0,0xCB,0x3F,0xFF,1,0x42,0};
    receive_command(7,owned,sizeof(owned),true);
    memset(ccid_rx[0].buffer,0xEE,sizeof(ccid_rx[0].buffer));
    assert(INS(apdu)==0xCB && apdu.nc==1 && apdu.data[0]==0x42);
    puts("PASS: CCID short/long continuation, byte FIFO writes and deferred USB contention");
}
